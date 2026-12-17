"""
Infrastructure guarantees: configuration, logging, health and the ASGI entry point.

These cover the failure modes that make a deployed service misbehave quietly —
a misconfiguration that looks like a working system, a log line nothing can
filter, a broken deploy that still takes traffic.
"""
import json
import logging
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import logging_config                                    # noqa: E402
from src.health import readiness                                   # noqa: E402
from src.settings import Settings, SettingsError                   # noqa: E402

ENV_VARS = [
    "ANTHROPIC_API_KEY", "CLAUDE_MODEL", "SUPABASE_URL", "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_KEY", "ALLOW_LOCAL_STORE_FALLBACK", "LOG_LEVEL",
    "LOG_FORMAT", "PORT", "BATCH_MAX_WORKERS", "BATCH_CHUNK_SIZE",
    "ALERT_EMAIL_FROM", "ALERT_EMAIL_TO", "ALERT_SMTP_USER", "ALERT_SMTP_PASS",
]


@pytest.fixture
def clean_env(monkeypatch):
    """A known-empty environment, so a developer's .env cannot change a result."""
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


# --------------------------------------------------------------------------
# Settings: a malformed value must name the variable
# --------------------------------------------------------------------------

def test_malformed_integer_names_the_variable(clean_env):
    clean_env.setenv("PORT", "not-a-number")
    with pytest.raises(SettingsError, match="PORT"):
        Settings.from_env()


def test_malformed_boolean_names_the_variable(clean_env):
    clean_env.setenv("ALLOW_LOCAL_STORE_FALLBACK", "maybe")
    with pytest.raises(SettingsError, match="ALLOW_LOCAL_STORE_FALLBACK"):
        Settings.from_env()


@pytest.mark.parametrize("raw,expected", [
    ("1", True), ("true", True), ("YES", True), ("on", True),
    ("0", False), ("false", False), ("no", False), ("off", False),
])
def test_boolean_forms(clean_env, raw, expected):
    clean_env.setenv("ALLOW_LOCAL_STORE_FALLBACK", raw)
    assert Settings.from_env().allow_local_store_fallback is expected


# --------------------------------------------------------------------------
# Settings: validation reports everything at once
# --------------------------------------------------------------------------

def test_cli_mode_is_permissive(clean_env):
    """Template-fallback with no API key is a documented feature, not a fault."""
    assert Settings.from_env().problems("cli") == []


def test_server_mode_refuses_silent_data_loss(clean_env):
    problems = Settings.from_env().problems("server")
    assert any("persistence" in p.lower() for p in problems)


def test_acknowledging_local_storage_satisfies_server_mode(clean_env):
    clean_env.setenv("ALLOW_LOCAL_STORE_FALLBACK", "1")
    assert Settings.from_env().problems("server") == []


def test_supabase_url_without_a_key_is_rejected(clean_env):
    clean_env.setenv("SUPABASE_URL", "https://example.supabase.co")
    assert any("authenticate" in p for p in Settings.from_env().problems("cli"))


def test_supabase_key_without_a_url_is_rejected(clean_env):
    clean_env.setenv("SUPABASE_ANON_KEY", "abc123")
    assert any("SUPABASE_URL" in p for p in Settings.from_env().problems("cli"))


def test_partially_configured_email_alerting_is_flagged(clean_env):
    """Half-configured alerting looks configured and silently never delivers."""
    clean_env.setenv("ALERT_EMAIL_FROM", "a@example.com")
    clean_env.setenv("ALERT_EMAIL_TO", "b@example.com")
    problems = Settings.from_env().problems("cli")
    assert any("never send" in p for p in problems)
    assert any("ALERT_SMTP_PASS" in p for p in problems)


def test_every_problem_is_reported_not_just_the_first(clean_env):
    clean_env.setenv("LOG_LEVEL", "LOUD")
    clean_env.setenv("LOG_FORMAT", "xml")
    assert len(Settings.from_env().problems("cli")) >= 2


def test_require_raises_listing_problems(clean_env):
    with pytest.raises(SettingsError, match="persistence"):
        Settings.from_env().require("server")


# --------------------------------------------------------------------------
# Settings: secrets must never be printed
# --------------------------------------------------------------------------

def test_redacted_never_reveals_a_secret(clean_env):
    secret = "sk-ant-super-secret-value-12345"
    clean_env.setenv("ANTHROPIC_API_KEY", secret)
    clean_env.setenv("SUPABASE_SERVICE_KEY", secret)
    rendered = json.dumps(Settings.from_env().redacted())
    assert secret not in rendered
    assert "set (" in rendered


def test_redacted_marks_unset_values(clean_env):
    assert Settings.from_env().redacted()["SUPABASE_URL"] == "(unset)"


def test_service_key_use_is_detectable(clean_env):
    """Operators must be able to see that RLS is being bypassed."""
    assert Settings.from_env().uses_service_key is False
    clean_env.setenv("SUPABASE_SERVICE_KEY", "svc")
    assert Settings.from_env().uses_service_key is True


# --------------------------------------------------------------------------
# Logging
# --------------------------------------------------------------------------

def test_json_formatter_emits_parseable_lines_with_context():
    record = logging.LogRecord("hcai.test", logging.INFO, __file__, 1,
                               "something happened", (), None)
    record.rule_id = "RULE-002"
    payload = json.loads(logging_config.JsonFormatter().format(record))
    assert payload["level"] == "INFO"
    assert payload["msg"] == "something happened"
    assert payload["rule_id"] == "RULE-002"
    assert "ts" in payload


def test_request_id_appears_in_the_record():
    logging_config.new_request_id()
    record = logging.LogRecord("hcai.test", logging.INFO, __file__, 1, "x", (), None)
    payload = json.loads(logging_config.JsonFormatter().format(record))
    assert len(payload["request_id"]) == 12
    logging_config.request_id_var.set("")


@pytest.mark.parametrize("logger_name", [
    "httpx", "httpx2", "httpcore.connection", "urllib3.connectionpool", "chromadb.x",
])
def test_third_party_chatter_is_filtered(logger_name):
    """httpx 0.29 registers BOTH 'httpx' and 'httpx2'; exact-name lists missed one."""
    record = logging.LogRecord(logger_name, logging.INFO, __file__, 1, "noise", (), None)
    assert logging_config._NoiseFilter().filter(record) is False


@pytest.mark.parametrize("logger_name", ["httpx", "chromadb"])
def test_third_party_warnings_are_never_filtered(logger_name):
    record = logging.LogRecord(logger_name, logging.WARNING, __file__, 1, "real", (), None)
    assert logging_config._NoiseFilter().filter(record) is True


# "msg" and "logger" are not in this list: logging itself rejects an extra that
# collides with a real LogRecord attribute ("Attempt to overwrite 'msg' in
# LogRecord"), so those cannot be forged through extra at all. "level" can be,
# because logging stores severity as "levelname" and leaves "level" free.
@pytest.mark.parametrize("owned", ["level", "ts", "request_id", "exception"])
def test_an_extra_cannot_forge_a_field_the_formatter_owns(owned):
    """extra={"level": "critical"} on an INFO record once rendered as critical."""
    record = logging.LogRecord("hcai.test", logging.INFO, __file__, 1, "real", (), None)
    setattr(record, owned, "critical")
    payload = json.loads(logging_config.JsonFormatter().format(record))
    assert payload["level"] == "INFO"
    assert payload["logger"] == "hcai.test"
    assert payload["msg"] == "real"
    # The caller's value is preserved rather than dropped.
    assert payload[f"ctx_{owned}"] == "critical"


def test_logging_rejects_an_extra_that_shadows_a_record_attribute():
    """The library's own guard, relied on above — assert it rather than assume."""
    logging_config.configure("INFO", "json")
    with pytest.raises(KeyError):
        logging.getLogger("hcai.test").info("x", extra={"msg": "forged"})


def test_ordinary_extras_keep_their_key():
    record = logging.LogRecord("hcai.test", logging.INFO, __file__, 1, "x", (), None)
    record.alert_level = "warning"
    payload = json.loads(logging_config.JsonFormatter().format(record))
    assert payload["alert_level"] == "warning"
    assert "ctx_alert_level" not in payload


def test_application_records_are_never_filtered():
    record = logging.LogRecord("hcai.app", logging.INFO, __file__, 1, "mine", (), None)
    assert logging_config._NoiseFilter().filter(record) is True


# --------------------------------------------------------------------------
# Readiness
# --------------------------------------------------------------------------

def test_readiness_reports_the_rule_count(clean_env):
    clean_env.setenv("ALLOW_LOCAL_STORE_FALLBACK", "1")
    ready, report = readiness(Settings.from_env())
    assert report["checks"]["rules"]["ok"] is True
    assert "rules" in report["checks"]["rules"]["detail"]
    assert ready is True


def test_a_missing_vector_index_is_degraded_not_fatal(clean_env):
    """The generator falls back to templates, so the service still answers."""
    clean_env.setenv("ALLOW_LOCAL_STORE_FALLBACK", "1")
    ready, report = readiness(Settings.from_env())
    kb = report["checks"]["knowledge_base"]
    if not kb["ok"]:
        assert kb.get("fatal") is False
        assert ready is True


def test_invalid_settings_make_the_service_not_ready(clean_env):
    ready, report = readiness(Settings.from_env())   # no persistence configured
    assert ready is False
    assert report["checks"]["settings"]["ok"] is False


# --------------------------------------------------------------------------
# ASGI application
# --------------------------------------------------------------------------

fastapi = pytest.importorskip("fastapi", reason="web extras not installed")
from fastapi.testclient import TestClient            # noqa: E402

from src.app_factory import create_app               # noqa: E402


@pytest.fixture
def client(clean_env):
    clean_env.setenv("ALLOW_LOCAL_STORE_FALLBACK", "1")
    with TestClient(create_app(enable_learning=False)) as c:
        yield c


def test_liveness_touches_no_dependency(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_reports_each_check(client):
    body = client.get("/readyz").json()
    assert set(body["checks"]) == {"rules", "settings", "knowledge_base"}


def test_every_response_carries_a_request_id(client):
    assert len(client.get("/healthz").headers["x-request-id"]) == 12


def test_a_supplied_request_id_is_honoured(client):
    supplied = "abc123def456"
    response = client.get("/healthz", headers={"x-request-id": supplied})
    assert response.headers["x-request-id"] == supplied


def test_strict_mode_refuses_to_start_misconfigured(clean_env):
    """A deploy that cannot persist must fail at boot, not accept writes it loses."""
    with pytest.raises(SettingsError):
        create_app(strict=True)


def test_non_strict_mode_starts_for_local_development(clean_env):
    assert create_app(strict=False, enable_learning=False) is not None

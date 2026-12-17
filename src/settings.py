"""
Typed, validated settings with fail-fast behaviour.

Why this exists
---------------
`config.py` reads every secret with ``os.getenv(NAME, "")``. A process therefore
starts perfectly happily with no Anthropic key, no Supabase credentials and no
alerting configured, and only fails later — deep inside a request, as a confusing
traceback or, worse, as a silent fallback that returns success while losing data.

That is the same class of defect as the local-store fallback reviewed in PR #3:
a misconfiguration that looks like a working system.

This module makes configuration explicit:

* every value is parsed once, with the variable named in any error;
* ``validate()`` reports *all* problems at once rather than one per restart;
* a server refuses to start misconfigured; the CLI stays permissive, because
  template-fallback mode with no API key is a documented feature, not a fault;
* nothing here touches the filesystem or network at import time.

Import side effects are deliberately absent. `config.py` creates directories at
import, which crashes on a read-only container filesystem — a real deployment
landmine on hardened runtimes.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

Mode = Literal["cli", "server"]

# Secrets are never shown in full. See `redacted()`.
_SECRET_SUFFIXES = ("_KEY", "_PASS", "_SECRET", "_TOKEN", "_URL_WITH_AUTH")


class SettingsError(RuntimeError):
    """Raised when configuration is invalid for the requested mode."""


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _env_int(name: str, default: int) -> int:
    """Parse an integer env var, naming the variable if it is malformed."""
    raw = _env(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SettingsError(
            f"{name} must be an integer, got {raw!r}"
        ) from exc


def _env_bool(name: str, default: bool = False) -> bool:
    raw = _env(name).lower()
    if not raw:
        return default
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise SettingsError(
        f"{name} must be a boolean (1/0, true/false, yes/no, on/off), got {raw!r}"
    )


@dataclass(frozen=True)
class Settings:
    """Every externally-configurable value, parsed and typed."""

    # --- model / generation -------------------------------------------
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-4-6"

    # --- persistence ---------------------------------------------------
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_key: str = ""

    # Writing state to the container filesystem silently loses it on every
    # redeploy. Off by default so a misconfigured deployment fails loudly
    # instead of appearing to work. See PR #3 review.
    allow_local_store_fallback: bool = False

    # --- runtime -------------------------------------------------------
    log_level: str = "INFO"
    log_format: str = "json"          # "json" for platforms, "text" for a terminal
    port: int = 8000
    batch_max_workers: int = 4
    batch_chunk_size: int = 10

    # --- alerting ------------------------------------------------------
    alert_webhook_url: str = ""
    alert_email_from: str = ""
    alert_email_to: str = ""
    alert_smtp_host: str = "smtp.gmail.com"
    alert_smtp_port: int = 587
    alert_smtp_user: str = ""
    alert_smtp_pass: str = ""

    # --- paths ---------------------------------------------------------
    base_dir: Path = field(default_factory=lambda: Path(__file__).resolve().parent.parent)

    @classmethod
    def from_env(cls) -> "Settings":
        """Build settings from the environment. Raises SettingsError on bad types."""
        return cls(
            anthropic_api_key=_env("ANTHROPIC_API_KEY"),
            claude_model=_env("CLAUDE_MODEL", "claude-sonnet-4-6"),
            supabase_url=_env("SUPABASE_URL"),
            supabase_anon_key=_env("SUPABASE_ANON_KEY"),
            supabase_service_key=_env("SUPABASE_SERVICE_KEY"),
            allow_local_store_fallback=_env_bool("ALLOW_LOCAL_STORE_FALLBACK", False),
            log_level=_env("LOG_LEVEL", "INFO").upper(),
            log_format=_env("LOG_FORMAT", "json").lower(),
            port=_env_int("PORT", 8000),
            batch_max_workers=_env_int("BATCH_MAX_WORKERS", 4),
            batch_chunk_size=_env_int("BATCH_CHUNK_SIZE", 10),
            alert_webhook_url=_env("ALERT_WEBHOOK_URL"),
            alert_email_from=_env("ALERT_EMAIL_FROM"),
            alert_email_to=_env("ALERT_EMAIL_TO"),
            alert_smtp_host=_env("ALERT_SMTP_HOST", "smtp.gmail.com"),
            alert_smtp_port=_env_int("ALERT_SMTP_PORT", 587),
            alert_smtp_user=_env("ALERT_SMTP_USER"),
            alert_smtp_pass=_env("ALERT_SMTP_PASS"),
        )

    # -- derived state --------------------------------------------------

    @property
    def generation_mode(self) -> str:
        """'claude' when an API key is present, otherwise 'template-fallback'."""
        return "claude" if self.anthropic_api_key else "template-fallback"

    @property
    def persistence_mode(self) -> str:
        if self.supabase_url and (self.supabase_service_key or self.supabase_anon_key):
            return "supabase"
        return "local-files" if self.allow_local_store_fallback else "none"

    @property
    def uses_service_key(self) -> bool:
        """
        True when the Supabase service role key is configured.

        The service role bypasses Row Level Security, so when this is true the
        database enforces no tenant isolation and the application layer is the
        only thing doing so. Surfaced by `doctor` deliberately.
        """
        return bool(self.supabase_service_key)

    # -- validation -----------------------------------------------------

    def problems(self, mode: Mode = "cli") -> list[str]:
        """Every configuration problem for this mode, worst first. Empty is good."""
        found: list[str] = []

        if self.log_level not in {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}:
            found.append(
                f"LOG_LEVEL={self.log_level!r} is not a valid level "
                "(CRITICAL, ERROR, WARNING, INFO, DEBUG)"
            )
        if self.log_format not in {"json", "text"}:
            found.append(f"LOG_FORMAT={self.log_format!r} must be 'json' or 'text'")
        if not (1 <= self.port <= 65535):
            found.append(f"PORT={self.port} is outside 1-65535")
        if self.batch_max_workers < 1:
            found.append(f"BATCH_MAX_WORKERS={self.batch_max_workers} must be >= 1")
        if self.batch_chunk_size < 1:
            found.append(f"BATCH_CHUNK_SIZE={self.batch_chunk_size} must be >= 1")

        if self.supabase_url and not self.supabase_url.startswith(("http://", "https://")):
            found.append("SUPABASE_URL must start with http:// or https://")
        if self.supabase_url and not (self.supabase_service_key or self.supabase_anon_key):
            found.append(
                "SUPABASE_URL is set but neither SUPABASE_SERVICE_KEY nor "
                "SUPABASE_ANON_KEY is — the client cannot authenticate"
            )
        if (self.supabase_service_key or self.supabase_anon_key) and not self.supabase_url:
            found.append("A Supabase key is set but SUPABASE_URL is not")

        # Partial alert config is worse than none: it looks configured and
        # silently never delivers.
        email_fields = {
            "ALERT_EMAIL_FROM": self.alert_email_from,
            "ALERT_EMAIL_TO": self.alert_email_to,
            "ALERT_SMTP_USER": self.alert_smtp_user,
            "ALERT_SMTP_PASS": self.alert_smtp_pass,
        }
        set_fields = [k for k, v in email_fields.items() if v]
        if set_fields and len(set_fields) != len(email_fields):
            missing = sorted(set(email_fields) - set(set_fields))
            found.append(
                "Email alerting is partially configured and will never send. "
                f"Missing: {', '.join(missing)}"
            )

        if mode == "server":
            if self.persistence_mode == "none":
                found.append(
                    "No persistence configured. Set SUPABASE_URL and a key, or set "
                    "ALLOW_LOCAL_STORE_FALLBACK=1 to accept that state is written to "
                    "the container filesystem and lost on every redeploy."
                )
        return found

    def require(self, mode: Mode = "cli") -> "Settings":
        """Raise SettingsError listing every problem, or return self."""
        found = self.problems(mode)
        if found:
            listed = "\n".join(f"  - {p}" for p in found)
            raise SettingsError(
                f"Configuration is not valid for {mode} mode:\n{listed}"
            )
        return self

    # -- display ---------------------------------------------------------

    def redacted(self) -> dict[str, str]:
        """Every setting, with secrets masked. Safe to log or print."""
        out: dict[str, str] = {}
        for key, value in sorted(vars(self).items()):
            name = key.upper()
            text = str(value)
            if any(name.endswith(s) for s in _SECRET_SUFFIXES) and text:
                text = f"set ({len(text)} chars)"
            elif not text:
                text = "(unset)"
            out[name] = text
        return out


def load(mode: Mode = "cli", strict: bool = False) -> Settings:
    """
    Load settings from the environment.

    With strict=True the call raises rather than returning an invalid
    configuration — use it at server start-up so a bad deploy fails fast and
    visibly instead of serving broken requests.
    """
    settings = Settings.from_env()
    return settings.require(mode) if strict else settings

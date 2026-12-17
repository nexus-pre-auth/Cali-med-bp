"""
Readiness checks, with no web dependency.

Deliberately separate from `app_factory`: `main.py doctor` must work on an
install that has no FastAPI, because the CLI commands are documented as having
no web dependency. Importing the web framework to answer "is my rule file
valid?" would break that.
"""
from __future__ import annotations

import json
from pathlib import Path

from src.settings import Settings

BASE_DIR = Path(__file__).resolve().parent.parent


def _check_rules() -> dict:
    """The engine is useless without its rule set; this is a hard requirement."""
    path = BASE_DIR / "data" / "hcai_rules.json"
    try:
        rules = json.loads(path.read_text())
        if not isinstance(rules, list) or not rules:
            return {"ok": False, "detail": "rule file is empty or not a list"}
        return {"ok": True, "detail": f"{len(rules)} rules"}
    except FileNotFoundError:
        return {"ok": False, "detail": f"missing {path.name}"}
    except json.JSONDecodeError as exc:
        return {"ok": False, "detail": f"invalid JSON: {exc.msg}"}


def _check_knowledge_base() -> dict:
    """
    RAG grounding. Degraded rather than fatal: the generator falls back to
    templates, so the service still answers — it just answers less well.
    """
    try:
        from src.rag.knowledge_base import HCAIKnowledgeBase
        count = HCAIKnowledgeBase().count()
        if count <= 0:
            return {"ok": False, "fatal": False,
                    "detail": "index empty — run `python main.py index-kb`"}
        return {"ok": True, "detail": f"{count} documents"}
    except Exception as exc:                      # noqa: BLE001 - probe must not raise
        return {"ok": False, "fatal": False, "detail": f"{type(exc).__name__}: {exc}"}


def _check_settings(settings: Settings) -> dict:
    problems = settings.problems("server")
    if problems:
        return {"ok": False, "detail": "; ".join(problems)}
    return {"ok": True, "detail": f"persistence={settings.persistence_mode}, "
                                  f"generation={settings.generation_mode}"}


def readiness(settings: Settings) -> tuple[bool, dict]:
    """(ready, report). Not ready when any check marked fatal fails."""
    checks = {
        "rules": _check_rules(),
        "settings": _check_settings(settings),
        "knowledge_base": _check_knowledge_base(),
    }
    ready = all(c["ok"] for c in checks.values() if c.get("fatal", True))
    return ready, {
        "ready": ready,
        "checks": checks,
        "degraded": [n for n, c in checks.items()
                     if not c["ok"] and not c.get("fatal", True)],
    }

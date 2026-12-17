"""
Structured logging.

Why this exists
---------------
`src/` contained 41 `print()` calls and zero loggers. On a platform, print goes
to stdout as an undifferentiated string: no level, so nothing can be filtered or
alerted on; no timestamp of the process's own; no way to tie lines from one
request together; and no way to turn detail up in production without a redeploy.

The repository review found failures that print and move on — a Supabase write
falling back to a local file, a negated keyword being excluded. Those are exactly
the events that must be queryable later, which means structured records, not prose.

JSON by default because log platforms parse it. `LOG_FORMAT=text` gives readable
lines for a terminal.
"""
from __future__ import annotations

import contextvars
import json
import logging
import sys
import uuid
from typing import Any

# Correlates every record emitted while handling one request.
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default=""
)

# Attributes present on every LogRecord; anything else was passed as `extra`
# and belongs in the output.
_STANDARD = frozenset(vars(logging.LogRecord("", 0, "", 0, "", (), None)).keys()) | {
    "asctime", "message", "taskName",
}

# Keys this formatter writes itself. An extra using one of these is re-keyed
# with a ctx_ prefix so it cannot forge a timestamp, severity or logger name.
_OWNED = frozenset({"ts", "level", "logger", "msg", "request_id", "exception"})


class JsonFormatter(logging.Formatter):
    """One JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }

        request_id = request_id_var.get()
        if request_id:
            payload["request_id"] = request_id

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        # Structured context passed as logger.info("...", extra={"rule_id": ...})
        #
        # An extra may NOT overwrite a field this formatter owns. logging does
        # not reserve "level", so extra={"level": "critical"} on an INFO record
        # rendered that record as critical — a severity an aggregator would act
        # on, invented by a caller describing something else. A colliding key
        # is kept under a ctx_ prefix rather than dropped, so no context is
        # lost and the real severity still wins.
        for key, value in record.__dict__.items():
            if key in _STANDARD or key.startswith("_"):
                continue
            safe = f"ctx_{key}" if key in _OWNED else key
            payload[safe] = value if isinstance(
                value, (str, int, float, bool, type(None))
            ) else str(value)

        return json.dumps(payload, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    """Readable single lines for a terminal."""

    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)-7s %(name)s  %(message)s",
                         datefmt="%H:%M:%S")

    def format(self, record: logging.LogRecord) -> str:
        line = super().format(record)
        request_id = request_id_var.get()
        return f"{line}  [{request_id}]" if request_id else line


# Third-party loggers that emit a line per HTTP call or per model load. Matched
# by PREFIX, not exact name: httpx 0.29 registers both "httpx" and "httpx2", and
# an exact-name list silently missed the second. Prefix matching also covers
# descendants such as "httpcore.connection" and any future variant.
_NOISY_PREFIXES = (
    "httpx", "httpcore", "urllib3", "chromadb", "sentence_transformers",
    "transformers", "torch", "uvicorn.access",
)


class _NoiseFilter(logging.Filter):
    """Drop sub-warning records from chatty third-party libraries."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno >= logging.WARNING:
            return True
        return not record.name.startswith(_NOISY_PREFIXES)


def configure(level: str = "INFO", fmt: str = "json") -> None:
    """
    Install the root handler. Safe to call more than once.

    Writes to stdout, not stderr: platforms treat stderr as failure output, and
    an INFO line is not a failure.
    """
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if fmt == "json" else TextFormatter())
    handler.addFilter(_NoiseFilter())

    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))


def new_request_id() -> str:
    """Set and return a fresh request id for the current context."""
    request_id = uuid.uuid4().hex[:12]
    request_id_var.set(request_id)
    return request_id


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)

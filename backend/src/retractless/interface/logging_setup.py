"""Logging that never records document text (spec 5, 11.3, 16): only allow-listed metadata."""

from __future__ import annotations

import json
import logging
import os

ALLOWED_FIELDS = (
    "rule_id",
    "status",
    "duration_ms",
    "error_type",
    "event",
    "count",
    "model_id",
    "source_format",
    "size_bytes",
    "cache_hit",
    "regimes",
    "path",
    "status_code",
)
_STANDARD = set(vars(logging.makeLogRecord({})))


class MetadataOnlyFormatter(logging.Formatter):
    """Outputs JSON with the event name and allow-listed fields only. Message arguments and any
    other ``extra`` field (which could carry document text) are dropped."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "level": record.levelname,
            "logger": record.name,
            "event": str(record.msg)[:80],
        }
        for key in ALLOWED_FIELDS:
            if key in record.__dict__ and key not in _STANDARD:
                payload[key] = record.__dict__[key]
        if record.exc_info and record.exc_info[0] is not None:
            payload["error_type"] = record.exc_info[0].__name__
        return json.dumps(payload, default=str)


def configure_logging(level: str | None = None) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(MetadataOnlyFormatter())
    root = logging.getLogger("retractless")
    root.handlers = [handler]
    root.propagate = False
    root.setLevel(level or os.environ.get("RETRACTLESS_LOG_LEVEL", "WARNING"))

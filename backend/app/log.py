"""Structured JSON logging. Context such as `draft_id` and `operator_id` is bound once
and added to every log line emitted while it is bound."""

import json
import logging
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any, TextIO

_context: ContextVar[dict[str, str]] = ContextVar("log_context")


@contextmanager
def log_context(**fields: object) -> Iterator[None]:
    """Add fields to every log line emitted inside this block."""
    token = _context.set({**_context.get({}), **{k: str(v) for k, v in fields.items()}})
    try:
        yield
    finally:
        _context.reset(token)


# A Telegram bot token as it appears in Bot API URLs: bot<id>:<secret>.
_BOT_TOKEN = re.compile(r"bot\d+:[A-Za-z0-9_-]+")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            **_context.get({}),
        }
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        # The bot token grants full control of the bot; it never reaches the logs, whatever
        # library or exception message carries it.
        return _BOT_TOKEN.sub("bot<redacted>", json.dumps(line, default=str))


def configure_logging(level: str, *, stream: TextIO = sys.stdout) -> None:
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # httpx logs every request URL at INFO; Bot API URLs embed the token.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    # Route uvicorn's own loggers through the JSON handler too.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True

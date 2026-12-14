"""Structured JSON logging with request ids and redaction (spec J5; never log secrets or personal data)."""

from __future__ import annotations

import logging
import sys
from collections.abc import MutableMapping
from typing import Any

import structlog

from examverse_api.core.request_context import current_request_id

# Keys whose values are always replaced. Matching is by substring on the lower-cased key.
_REDACT_SUBSTRINGS = (
    "password",
    "token",
    "secret",
    "authorization",
    "cookie",
    "totp",
    "otp",
    "api_key",
    "email",
    "phone",
    "date_of_birth",
    "dob",
    "evidence",
)
REDACTED = "[redacted]"


def redact(_: Any, __: str, event_dict: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    for key in list(event_dict.keys()):
        if key == "event":
            continue
        lk = key.lower()
        if lk == "code" or any(s in lk for s in _REDACT_SUBSTRINGS):
            event_dict[key] = REDACTED
    return event_dict


def add_request_id(_: Any, __: str, event_dict: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    rid = current_request_id()
    if rid:
        event_dict.setdefault("request_id", rid)
    return event_dict


def configure_logging(service: str, level: str = "INFO") -> None:
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            add_request_id,
            redact,
            structlog.processors.dict_tracebacks,
            structlog.processors.EventRenamer("message"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
    structlog.contextvars.bind_contextvars(service=service)

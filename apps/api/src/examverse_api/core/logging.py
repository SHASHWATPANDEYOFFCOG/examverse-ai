"""Structured JSON logging with request ids and redaction (spec J5; never log secrets or personal data)."""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import MutableMapping
from typing import Any

import structlog
from structlog.tracebacks import ExceptionDictTransformer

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


# Exception messages can quote data: database errors repeat row values ("Key (email)=(a@b.example) already exists").
_KEY_VALUE = re.compile(r"(Key \([^)]*\))=\((.*?)\)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_LONG_DIGITS = re.compile(r"\d{10,}")

# Tracebacks without frame locals: locals hold passwords, tokens and request bodies. structlog shows them by default.
_tracebacks = structlog.processors.ExceptionRenderer(ExceptionDictTransformer(show_locals=False))


def scrub_message(text: str) -> str:
    text = _KEY_VALUE.sub(r"\1=([redacted])", text)
    text = _EMAIL.sub("[email]", text)
    return _LONG_DIGITS.sub("[number]", text)


def scrub_exceptions(_: Any, __: str, event_dict: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    for exc in event_dict.get("exception") or []:
        if isinstance(exc, dict):
            if isinstance(exc.get("exc_value"), str):
                exc["exc_value"] = scrub_message(exc["exc_value"])
            for frame in exc.get("frames") or []:
                if isinstance(frame, dict):
                    frame.pop("locals", None)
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
            _tracebacks,
            scrub_exceptions,
            structlog.processors.EventRenamer("message"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
    structlog.contextvars.bind_contextvars(service=service)

"""Tracing hook and access/error logs: route templates only, never raw paths, queries, IPs, agents or frame locals."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from examverse_api.core import telemetry
from examverse_api.core.config import get_settings
from examverse_api.main import create_app

SECRET_TOKEN = "gt_SECRET-guardian-token-value"
EMAIL = "someone.private@example.test"


def test_tracing_is_off_without_an_endpoint() -> None:
    get_settings.cache_clear()
    settings = get_settings().model_copy(update={"otel_exporter_otlp_endpoint": None})
    app = create_app(settings)
    assert app.state.tracer_provider is None
    assert not any("OpenTelemetry" in type(m.cls).__name__ + str(m.cls) for m in app.user_middleware)


@pytest.fixture
def traced(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    monkeypatch.setattr(telemetry, "_otlp_exporter", lambda endpoint: exporter)
    get_settings.cache_clear()
    settings = get_settings().model_copy(update={"otel_exporter_otlp_endpoint": "http://collector.invalid:4318"})
    return create_app(settings), exporter


async def test_spans_and_logs_carry_route_templates_and_no_secrets_or_personal_data(
    traced: tuple[Any, InMemorySpanExporter], capsys: pytest.CaptureFixture[str]
) -> None:
    app, exporter = traced
    assert app.state.tracer_provider is not None
    # No database in unit tests: the routes fail with 500 after routing, which also exercises the error log path.
    transport = httpx.ASGITransport(app=app, client=("203.0.113.7", 50123), raise_app_exceptions=False)
    async with httpx.AsyncClient(
        transport=transport, base_url="https://api.examverse.test", headers={"User-Agent": "UA-private-device/1.0"}
    ) as http:
        await http.get(f"/api/v1/consent/guardian/{SECRET_TOKEN}")
        await http.get("/api/v1/admin/users", params={"email": EMAIL})
        await http.get("/api/v1/health/live")
    assert app.state.tracer_provider.force_flush()

    spans = exporter.get_finished_spans()
    routes = {s.attributes.get("http.route") for s in spans if s.attributes}
    assert "/api/v1/consent/guardian/{token}" in routes
    assert "/api/v1/admin/users" in routes
    assert not any("health" in str(r) for r in routes), "health probes are excluded"

    dump = repr([(s.name, dict(s.attributes or {}), [dict(e.attributes or {}) for e in s.events]) for s in spans])
    logs = capsys.readouterr().out
    assert '"route": "/api/v1/consent/guardian/{token}"' in logs
    assert "unhandled_exception" in logs
    for forbidden in (SECRET_TOKEN, EMAIL, "someone.private", "203.0.113.7", "UA-private-device"):
        assert forbidden not in dump, f"span: {forbidden}"
        assert forbidden not in logs, f"log: {forbidden}"
    assert '"locals"' not in logs


def test_exporter_sanitises_attributes_and_exception_events() -> None:
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(telemetry.RedactingSpanExporter(exporter)))
    tracer = provider.get_tracer("test")
    with tracer.start_as_current_span("late", attributes={"http.route": "/x/{token}"}) as span:
        span.set_attribute("url.query", "email=" + EMAIL)
        span.set_attribute("client.address", "203.0.113.7")
        span.record_exception(ValueError(f"Key (email)=({EMAIL}) already exists"))
    (exported,) = exporter.get_finished_spans()
    attrs = dict(exported.attributes or {})
    assert attrs == {"http.route": "/x/{token}", "url.query": telemetry.REDACTED, "client.address": telemetry.REDACTED}
    message = str((exported.events[0].attributes or {})["exception.message"])
    assert EMAIL not in message and "Key (email)=([redacted])" in message

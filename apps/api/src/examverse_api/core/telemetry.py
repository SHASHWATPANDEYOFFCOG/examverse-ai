"""OpenTelemetry tracing hook (spec Part C, ROADMAP M1). Off unless `OTEL_EXPORTER_OTLP_ENDPOINT` is configured.

Privacy: spans carry the route *template* only (`http.route`, span name). Raw paths and query strings can hold secrets
or personal data (`/consent/guardian/{token}`, `/admin/users?email=`), and client addresses and user agents are personal
data, so those attributes are replaced in the copy that is exported.

Export runs on the SDK's background thread (BatchSpanProcessor): a slow or absent collector never blocks a request,
which keeps the exam pool's no-slow-calls rule intact.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import FastAPI
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import Event, ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanExportResult

from examverse_api.core.config import Settings
from examverse_api.core.logging import scrub_message

REDACTED = "[redacted]"

# Old and stable HTTP semantic-convention names: the instrumentation emits one set or both depending on
# OTEL_SEMCONV_STABILITY_OPT_IN, so both are covered.
SENSITIVE_ATTRIBUTES = frozenset(
    {
        "http.target",
        "http.url",
        "url.full",
        "url.path",
        "url.query",
        "net.peer.ip",
        "net.sock.peer.addr",
        "client.address",
        "client.port",
        "network.peer.address",
        "http.client_ip",
        "http.user_agent",
        "user_agent.original",
    }
)

# Health probes would dominate the traces and say nothing.
EXCLUDED_URLS = "api/v1/health/live,api/v1/health/ready"


class RedactingSpanExporter(SpanExporter):
    """Exports a sanitised copy of every span. Redaction sits at the export boundary because the instrumentation adds
    URL and client attributes at different points of a span's life; nothing leaves the process unsanitised."""

    def __init__(self, inner: SpanExporter) -> None:
        self._inner = inner

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self._inner.export([sanitise(span) for span in spans])

    def shutdown(self) -> None:
        self._inner.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return self._inner.force_flush(timeout_millis)


def _clean(attributes: Mapping[str, Any] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in (attributes or {}).items():
        if key in SENSITIVE_ATTRIBUTES:
            out[key] = REDACTED
        elif isinstance(value, str):
            # Exception messages recorded as span events can quote row values, like the logs (core.logging).
            out[key] = scrub_message(value)
        else:
            out[key] = value
    return out


def sanitise(span: ReadableSpan) -> ReadableSpan:
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=_clean(span.attributes),
        events=[Event(e.name, _clean(e.attributes), e.timestamp) for e in span.events],
        links=span.links,
        kind=span.kind,
        status=span.status,
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


def _otlp_exporter(endpoint: str) -> SpanExporter:
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    return OTLPSpanExporter(endpoint=endpoint.rstrip("/") + "/v1/traces", timeout=5)


def configure_tracing(app: FastAPI, settings: Settings, exporter: SpanExporter | None = None) -> TracerProvider | None:
    """Instrument `app` when an OTLP endpoint is configured (or an exporter is injected by tests).

    Returns the provider so the lifespan can flush and shut it down; None when tracing is off. The global tracer
    provider is never set, so separate app instances (tests, the two pool roles) stay independent.
    """
    if exporter is None:
        if not settings.otel_exporter_otlp_endpoint:
            return None
        exporter = _otlp_exporter(settings.otel_exporter_otlp_endpoint)
    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": settings.service_name,
                "service.namespace": "examverse",
                "deployment.environment.name": settings.environment,
                "examverse.api_role": settings.api_role,
            }
        )
    )
    provider.add_span_processor(BatchSpanProcessor(RedactingSpanExporter(exporter)))
    FastAPIInstrumentor.instrument_app(
        app,
        tracer_provider=provider,
        excluded_urls=EXCLUDED_URLS,
        # The per-message receive/send spans add volume without information.
        exclude_spans=["receive", "send"],
    )
    return provider

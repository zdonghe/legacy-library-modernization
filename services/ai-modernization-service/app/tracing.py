"""Optional OpenTelemetry tracing middleware for the FastAPI AI service.

Enabled only when OTEL_EXPORTER_OTLP_TRACES_ENDPOINT is set (local stack sets
http://localhost:4318/v1/traces when the collector is running). Unit tests and
CI in-process evaluation run without a collector and stay no-op.
"""
from __future__ import annotations

import os
from typing import Any


def configure_tracing(app: Any) -> bool:
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "").strip()
    if not endpoint:
        return False
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.propagate import extract
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from starlette.middleware.base import BaseHTTPMiddleware

        provider = TracerProvider(resource=Resource.create({"service.name": "ai-modernization-service"}))
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
        trace.set_tracer_provider(provider)
        tracer = trace.get_tracer("ai-modernization-service")

        class TracingMiddleware(BaseHTTPMiddleware):
            async def dispatch(self, request, call_next):
                carrier = {k.lower(): v for k, v in request.headers.items()}
                parent_context = extract(carrier)
                with tracer.start_as_current_span(
                    f"{request.method} {request.url.path}",
                    context=parent_context,
                    kind=trace.SpanKind.SERVER,
                ) as span:
                    span.set_attribute("http.request.method", request.method)
                    span.set_attribute("url.path", request.url.path)
                    span.set_attribute("http.route", request.url.path)
                    try:
                        response = await call_next(request)
                    except Exception:
                        span.set_attribute("error", True)
                        raise
                    span.set_attribute("http.response.status_code", response.status_code)
                    return response

        app.add_middleware(TracingMiddleware)
        return True
    except Exception:
        return False

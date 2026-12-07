"""Opt-in, privacy-conscious OpenTelemetry for the local API."""

from __future__ import annotations

import os
from time import perf_counter
from typing import Any


class RequestTelemetry:
    """Export low-cardinality request spans and metrics through OTLP/HTTP."""

    def __init__(self, app: Any) -> None:
        from opentelemetry import metrics, propagate, trace
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.trace import Status, StatusCode

        resource = Resource.create({"service.name": "tawzeefai-api"})
        self._tracer_provider = TracerProvider(resource=resource)
        self._tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        metric_reader = PeriodicExportingMetricReader(OTLPMetricExporter())
        self._meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
        tracer = trace.get_tracer("tawzeefai.http", tracer_provider=self._tracer_provider)
        meter = metrics.get_meter("tawzeefai.http", meter_provider=self._meter_provider)
        request_count = meter.create_counter("http.server.request.count", unit="{request}")
        request_duration = meter.create_histogram("http.server.request.duration", unit="s")

        class Middleware:
            def __init__(self, inner: Any) -> None:
                self.inner = inner

            async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
                if scope.get("type") != "http":
                    await self.inner(scope, receive, send)
                    return

                method = str(scope.get("method", "GET")).upper()
                if method not in {
                    "GET",
                    "POST",
                    "PUT",
                    "DELETE",
                    "PATCH",
                    "HEAD",
                    "OPTIONS",
                    "TRACE",
                    "CONNECT",
                }:
                    method = "_OTHER"
                status_code = 500

                async def capture_status(message: dict) -> None:
                    nonlocal status_code
                    if message.get("type") == "http.response.start":
                        status_code = int(message.get("status", 500))
                    await send(message)

                headers = {
                    key.decode("latin-1"): value.decode("latin-1")
                    for key, value in scope.get("headers", ())
                }
                parent = propagate.extract(headers)
                started = perf_counter()
                with tracer.start_as_current_span("http.server.request", context=parent) as span:
                    span.set_attribute("http.request.method", method)
                    try:
                        await self.inner(scope, receive, capture_status)
                    except BaseException as exc:
                        # Exception messages and stack traces may contain user data.
                        span.set_attribute("error.type", type(exc).__name__)
                        span.set_status(Status(StatusCode.ERROR))
                        status_code = max(status_code, 500)
                        route = scope.get("route")
                        attributes = {
                            "http.request.method": method,
                            "http.route": str(getattr(route, "path", "unmatched")),
                            "http.response.status_code": status_code,
                            "error.type": type(exc).__name__,
                        }
                        request_count.add(1, attributes)
                        request_duration.record(perf_counter() - started, attributes)
                        raise
                    route = scope.get("route")
                    route_name = getattr(route, "path", "unmatched")
                    attributes = {
                        "http.request.method": method,
                        "http.route": str(route_name),
                        "http.response.status_code": status_code,
                    }
                    span.set_attribute("http.route", str(route_name))
                    span.set_attribute("http.response.status_code", status_code)
                    if status_code >= 500:
                        span.set_status(Status(StatusCode.ERROR))
                    request_count.add(1, attributes)
                    request_duration.record(perf_counter() - started, attributes)

        self.middleware = Middleware(app)

    def shutdown(self) -> None:
        self._tracer_provider.shutdown()
        self._meter_provider.shutdown()


def configure_observability(app: Any) -> RequestTelemetry | None:
    """Install telemetry only when explicitly enabled and the optional extra exists."""
    if os.environ.get("TAWZEEF_OTEL_ENABLED") != "1":
        return None

    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint:
        raise RuntimeError(
            "Set OTEL_EXPORTER_OTLP_ENDPOINT to a trusted OTLP/HTTP collector before enabling telemetry."
        )
    try:
        telemetry = RequestTelemetry(app)
    except ImportError as exc:
        raise RuntimeError(
            "Install the optional observability dependencies with `uv sync --extra observability`."
        ) from exc
    app.add_middleware(type(telemetry.middleware))
    return telemetry

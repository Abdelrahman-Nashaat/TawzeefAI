# Optional OpenTelemetry

The local SQLite application and experimental PostgreSQL API can export HTTP request traces and metrics to an OTLP/HTTP collector. Telemetry is disabled by default. Start a local Collector or another trusted OTLP/HTTP endpoint first; then set `OTEL_EXPORTER_OTLP_ENDPOINT` to its base URL (commonly `http://127.0.0.1:4318`) and start the application with `-Observability`:

```powershell
$env:OTEL_EXPORTER_OTLP_ENDPOINT = 'http://127.0.0.1:4318'
& .\start-demo.ps1 -Observability
```

For the disposable PostgreSQL slice, add `-Observability` to `start-postgres-demo.ps1`. The optional Python dependencies are installed by the launcher only when this switch is selected.

Each HTTP request exports a span and contributes to request-count and request-duration instruments. Attributes are limited to the HTTP method, matched route template, response status, and (for raised exceptions) the exception class. The middleware does not record query strings, raw paths, request or response bodies, headers, user identifiers, exception messages, or stack traces. Route templates can still reveal which feature was used, so send telemetry only to a collector you control and review your organization’s retention/access settings.

The application does not start a collector, create a hosted observability account, or enable telemetry by itself. An endpoint must be configured explicitly whenever `-Observability` is used. No provider API key is needed for a local collector.

## Local smoke verification

On 5 December 2026, a temporary in-process OTLP/HTTP receiver accepted one trace export and one metrics export from a synthetic FastAPI request. The exported protobuf payloads did not contain the synthetic path identifier or query value. No external collector, dashboard, or hosted observability service was used; deployment and retention policy remain to be configured for a team environment.

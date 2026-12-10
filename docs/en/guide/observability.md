---
title: Observability Guide
---

The metrics + tracing + traceid toolkit, with instrumentation on both the Hertz and Kitex sides.

## Prometheus Metrics (oekit/metrics)

```go
import (
    "github.com/oekit/metrics"
    hertzmetrics "github.com/oekit/hertz/metrics"
)

metrics.Init("my-service")
h.GET("/metrics", hertzmetrics.MetricsHandler())
// or in one shot:
hertzmetrics.InitAndRegister("my-service", h)
```

The resilience metrics family (`metrics/resilience`) covers breaker state/transitions/rejections and retry counts
across the httpx / nns-endpoint / kitex paths; labels uniformly carry `service` and `kind`.
Since v0.4.3 an optional `caller` label identifies the calling face (`InitService`
prebuilt series set it automatically; custom faces pass it via `MetricsOption`).

## OpenTelemetry Tracing (oekit/tracing)

```go
provider, err := tracing.Init(tracing.Config{
    ServiceName: "my-service",
    Endpoint:    "otel-collector:4317",  // empty = local provider only, zero network
    Insecure:    true,
})
defer provider.Shutdown(context.Background())
```

### OTLP/HTTP Backend (Langfuse / SaaS-style, since v0.3.0)

`Config.Protocol` selects the export protocol (`grpc` default / `http`), `Config.Headers` carries auth headers.
**The global side effects of `Init` are identical under both protocols** — TracerProvider + MeterProvider
(including Go runtime metrics) + propagator + shutting down the replaced old provider; the only difference is the transport layer.

```go
provider, err := tracing.Init(tracing.Config{
    ServiceName: "my-service",
    Endpoint:    "https://cloud.example.com/api/public/otel/v1/traces",
    Protocol:    tracing.ProtocolHTTP,
    Headers:     map[string]string{"Authorization": "Bearer " + token},
})
```

Under the http protocol `Endpoint` accepts three forms:

| Form | Example | Actual traces / metrics paths |
|---|---|---|
| full signal URL | `https://host/api/otel/v1/traces` | `/api/otel/v1/traces` and `/api/otel/v1/metrics` (same prefix, swapped name) |
| base URL | `https://host`, `https://host/api/otel` | base + `/v1/traces` and `/v1/metrics` |
| host:port without scheme | `otel-collector:4318` | same as above; scheme decided by `Insecure` |

Do **not** embed credentials in the endpoint (`https://user:pass@host` errors out immediately) — credentials go through
`Headers`; credentials in the URL end up in access logs and proxy logs.

> [!IMPORTANT] Why This Deserves Its Own Section
> > Previously OTLP/HTTP could only bypass `tracing.Init` and hand-roll the whole wiring; missing the propagator / metrics /
> > old-provider shutdown left **silent** gaps: outbound requests carried no `traceparent` (cross-service
> > trace broken with no error), the process had no Go runtime metrics, and repeated `Init` calls did not shut down the
> > old provider. Switching protocols should switch a transport, not an entire set of observability semantics.

## Framework Mounting (pick one, do not stack)

| Framework | OTel (new ecosystem) | OpenTracing (legacy ecosystem) |
|---|---|---|
| Hertz | oekit/hertz → hertzotel.NewServerTracing() | oekit/hertz → hertztracer |
| Kitex | oekit/kitex → NewServerTracingSuite() | hertz-contrib/tracer bridged by hand |

> [!WARNING] Note
> > **Pick one**: stacking OTel and OpenTracing in the same service double-instruments (two spans per request).

## trace_id: The Thread That Ties the Whole Trace Together

```go
// inject at the HTTP entry point (TraceID is built into the middleware stack)
h.Use(traceid.Middleware()...)
// extract at any layer
id := traceid.FromContext(ctx)
// cross-RPC propagation: Kitex via kitexmeta (TTHeader), outbound HTTP via httpx WithTracePropagation
```

logx's `Ctx*` methods read trace_id from ctx automatically and output `[trace=xxx]`;
bare slog projects use `logx.TraceHandler(handler)` to inject trace_id into any slog.Handler automatically
(see the [Logging Guide](/en/guide/logging.html));
the response body `ResponseMiddleware` also backfills a `trace_id` field so user-reported issues are directly traceable.

## Using the Resilience Metrics

```bash
# breaker state / transitions / rejections / retries — same across the httpx, nns-endpoint, kitex paths
http_client_breaker_state{service="payment",kind="httpx"} 1
http_client_retry_attempts_total{service="payment",kind="httpx"} 42
```

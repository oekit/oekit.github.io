---
title: HTTP Service Guide
---

config + gorm + crud + middleware + hertz + nns + bootstrap: build a production-grade HTTP service from scratch.

## Dependencies

```bash
go get github.com/oekit/core github.com/oekit/logx github.com/oekit/registry \
  github.com/oekit/gormx github.com/oekit/middleware github.com/oekit/hertz github.com/oekit/bootstrap
```

## 1. Configuration Loading

```go
import "github.com/oekit/core/config"

func init() { config.LoadDotEnv(".env") }          // optional: local .env
cfg, err := config.LoadBootstrap[MyConfig]("dev")   // auto-selects etc/config-dev.yaml
_ = config.ApplyEnvOverlay(&cfg)                    // env takes precedence over config files (12-factor, since core v0.8.0)
token := config.Get("API_TOKEN")                    // environment variables take precedence
d := config.ParseDuration(cfg.WorkerInterval, time.Second)
```

> Config loading has moved from `registry/config` to `core/config` (2026-10-16, core v0.4.0);
> the Nacos remote config source adapter remains at `registry/nacos.NewConfigSource`.
> For multi-source overlay with hot reload (e.g. "yaml baseline + Nacos overrides"), use
> `config.NewOverlaySource(base, override...)` with `ConfigWatcher[T]`; `default/env/range/options`
> struct tag validation works out of the box.

### Three loading entry points (since core v0.11.0)

Where the config comes from determines which entry point to use — all three **share the same
decoding pipeline**, so tag validation and strict-mode diagnostics are **source-independent**:

```go
// ① etc/ convention: etc/config.yaml → etc/config-<envFlag>.yaml
cfg, err := config.LoadBootstrap[MyConfig]("dev")

// ② arbitrary path: CLI -config flag, fixed mount point inside a container (e.g. /app/plugins.yaml)
err = config.LoadFile("/app/plugins.yaml", &cfg)

// ③ byte source: API delivery, template rendering, test fixtures
err = config.Unmarshal([]byte(raw), &cfg)
```

> ⚠️ `Unmarshal` is "**yaml wins over env**": non-zero env values do **not** override file values.
> For 12-factor (env wins) semantics, call `config.ApplyEnvOverlay(dst)` after yaml is populated.

### Strict mode: reject unknown keys (since core v0.10.0)

Default behavior is unchanged (unknown keys silently ignored); pass `config.WithStrict()` and
**unknown keys are rejected outright**. The error answers three things at once — **which level
has the mistake** (nested path), **which keys are legal at that level**, and **whether you meant
something else** (near-miss spelling suggestions):

```go
cfg, err := config.LoadBootstrap[MyConfig]("dev", config.WithStrict())
// parse config file etc/config-dev.yaml: config: unknown config key "llm.base_ur" (did you mean "base_url"?); legal keys at this level: api_key, base_url, timeout_ms
```

At most 12 legal keys are listed (listing every field of a 200+ field struct is just noise);
`UnknownKeyError` is an exported type — after `errors.As` you can read `Path` / `Legal` / `Near`
and handle it yourself. The error prefix differs by entry point: `LoadBootstrap`/`LoadFile` include
the file path, `Unmarshal` only has `parse config:`.

## 2. Storage layer: gormx + crud

```go
import (
    "github.com/oekit/gormx"
    "github.com/oekit/gormx/crud"
    "github.com/oekit/gormx/crud/gormrepo"
)

db, err := gormx.Open(dialector, gormx.WithConnectionPool(10, 100, time.Hour))
// second type param ID is the entity primary key type (since gormx v0.6.0): int64 auto-increment / string natural key / UUID all work
repo := gormrepo.NewGormRepository[Project, int64](db)
svc := crud.NewBaseService[Project, int64, CreateProjectReq, UpdateProjectReq](repo)
```

> [!TIP] Tip
> > **Concurrency semantics**: when the repo implements `TxRepository` (GormRepository already does),
> > Update automatically goes through "transaction + FOR UPDATE row-lock read" to eliminate lost updates;
> > a failing afterUpdate hook rolls back the whole operation.
> > Since gormx v0.17.0, `Delete` joins the same transactional symmetry (a failed delete or hook rolls back
> > the whole operation), and transaction-aware hooks were added:
> > `SetBeforeUpdateTx`/`SetAfterUpdateTx`/`SetBeforeDeleteTx`/`SetAfterDeleteTx` (hooks run inside the
> > transaction; a failure rolls everything back); `gormrepo.BatchCreate` wraps an explicit transaction —
> > no more partial commits even with `SkipDefaultTransaction` enabled.
> > `IntSoftDelete` (int soft-delete column) coexisting with unique indexes has a "dead rows hold the unique
> > key" trap; v0.17.0 documents the warning and ships the `UniqueAliveIndexSQL` DDL helper (unique index
> > over alive rows only).
> > To layer cache read/write orchestration onto CRUD (invalidate-after-write / invalidate-after-commit),
> > wrap the repo with `data/cached` — see the [Caching Guide](/en/guide/caching.html).

## 3. HTTP layer: crudh + middleware stack

```go
import (
    hertzserver "github.com/cloudwego/hertz/pkg/app/server"
    "github.com/oekit/hertz/crudh"
    mw "github.com/oekit/middleware"
)

h := hertzserver.New(hertzserver.WithHostPorts(":8080"))
// standard stack: TraceID → Recovery → Response → AccessLog (no forced metrics)
// Recovery in the stack — the engine has no default PanicHandler; without it a panic kills the connection
for _, m := range mw.DefaultMiddleware(mw.StackConfig{SkipPaths: []string{"/healthz"}}) {
    h.Use(m)
}
// add explicitly at the front of the stack when HTTP metrics are needed (since middleware v0.2.0 Prometheus is split out of the default stack)
pm := mw.NewPrometheusMetrics(mw.PrometheusConfig{ServiceName: "order-service"})
h.Use(pm.Middleware())
crudh.NewHandler(svc).RegisterRoutes(h.Group("/api/v1"), "/projects")
```

Common middleware (also in oekit/middleware):

```go
h.Use(mw.RateLimitMiddleware(mw.WithRateLimit(100, 200)))
h.Use(mw.BearerTokenAuth(mw.WithBearerToken(token), mw.WithAuthSkipPaths("/healthz")))
// contrib bridges: JWT/Sessions/Swagger/CSRF/pprof/Debug/Gzip/ETag/Lark… see the repo's contrib/ directory
```

> Three hard contracts of the rate-limit middleware since middleware v0.30.0: ① `RateFunc` must resolve a
> **stable quota for the same rate-limit key** (quota changes take effect via bucket-swap hot reload — do not
> flip it per request, otherwise the swap jitter shows up as anomalies in the metrics); ② `WithRateLimitMaxEntries(n)`
> capacity guard — a custom KeyFunc (e.g. bucketing by header API key) under flood grows the limiter table
> without bound; once the table is full, **unregistered keys** get 429 across the board; ③ an invalid quota
> from `RateFunc` panics by default (fail-fast); opt in to `RateLimitInvalidRateReject` when the config source
> may occasionally emit bad values and you prefer rejecting that request instead.

> **Cross-protocol reuse**: the same Recovery/AccessLog/metadata-propagation logic has a
> transport-agnostic version `mw/chainmw` (built on `core/chain` + `core/transport`) — Hertz
> services can use the root package stack directly, Kitex services reuse the same implementation
> via `kitex/chainmw.ToKitex` (the panic reporting hook is isolated, a monitoring SDK panic does
> not affect business logic; since middleware v0.30.0 the reporting hook also runs under a
> **time budget** — default 1s, adjustable via `WithRecoveryReporterBudget`; a slow reporter that
> exceeds it is abandoned with a log line instead of stalling the request path).
> Credential path redaction: `mw.WithAccessLogRedactPathPrefixes`.

### Scope boundary: services that own their response bodies (middleware v0.11.0+)

The standard stack targets services with a **unified response contract wrapped by middleware**
(handlers use `SuccessResp`/`ErrorResp` or return raw JSON, `ResponseMiddleware` normalizes to
`{code, data, message, trace_id}`). If responses are built by each handler itself (aligned with an
existing API, custom field names, null fields omitted entirely, etc.), do not let middleware take
over the response — two options:

```go
// one shot: TraceID → Recovery → AccessLog; response construction stays entirely in the handler
h.Use(mw.DefaultMiddleware(mw.StackConfig{DisableResponseWrap: true})...)

// hand-rolled: minimal safe stack + access log on demand
h.Use(mw.MinimalMiddleware()...)
h.Use(mw.AccessLogMiddleware())
```

To land access logs in your own `access_log` table use `WithAccessLogSink` — the same record (same
source as the logs, Path already redacted) is side-channeled to your DAO; `c` can read the userId
injected by the auth middleware; a sink error or panic is only logged as Warn and does not affect
the response; `SkipPaths` hits do not trigger. Middleware can also be assembled per route group
(Hertz `Use`/`Group` accept variadics — spread the stack slice with `...`, then layer your own
JWT/ApiKey inside the group):

```go
h.Use(mw.DefaultMiddleware(mw.StackConfig{
    DisableResponseWrap: true,
    SkipPaths:           []string{"/healthz", "/metrics"},
    AccessLogOptions: []mw.AccessLogOption{mw.WithAccessLogSink(
        func(ctx context.Context, c *app.RequestContext, rec mw.AccessRecord) error {
            uid, _ := c.Get("userId")
            return accessLogDAO.Save(ctx, uid, rec) // a save failure must not break the request
        })},
})...)
api := h.Group("/api", mw.DefaultMiddleware(cfg)...)
user := api.Group("/user", auth.Required(svc))
```

In every shape **Recovery is mandatory** (Hertz has no default PanicHandler; without it a panic
kills the connection outright); `mw.RecoveryMiddleware(mw.WithRecoveryErrorHandler(...))` lets you
swap in your own 500 response body.

## 4. Service registration: one line with nns

```go
import (
    "github.com/oekit/nns"
    nacospkg "github.com/oekit/registry/nacos"
    "github.com/oekit/registry"
)

nnsc := nns.New(nacospkg.Bootstrap{ServiceName: "order-service"},
    nns.WithStaticInstance("dep-svc", []registry.Instance{{IP: "10.0.0.1", Port: 9000}}))
_ = nnsc.Init(ctx, "order-service", []string{"dep-svc"})
// mock/local dev: nns.WithMockMode(true) — no Nacos dependency anywhere in the chain
```

## 5. Lifecycle: bootstrap + readiness gate

```go
import (
    "github.com/oekit/bootstrap"
    bootstrapnacos "github.com/oekit/bootstrap/nacos"
    "github.com/oekit/hertz"
)

b, _ := bootstrap.New(
    bootstrap.WithServiceName("order-service"),
    bootstrapnacos.WithNNS(cfg.Nacos, cfg.Port, cfg.DepServices), // service registry & discovery (inject as needed)
)
_ = b.Run(func(app *bootstrap.App) error {
    h := hertzserver.New(...)
    hertz.RunServer(app, "order-service", h,
        hertz.WithOnReady(func(ctx context.Context) { app.Ready() })) // readiness gate
    hertz.AddShutdownHook(h, func(ctx context.Context) error {
        return flushLastBatch(ctx)                 // flush data before shutdown
    })
    nnsc.RunWithLifecycle(app, "order-service", 8080,
        registry.WithWeight(99), registry.WithMetadata(map[string]string{"region": "cn-east"}))
    <-app.Context().Done() // block until SIGINT/SIGTERM; userFn returning = voluntary shutdown
    return nil
})
```

> [!WARNING] Readiness gate contract
> > **Since bootstrap/nacos v0.3.0, NNS registration is deferred until after `app.Ready()`**
> > (fixes the dual ordering bug "register before the server listens, deregister after the server
> > closes"): `hertz.WithOnReady` fires only after TCP probes to all HostPorts can establish a
> > connection (default timeout 5s, adjust with `hertz.WithReadyProbeTimeout`; a probe timeout
> > counts as startup failure and triggers graceful shutdown). **userFn must trigger `app.Ready()`**
> > (recommended: just use `WithOnReady`), otherwise the service never enters the registry. Shutdown
> > order is guaranteed by the lifecycle: nns deregister → server.Shutdown.

> [!WARNING] Note
> > **Timing constraints** (K8s must satisfy): client discovery delay < preStop grace < server max
> > delay < `ExitWaitTime` (default 5s, adjust with `server.WithExitWaitTime`) <
> > `terminationGracePeriodSeconds`. For long-running requests, raise ExitWaitTime (keep it below
> > the bootstrap per-resource shutdown budget; effective drain cap = min(the two)).

## 6. Health checks / metrics / SSE

```go
import (
    "github.com/oekit/bootstrap/healthz"
    hertzmetrics "github.com/oekit/hertz/metrics"
    ekitsse "github.com/oekit/hertz/sse"
)

// K8s liveness/readiness: concurrent checks, overall timeout, panic isolation
healthz.RegisterHealthRoutes(h, healthz.WithHealthCheck("db", pingDB))
// Prometheus (oekit/metrics)
h.GET("/metrics", hertzmetrics.MetricsHandler())
// SSE streaming push (based on Hertz official protocol/sse)
h.GET("/stream", func(ctx context.Context, c *app.RequestContext) {
    s := ekitsse.NewStream(c)
    defer s.Close()
    _ = s.Send("progress", map[string]any{"percent": 50})
})
```

> A business-level health gate (Ready only when dependencies are ready) can call `app.Ready()`
> after the `healthz` checks pass — TCP probing only guarantees "the port accepts connections",
> not business health.

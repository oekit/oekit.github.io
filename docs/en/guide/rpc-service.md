---
title: RPC Service Guide (Kitex)
---

kitex + hot-reloaded governance + BizError bridge + nns-endpoint circuit breaking & retry: the production hardening kit for CloudWeGo Kitex.

## Dependencies

```bash
go get github.com/oekit/kitex github.com/oekit/logx github.com/oekit/nns github.com/oekit/nns-endpoint github.com/oekit/bootstrap
```

> The kitex repo has been flattened to the module root (flattened in v0.6.0, the old `kitex/kitex`
> two-level directory removed): imports are always `github.com/oekit/kitex`.

## 1. Log bridging (klog → logx)

```go
import (
    "github.com/cloudwego/kitex/pkg/klog"
    logxkitexlog "github.com/oekit/logx/kitexlog"
)

klog.SetLogger(logxkitexlog.NewLogger(logx.NewSlogLogger("my-rpc")))
```

> `kitex.NewLogger` in the kitex repo is a Deprecated alias of the same implementation; new code
> should use `logx/kitexlog` directly.

## 2. Server side

```go
import ekitkitex "github.com/oekit/kitex"

svr := echo.NewServer(handler,
    server.WithSuite(ekitkitex.NewServerTracingSuite()),  // OTel
    server.WithMiddleware(ekitkitex.NewPanicLogMiddleware()), // structured panic logging, passed through as-is
)
ekitkitex.RunServer(app, "echo-service", svr,
    ekitkitex.WithOnReady(func(ctx context.Context) { app.Ready() })) // readiness gate: deferred registration
// catch-all for kitex internal goroutine panics:
ekitkitex.SetDefaultPanicHandler()
```

> **Readiness gate contract** (since bootstrap/nacos v0.3.0): trigger `app.Ready()` inside
> `WithOnReady` (fires after the TCP probe passes; `WithReadyProbeTimeout` defaults to 5s /
> `WithReadyAddr` can probe a separate address) — only then does NNS registration happen; without
> it the service never enters the registry. Shutdown order is automatically guaranteed: nns
> deregistration before server close.

## 3. Client side: hot-reloaded governance config

```go
gov, _ := ekitkitex.NewGovernanceConfig(configCli,
    ekitkitex.WithGovernanceTemplate("my-service.governance")) // Nacos dataId
suite := ekitkitex.NewClientSuite("client-svc", "server-svc", gov,
    ekitkitex.WithRetry(), ekitkitex.WithRPCTimeout(), ekitkitex.WithCircuitBreaker())
cli, _ := echo.NewClient("server-svc", client.WithSuite(suite), ekitkitex.WithBizErrorBridge())
```

> [!WARNING] Note
> > **Three rules**: ① governance policies are **fully synchronized** — a method removed from the
> > config falls back to Kitex defaults; ② do not mix in code-level `client.WithFailureRetry` —
> > mixing makes the container ignore all remote config; ③ `timeout_ms` must be >0 (0 takes the
> > no-timeout fast path; to clear a timeout, delete the config section).

## 4. Business error passthrough

```text
// WithBizErrorBridge: peer BizStatusError auto-converts to a local BizError and is raised; handler-layer mw.Fail handles it transparently
// timeout→50400/504 · no-instance→50300/503 · ACL→40301/403 · Thrift 8 categories→50000/500
```

## 5. Metadata passthrough (trace_id + business kv)

```go
// client middleware: ekit trace_id + user_id/space_code etc. propagated end-to-end (via TTHeader)
cli, _ := echo.NewClient("server-svc",
    kitexmeta.PropagateClientOption(extractors...),
    client.WithSuite(suite))
```

> Two contracts for custom extractors since kitex v0.11.2: **keys are case-sensitive end to end**
> (the metainfo persistent bucket distinguishes case byte by byte — the reading side's key name must match
> the writing side exactly); when an extractor returns an **empty key or value** (e.g. the user is not
> logged in), injection is a no-op and each extractor logs a **one-time** Warn (no per-request spam).

## 6. Cross-protocol middleware: chainmw.ToKitex

middleware's `chainmw` (Recovery/AccessLog/MetadataPropagate, a transport-agnostic core) runs one
implementation on both ends: on the kitex side it bridges via `kitex/chainmw.ToKitex(mw chain.Middleware)`,
sharing the same implementation with Hertz services (`chainmw.Recovery`'s monitoring report hook is
panic-isolated; a third-party SDK panic does not affect business panic semantics; since middleware v0.30.0
the reporting hook runs under a **time budget** — default 1s, adjustable via `WithRecoveryReporterBudget`;
a slow reporter that exceeds the budget is abandoned with a log line instead of stalling the request path):

```go
import (
    "github.com/oekit/kitex/chainmw"
    mwchainmw "github.com/oekit/middleware/chainmw"
)

svr := echo.NewServer(handler,
    server.WithMiddleware(chainmw.ToKitex(mwchainmw.Recovery(
        mwchainmw.WithRecoveryReporter(reportPanic), // panics inside the hook are isolated and logged
    ))))
```

## 7. Outbound HTTP: nns-endpoint circuit breaking + retry on another instance

RPC services often also call HTTP dependencies. nns-endpoint provides endpoint-level circuit
breaking (per-service, 4xx does not count as failure) and retry-on-another-instance on failure:

```go
import endpoint "github.com/oekit/nns-endpoint"

factory := endpoint.NewHTTPEndpointFactory(nnsc.ServiceClient())
ep, err := factory.MakeEndpoint("payment-svc")
// behind ep: service discovery + per-service circuit breaking + retry on another instance for 5xx/network errors + resilience metrics
```

> Two upper bounds since nns-endpoint v0.5.7: the HTTP retry-on-another-instance count is clamped to
> **10** (aligned with `WithRetryConfig`'s maxRetryAttempts=10; values beyond it log a Warn); the
> `Retry-After` suggested backoff is clamped to **30s** (an hour-long Retry-After from a misbehaving
> server no longer stretches a single retry wait to hours; clamping logs a Warn). The gRPC pool's LRU
> eviction carries a **1s minimum-age protection window** (v0.5.7) — connections just checked out via
> `Get` and still in flight are no longer evicted by a full pool.

## 8. Governance config template

```json
{
  "retry":         { "max_attempts": 3, "backoff_ms": 50, "max_backoff_ms": 1000, "jitter_ms": 20 },
  "timeout_ms":    { "*": 500, "echo-service/Echo": 200 },
  "circuit_breaker": { "error_rate_threshold": 30, "min_requests": 100, "open_ms": 10000 },
  "limiter":       { "rate": 1000, "burst": 2000 }
}
```

Key matching: exact → prefix → global `""`. Illegal values fail closed; kitex-side keys are
translated automatically (`svc:Method`/`svc`/`""` → bare method name/wildcard). For dynamic rate
limiting/timeouts on the hertz side, see the governance directory in
[oekit/middleware](https://github.com/oekit/middleware).

## 9. More resilience primitives (adopt as needed)

- **Distributed rate limiting**: the `ratelimit` subpackage of `github.com/oekit/redisx` — Redis Lua fixed-window/token bucket (three-state return), automatic degradation to a local token bucket on failure with probe-based fallback
- **Distributed locks & semaphores**: `redisx/distlock` — beyond `Locker` there is `Renew` manual renewal / `WithAutoRenew` covering TryLock auto-renewal (v0.8.0), plus `Semaphore` ZSET-slot semaphore (idempotent Acquire refresh + atomic expired-slot cleanup for crash self-healing; quota semantics do not degrade without Redis — fail fast)
- **Brute-force lockout**: `Lockout` in `concurrency/ratelimit` (v0.11.0, fail2ban-style keyed lockout / reset on success)
- **Adaptive circuit breaking / CPU-adaptive load shedding / sliding window**: the `breaker` / `shedding` / `window` subpackages of `github.com/oekit/concurrency` (canonical sentinel `ErrCircuitOpen`)
- HTTP server overload protection: `SheddingMiddleware` in `oekit/middleware` (opt-in)

### breaker three-state state machine usage rules (v0.9.0+, behavior converged in v0.13.0)

Since v0.9.0, `concurrency/breaker` is an explicit closed/open/half-open state machine. Rules:

- **Trigger**: rate-based (SRE formula: error rate over threshold = budget exhausted; **since
  v0.13.0 the formula is retired to a closed→open trigger** and no longer participates in
  admission during the open period) and count-based `WithConsecutiveFailures(n)` (trip on
  consecutive failures, aligned with Envoy consecutive_5xx, covering the low-QPS "consecutive
  failures" signal) run in parallel; either one trips into open
- **Traffic during the open period (v0.13.0 behavior change)**: the open state **admits no
  traffic** — only two admission channels: forcePass forced probe (default 1s) + half-open probe
  after the cooldown expires; everything else is rejected and recorded as dropped samples.
  Probabilistic formula admission and "formula-heal auto-recovery" have been removed — after
  `WithConsecutiveFailures(3)` trips, traffic truly stops (the old formula short-circuit made
  count-based trips toothless)
- **Cooldown & probe**: after the cooldown period (`WithCooldown`, default falls back to
  `WithProbeTimeout` default 1m) expires, the first admitted request is the half-open probe; a
  successful probe closes the breaker and clears the window (stale failure samples must not
  trigger an immediate re-open); a failure re-opens and resets the timer; no report within
  `WithProbeTimeout` is treated as lost contact and auto-reclaimed, or explicitly abandoned via
  `AbandonGen`
- **Generation binding** (`GenBreaker` extension interface, `Breaker` unchanged): the generation
  increments only on probe admission; a stale generation (gen < current) report is discarded
  wholesale — one call's result is never charged to another call's account; **ordinary failures
  during open only record to the window and do not push back the cooldown timer**, so recovery
  time is predictable
- **Compatibility surface**: caller signatures for `Allow`/`Do`/`DoWithAcceptable`/`NewBreaker` are
  unchanged (v0.13.0 only adds the `State()`/`State` enum observable exit — **external
  implementers of the `Breaker` interface must add the method**; users constructing via the library
  are unaffected); for long-tail call scenarios like LLM, configure `WithCooldown` (business
  cooldown) and `WithProbeTimeout` (in-flight upper bound) separately (e.g. 5m/60s)

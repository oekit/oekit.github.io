---
title: Selection Quick Reference (Scenario → Package)
---

A "I want to do X → which package" quick reference for refactoring/implementing features with
oekit. **Rendered from the same source** as the AI entry skill (matrix-tools `skills/oekit`)
(`scripts/gen_skill.py`) — manual edits are overwritten by the inspection job; module facts are
sourced from [matrix.py](https://github.com/oekit/matrix-tools/blob/main/matrix.py).

## Workflow

1. Locate the module/subpackage in the scenario table below; for basic utilities see the [pkg subpackage quick reference](#pkg-subpackage-quick-reference-39-in-1-zero-third-party-deps)
2. `go doc github.com/oekit/<pkg>` or read the package `doc.go` for exact signatures
3. Check against the [hard rules](#hard-rules-at-a-glance-applies-to-the-whole-matrix)
4. Go deeper: that repo's AGENTS.md / the relevant guide ([Logging](/en/guide/logging.html) · [Errors](/en/guide/errors.html) ·
   [Caching](/en/guide/caching.html) · [HTTP](/en/guide/http-service.html) · [RPC](/en/guide/rpc-service.html) ·
   [Observability](/en/guide/observability.html))

## Scenario selection table

### Service construction

| What I want to do | What to use | Tips | Red lines |
|---|---|---|---|
| Start an HTTP service (full production stack) | `bootstrap` + `hertz` + `middleware` (add `nns` for service registry & discovery) | Trigger `app.Ready()` inside `hertz.RunServer`'s `WithOnReady` (readiness gate — only then does NNS register); standard stack `mw.DefaultMiddleware` | userFn returning ends the service: long-running services must block on `<-app.Context().Done()`; without Recovery a panic kills the connection outright |
| Start an RPC service (Kitex) | `kitex` + `bootstrap` (+`nns`) | `RunServer(WithOnReady/WithReadyAddr)`; `SetDefaultPanicHandler` as catch-all; hot-reloaded governance via `NewGovernanceConfig` | Readiness gate not triggered ⇒ the service never enters the registry; governance config is fully synchronized — do not mix in code-level retry |
| Handler error exit | `pkg/errors` + `middleware` | BizError named factories (NewNotFoundError etc.); unified exit via `mw.Fail(ctx, c, err)` (NotFound→404, fallback 500) | The BizError carrier must be unique — mixing two errors packages breaks 404 into 500; never ignore errors with `_` |
| Services that own their response bodies | `middleware` | `StackConfig{DisableResponseWrap: true}` for one-shot (TraceID→Recovery→AccessLog) or hand-roll with `MinimalMiddleware` | Recovery is still mandatory (Hertz has no default PanicHandler) |
| Health checks / K8s readiness | `bootstrap/healthz` + `hertz` | liveness/readiness with concurrent checks, panic isolation; call `app.Ready()` only after the business health gate passes | TCP probing only proves the port accepts connections, not business health |
| K8s client / Lease leader election | `k8s` (+`k8s/leaderelection`) | kubeconfig→KUBECONFIG→in-cluster fallback chain; active/passive single-leader OnStarted/StoppedLeading callbacks | When leadership loss and ctx cancel coincide, leadership loss wins and raises ErrLostLeadership |
| Composable workflow orchestration | `workflow` | serial/parallel/async/conditional branching + Hook AOP | — |
| Real-time messaging channels (WebSocket room broadcast / NATS) | `network/wsutil` (broadcast primitives) + `network/nats` (JetStream); lightweight connection & MQ abstractions `network/conn` `network/mq` | wsutil room broadcast is backpressure-safe (slow connections are skipped on timeout, never stalling the loop) + per-connection bounded `Outbox` (single writer; a slow consumer never blocks the sender); the NATS client is friendly to embedded tests | For lightweight messaging use network — don't pull in httpx's discovery/circuit-breaker heavy semantics; when `Outbox` is full it **only reports, never acts** — backpressure policy is the caller's call |

### Outbound calls & resilience

| What I want to do | What to use | Tips | Red lines |
|---|---|---|---|
| Internal service HTTP calls (discovery + circuit breaking + retry + LB) | `httpx` (+`nns`) | Plug governance into existing net/http in one line with `NewRoundTripper`/`StdClient`; LB via loadbalance Selector (p2c / consistent hashing) | Retry is off by default, enable explicitly; only non-2xx non-errors count as failures |
| Outbound SSRF protection | `pkg/urlguard` + `httpx` | One-line combination `httpx.WithSafeDial`; exemptions only via constructor-time `WithAllow*` | Dial-layer pre-resolution + RemoteAddr verification closes the TOCTOU — don't write your own resolution in the caller |
| HTTP endpoints for RPC dependencies (circuit breaking + retry on another instance) | `nns-endpoint` | `NewHTTPEndpointFactory(nnsc.ServiceClient()).MakeEndpoint("dep-svc")` | 4xx does not count as a circuit-breaker failure |
| Retry (with return value / backoff & jitter) | `concurrency/retry` | `DoValue[T]` (`Do` already delegates to it — only one backoff implementation); server Retry-After takes precedence (DelayHint) | Don't hand-roll backoff — cap/jitter/retryability decisions all live in retry |
| One middleware implementation on both ends | `core/chain` + `core/transport` → `middleware/chainmw` | kitex reuses the same implementation via `kitex/chainmw.ToKitex` (Recovery/AccessLog/MetadataPropagate) | Panics inside the monitoring report hook are already isolated — don't recover in the hook and swallow semantics |
| RPC business error passthrough | `kitex` `WithBizErrorBridge` | Peer BizStatusError → local BizError, handled transparently by handler `mw.Fail` | timeout→50400/504, no-instance→50300/503 — the mapping is a framework contract; don't guess it yourself |

### Data access

| What I want to do | What to use | Tips | Red lines |
|---|---|---|---|
| CRUD cache orchestration | `data/cached` (add `data/twolevel` for multi-instance) | Three lines to plug in `cached.NewRepository`: invalidate-after-write / invalidate-after-commit / query-cache version invalidation / batched GetByIDs; the repository must implement `gormx/crud.Repository[T, ID]` (gormrepo already does) | The pattern is Cache-Aside, not dual-write; TTL must be finite (the only safety net when invalidation fails); returned values are read-only (enable CloneOnRead before mutating) |
| Local caching | `pkg/cache` | `LocalCache` + `SingleFlightCache` against cache stampede; deterministic TTL tests via `cachetest.RunWithClock` (the Comparable contract covers only int/uint/string; structs need a custom Contract) | Hits return zero-copy references (enable CloneOnRead before mutating); `GetEx` on LocalCache distinguishes miss from explicit nil (decorators go through Peek) |
| Distributed caching | `data/rediscache` / `redisx` | Redis implementation of CacheAside, pipelined MGet | `redis.Nil` is a miss, not an error |
| Distributed locks / semaphores | `redisx/distlock` or `etcdx/distlock` (interface contract single-sourced in `pkg/distlock`) | Locker/sentinel set/WithLock defined once in `pkg/distlock` (backend-neutral; errors.Is classifies correctly across packages); auto-renewal via `WithAutoRenew`; Semaphore uses ZSET slots | `Renew` returning false = lock lost; Semaphore fails fast without Redis — no degradation |
| Generic CRUD / lost-update prevention | `gormx/crud` (HTTP layer `hertz/crudh`) | `NewBaseService[T, ID, Req]`; when the repo implements `TxRepository`, Update automatically uses transactions + FOR UPDATE row-lock reads | A failing afterUpdate hook rolls back the whole operation |
| Sharded scheduled tasks | `timertask` (add nested `timertask/redis` for distributed) | Single-node `Scheduler` (cron expressions reuse pkg/timex/cron; FakeClock for deterministic assertions); distributed RedisBackend + reliable delivery | Reliable delivery only takes effect once wired into the lifecycle |

### Flow control & protection

| What I want to do | What to use | Tips | Red lines |
|---|---|---|---|
| In-process rate limiting / circuit breaking / load shedding | `concurrency` (ratelimit / breaker / shedding / window / batch) | breaker three states: open admits no traffic (only forcePass + half-open probe after cooldown); consecutive failures via `WithConsecutiveFailures`; for long-tail calls like LLM, configure `WithCooldown` and `WithProbeTimeout` separately | Canonical sentinel `ErrCircuitOpen`; custom Breaker implementations must add `State()` |
| Distributed rate limiting | `redisx/ratelimit` | Lua three-state return; automatic degradation to a local token bucket on failure with probe-based fallback | — |
| HTTP server overload protection | `middleware` SheddingMiddleware | CPU-adaptive load shedding, opt-in explicit mounting | — |
| Brute-force lockout | `concurrency/ratelimit` Lockout (cross-instance: `redisx/distlock` Lockout) | fail2ban style: sliding-window failure count → lockout at threshold → reset on success / auto-expiry | Use the Redis version only when multiple instances must share the counter |
| Anti-stampede / anti-penetration | `pkg/cache` SingleFlightCache / null marker / `data` bloom | SingleFlight wraps LocalCache; bloom via `cached.WithBloomFilter` (optional add-on) | Use bloom with care: all writes must go through the decorator + backfill existing data + monotonic IDs — violating this opens a "data vanishes" window |

### Observability

| What I want to do | What to use | Tips | Red lines |
|---|---|---|---|
| Logging | `logx` | Business code uses `WithService`; kv style by default; `Ctx*` automatically carries trace_id; backend swapped wholesale via `SetDefault`; LOG_LEVEL applies uniformly | Package-level loggers in SDK/base packages must use `Delegating`; use the `logx.ErrKey` constant for the error field |
| Redaction / audit logging | `logx` WithFilter / NewAuditLogger | `FilterKey` masks credentials with ***; the audit level is locked to Info, not demoted by LOG_LEVEL; bidirectional slog bridge + TraceHandler | — |
| Metrics | `metrics` (mount `hertz/metrics`) | Prometheus Registry + `/metrics` handler; the Prometheus middleware is split out of the default stack (since v0.2.0) — mount it explicitly if you need it | — |
| Tracing / trace_id correlation | `tracing` (+`logx` TraceHandler) | After `traceid.Middleware` injects into ctx, `Ctx*` extracts automatically; OTLP gRPC/HTTP dual protocol (since v0.3.0) | Pick one framework integration — don't stack both |

### Configuration · Lifecycle · Infrastructure

| What I want to do | What to use | Tips | Red lines |
|---|---|---|---|
| Application configuration | `core/config` | `LoadBootstrap` (etc/ convention) / `LoadFile` (arbitrary path) / `Unmarshal` (byte source) share the same decoding pipeline; strict mode `WithStrict()` rejects unknown keys | `Unmarshal` is yaml-wins-over-env — call `ApplyEnvOverlay` for 12-factor semantics |
| Zero-dependency embedded configuration | `pkg/config` | yaml subset parser + env override + required-field aggregate validation + sensitive-field Redact on dump | For full yaml/third-party capabilities choose core/config (pkg is the zero-dependency repo) |
| Graceful shutdown | `core/lifecycle` (`bootstrap` composition root) | Manager: closer registration / Drain reference counting / per-job timeouts / panic isolation; shutdown order nns deregistration → server.Shutdown | Component Close uniformly `Close(ctx) error` + sync.Once idempotent |
| ID generation / validation / hashing | `authx` (formerly kitx) | uidgen (Snowflake singleton + Extract metadata / RFC4122 v4); validator: failed validation Unwraps to BizError 400; hash is non-cryptographic, for cache keys | — |
| Log backend bridging / file rotation | `logx/sink` · `logx/hlog` · `logx/hertzlog` · `logx/kitexlog` (nested modules, pull in as needed) | file/rotation/multi-target Sink; hlog bridges four backends logrus/zap/zerolog/slog; Kitex klog bridging | Guard against recursion: don't feed the hlog backend back into the framework bridge (kitexlog panic defense) |
| Service registry & discovery / Nacos config | `registry` (+ nested `registry/nacos`·`registry/nacosimpl`), client facade `nns` | SPI-agnostic: Registrar/Discoverer/ConfigStore + registrymocks test doubles; heavy Nacos deps live in the nested modules | — |

### Scenario install lines (copy & paste)

- Start an HTTP service (full production stack): `go get github.com/oekit/bootstrap github.com/oekit/hertz github.com/oekit/middleware`
- Start an RPC service (Kitex): `go get github.com/oekit/kitex github.com/oekit/bootstrap github.com/oekit/nns`
- Handler error exit: `go get github.com/oekit/pkg github.com/oekit/middleware`
- Services that own their response bodies: `go get github.com/oekit/middleware`
- Health checks / K8s readiness: `go get github.com/oekit/bootstrap github.com/oekit/hertz`
- K8s client / Lease leader election: `go get github.com/oekit/k8s`
- Composable workflow orchestration: `go get github.com/oekit/workflow`
- Real-time messaging channels (WebSocket room broadcast / NATS): `go get github.com/oekit/network`
- Internal service HTTP calls (discovery + circuit breaking + retry + LB): `go get github.com/oekit/httpx github.com/oekit/nns`
- Outbound SSRF protection: `go get github.com/oekit/pkg github.com/oekit/httpx`
- HTTP endpoints for RPC dependencies (circuit breaking + retry on another instance): `go get github.com/oekit/nns-endpoint github.com/oekit/nns`
- Retry (with return value / backoff & jitter): `go get github.com/oekit/concurrency`
- One middleware implementation on both ends: `go get github.com/oekit/core github.com/oekit/middleware github.com/oekit/kitex`
- RPC business error passthrough: `go get github.com/oekit/kitex github.com/oekit/pkg`
- CRUD cache orchestration: `go get github.com/oekit/data github.com/oekit/gormx`
- Local caching: `go get github.com/oekit/pkg`
- Distributed caching: `go get github.com/oekit/data github.com/oekit/redisx`
- Distributed locks / semaphores: `go get github.com/oekit/redisx github.com/oekit/etcdx github.com/oekit/pkg`
- Generic CRUD / lost-update prevention: `go get github.com/oekit/gormx github.com/oekit/hertz`
- Sharded scheduled tasks: `go get github.com/oekit/timertask`
- In-process rate limiting / circuit breaking / load shedding: `go get github.com/oekit/concurrency`
- Distributed rate limiting: `go get github.com/oekit/redisx`
- HTTP server overload protection: `go get github.com/oekit/middleware`
- Brute-force lockout: `go get github.com/oekit/concurrency github.com/oekit/redisx`
- Anti-stampede / anti-penetration: `go get github.com/oekit/pkg github.com/oekit/data`
- Logging: `go get github.com/oekit/logx`
- Redaction / audit logging: `go get github.com/oekit/logx`
- Metrics: `go get github.com/oekit/metrics github.com/oekit/hertz`
- Tracing / trace_id correlation: `go get github.com/oekit/tracing github.com/oekit/logx`
- Application configuration: `go get github.com/oekit/core`
- Zero-dependency embedded configuration: `go get github.com/oekit/pkg github.com/oekit/core`
- Graceful shutdown: `go get github.com/oekit/core github.com/oekit/bootstrap`
- ID generation / validation / hashing: `go get github.com/oekit/authx`
- Log backend bridging / file rotation: `go get github.com/oekit/logx`
- Service registry & discovery / Nacos config: `go get github.com/oekit/registry github.com/oekit/nns`

## pkg subpackage quick reference (39-in-1, zero third-party deps)

| What you want to do | Subpackage | Notes |
|---|---|---|
| Error wrapping / business errors | `errors` | nil-safe Wrap/Cause + BizError dual codes (the sole carrier in service form) |
| Strings / redaction / sensitive words | `stringx` | Utility set + Replacer longest-match replacement + Masker regex redaction |
| Slices / enums / type conversion | `slicex` / `enumx` / `convert` | — |
| Time boundaries / cron | `timex` / `timex/cron` | BeginningOf/EndOf seven pairs + cron expressions |
| Math / paths / pagination / pointers | `mathx` / `pathx` / `pagination` / `ptrx` | — |
| JSON repair / lenient parsing | `jsonrepair` | UnmarshalLenient + ExtractObject/ExtractArray |
| HTTP + JSON (zero deps) | `httpjson` | Lightweight requests with parsing |
| Encoding | `encoding` | — |
| Local caching | `cache` / `cache/cachetest` | CacheAside/LocalCache/SingleFlightCache + contract suite (RunWithClock fake clock; Comparable covers only int/uint/string) |
| Generic containers | `container` | Set/Ring/Queue/SafeMap/Slice (concurrency-safe) |
| Bloom filter | `bloomx` | — |
| ctx values / scoping | `contextx` / `ctxscope` | — |
| Buffered IO | `bufiox` | — |
| Concurrency-safe map | `strmap` | — |
| Secrets / credentials | `secretx` | — |
| Shell lexical analysis | `shellx` | Analyze covers the factual surface (redirection/dynamic words); reports an error when it cannot decide |
| Outbound SSRF validation | `urlguard` | CheckURL + DialFunc pre-resolution (pairs with httpx.WithSafeDial) |
| Webhook callbacks | `webhook` | — |
| CLI subcommands | `cli` | Exit codes 0/1/2 hardcoded; does not read os.Args or call os.Exit |
| Migration package container | `pack` | zip + manifest + JSONL streaming + Inspect health check |
| Directory tar transfer | `tarx` | Scan/Write/Extract trio; rejects Zip Slip |
| Resumable / chunked upload | `resumable` | Session state machine + ChunkStore interface |
| Subprocess management | `procx` | Memory cap via cgroup v2; pairs with shellx |
| Zero-dependency static config | `config` | yaml subset + env override + Redact |
| Distributed lock contract (backend-neutral) | `distlock` | Locker/sentinel set/WithLock single source — consumed by the redisx·etcdx backends (root fix in etcdx#123) |
| singleflight contract tests | `singleflighttest` | Shared contract suite |
| Reflection deep copy / type resolution | `reflectx` | DeepCopyValue guards against pointer cycles; config.SetFromString places strings by reflect.Kind |

## Hard rules at a glance (applies to the whole matrix)

### Layering & dependencies
- Dependencies strictly bottom-up; reverse dependencies are forbidden; this repo's intra-matrix dependencies are in the README "Matrix Overview" table
- Micro utilities live uniformly in `github.com/oekit/pkg`; before adding a basic utility to this repo, confirm pkg doesn't already have it
- `pkg` is a **zero-third-party-dependency repo** (zero requires in go.mod, stdlib only, enforced by CI) — basic utilities needing third-party capabilities go into a separate repo (precedent: authx, formerly kitx)

### Error handling
- Business errors (needing the BizCode/HTTPCode dual track, judgeable via As/Is) uniformly use
  BizError from `github.com/oekit/pkg/errors` (named factories NewNotFoundError etc.)
- Plain error wrapping may use stdlib: `fmt.Errorf("...: %w", err)` / `errors.New`
- The BizError carrier is unique per process: mixing in another BizError implementation breaks
  As/Is judgment (Not Found becomes 500)
- The handler layer uniformly exits via `mw.Fail(ctx, c, err)`; never ignore errors with `_`

### Logging
- Facade `github.com/oekit/logx`: business services use `logx.WithService("svc")`;
  **SDK/base packages must use `logx.Delegating("component name")` lazy resolution**
  (declaring package-level loggers with Default()/WithService is forbidden)
- kv structured style is the default; `Ctx*` methods automatically carry trace_id; printf-style
  `logx.Infof` as the primary means is forbidden
- The error field name uniformly uses the `logx.ErrKey` constant (value "err"); hand-written
  "err"/"error" literals are forbidden (both matrices land in the same Loki/ES)
- Backends are swapped via `logx.SetDefault`; the `LOG_LEVEL` environment variable applies uniformly

### Concurrency safety
- Bare `go func` is forbidden: use the GoSafe family from `github.com/oekit/concurrency/async`
  (panics are recovered)
- Shared state is guarded by mutex / atomic; package-level global mutable state uses `atomic.Pointer[T]`

### Lifecycle
- Component Close uniformly uses the `Close(ctx) error` signature + sync.Once idempotence
- Application skeleton uses `github.com/oekit/bootstrap/bootstrap.Run`; **userFn returning ends
  the service — long-running services must block on `<-app.Context().Done()`**

### Options & naming
- Function option pattern `XxxOption` (bare `Option` is forbidden — co-import conflicts across packages)
- Exported symbols are PascalCase + godoc comments; package docs go in doc.go
- General rules for illegal option values: ① construction-time illegal values fail fast (panic or
  return error — stay consistent within a repo); ② a nil argument = explicit fallback to the
  default, not illegal; ③ unrecoverable runtime errors are raised explicitly, never silently

### Timeout defaults
- Probes ≤10s, governance ≤60s, background tasks ≤10min; values outside these ranges must state
  the reason in the package docs

### Versions & releases
- SemVer; in the 0.x phase, minor versions may break
- **main is branch-protected; every change goes through a PR, admins included** (`enforce_admins=true`,
  direct pushes are rejected with `GH006 Changes must be made through a pull request`)
- Release flow: create branch → commit → open PR → CI (`Lint & Test / Lint` + `Lint & Test / Test`)
  green → merge into main → **only after the merge** create the annotated tag and push it to the remote
- Tags do not go through PRs (the `protect-release-tags` ruleset enforces undeletable/unmodifiable,
  not approval); a tag must land on a commit already merged into main, otherwise `go get` pulls
  code that never went through CI
- module path = `github.com/oekit/<name>`; **changing a module path must be synchronized**:
  all imports, go.mod, README install lines, logx caller heuristics (if logx is involved)

### Documentation
- This repo's README "Matrix Overview" table is script-generated; regenerate it after structural changes
- The complete historical spec lives in the ekit monolith repo (git.enjoye.top/enjoydream/ekit,
  frozen) — see its AGENTS.md and docs/

## Module index

## Application bootstrap · Framework ecosystem

| Module | One-liner | Details |
|---|---|---|
| [bootstrap](https://github.com/oekit/bootstrap) | Application lifecycle bootstrap — New(WithServiceName/WithShutdownTimeout/WithBeforeServe) + Run(fn) + healthz | `bootstrap/AGENTS.md` |
| [hertz](https://github.com/oekit/hertz) | Hertz runtime integration (module root flattened) — log bridging, lifecycle, SSE/health/metrics, adapters, OTel, crudh/validatorh (based on authx… | `hertz/AGENTS.md` |
| [kitex](https://github.com/oekit/kitex) | Kitex ecosystem — log bridging, hot-reloaded governance, lifecycle, BizError bridging, kitexotel, istio (xDS dynamic circuit breaking, formerly the istio micro-repo, now folded in) | `kitex/AGENTS.md` |
| [middleware](https://github.com/oekit/middleware) | Hertz standard middleware stack (module root mw, two-level directory flattened) + contrib bridges + hmw + SheddingMiddleware adaptive load shedding + chainmw… | `middleware/AGENTS.md` |
| [workflow](https://github.com/oekit/workflow) | Composable workflow orchestration — serial/parallel/async/conditional branching + Hook AOP | `workflow/AGENTS.md` |
| [k8s](https://github.com/oekit/k8s) | Kubernetes client wrappers — RESTConfig/Clientset/DynamicClient construction (explicit kubeconfig → KUBECONFIG explicit intent… | `k8s/AGENTS.md` |

## Data access

| Module | One-liner | Details |
|---|---|---|
| [gormx](https://github.com/oekit/gormx) | Full SQL/GORM toolkit — connection pool enhancements, framework-agnostic CRUD Service, repositories (formerly oekit/gorm, renamed in v0.3.0) | `gormx/AGENTS.md` |
| [redisx](https://github.com/oekit/redisx) | Full Redis toolkit — client wrapper (root package), distributed cache cache/, distributed lock distlock (Locker shape-compatible and interchangeable; Renew manual renewal (false = lock lost, not re… | `redisx/AGENTS.md` |
| [etcdx](https://github.com/oekit/etcdx) | Full etcd toolkit — client wrapper (root package: production defaults / Health probing / Close(ctx) idempotent), service registry & discovery implementation (SPI plugs into registry… | `etcdx/AGENTS.md` |
| [data](https://github.com/oekit/data) | Data access facade — replicates the ekit data/ capability surface: cache/rediscache/crud/distlock/gormx/redisx… | `data/AGENTS.md` |
| [timertask](https://github.com/oekit/timertask) | Sharded scheduled tasks (FNV-1a, heartbeat renewal) | `timertask/AGENTS.md` |

## Communication · Service governance

| Module | One-liner | Details |
|---|---|---|
| [httpx](https://github.com/oekit/httpx) | HTTP client + load balancing — service discovery / circuit breaking (canonical sentinel ErrCircuitOpen) / retry / metrics / OTel passthrough | `httpx/AGENTS.md` |
| [nns-endpoint](https://github.com/oekit/nns-endpoint) | NNS endpoint factory — per-service circuit breaking, retry on another instance, gRPC pool | `nns-endpoint/AGENTS.md` |
| [network](https://github.com/oekit/network) | Lightweight network clients — WebSocket/NATS/MQ abstractions, connection & stream utilities | `network/AGENTS.md` |
| [nns](https://github.com/oekit/nns) | NNS service governance client — provider-agnostic discovery / config / instance cache | `nns/AGENTS.md` |
| [registry](https://github.com/oekit/registry) | Service registry & discovery core (provider-agnostic SPI: Registrar/Discoverer/Subscriber… | `registry/AGENTS.md` |

## Observability

| Module | One-liner | Details |
|---|---|---|
| [tracing](https://github.com/oekit/tracing) | OpenTelemetry tracing + trace_id source of truth (since v0.3.0 OTLP dual-protocol export: gRPC default… | `tracing/AGENTS.md` |
| [metrics](https://github.com/oekit/metrics) | Prometheus facade + resilience metrics family | `metrics/AGENTS.md` |

## Foundation libraries

| Module | One-liner | Details |
|---|---|---|
| [pkg](https://github.com/oekit/pkg) | Micro utility set, 39-in-1 (errors/bloomx/contextx/ctxscope/container/distlock/stringx/slicex/enumx… | `pkg/AGENTS.md` |
| [concurrency](https://github.com/oekit/concurrency) | Concurrency & flow-control primitives (async/gopool/group/singleflight/progress/syncx/ratelimit/retry) + window sliding window… | `concurrency/AGENTS.md` |
| [logx](https://github.com/oekit/logx) | Unified logging facade (swappable multi-backend + caller attribution; Sink moved to the nested module logx/sink, root package is pure stdlib) | `logx/AGENTS.md` |
| [core](https://github.com/oekit/core) | Application infrastructure — governance schema, config loading (LoadBootstrap/LoadDotEnv/Get* family, default/env… | `core/AGENTS.md` |
| [authx](https://github.com/oekit/authx) | Identity & validation (renamed from kitx on 2026-11-23 to eliminate the one-character-difference lookup confusion with the RPC framework repo kitex) — uidgen (Snowflake global singleton + Extract… | `authx/AGENTS.md` |

### Nested modules (heavy-dependency isolation vehicles)

| Parent repo | Module | One-liner | Install |
|---|---|---|---|
| bootstrap | `nacos` | bootstrap's Nacos/NNS service governance integration — injected via BootstrapperOption; the parent repo keeps zero Nacos dependencies (since v0.3.0 registration is deferred until after App.Ready) | `go get github.com/oekit/bootstrap/nacos@latest` |
| bootstrap | `obs` | bootstrap's observability integration — injects Prometheus metrics (oekit/metrics) and OpenTelemetry tracing (oekit… via BootstrapperOption | `go get github.com/oekit/bootstrap/obs@latest` |
| logx | `sink` | logx output destination implementations — Sink abstraction + three built-in implementations MultiSink/FileSink/RotatingSink; heavy dependencies isolated here, root package pure stdlib | `go get github.com/oekit/logx/sink@latest` |
| logx | `hlog` | logx.Logger implementation on Hertz hlog (structured kv degrades to string concatenation; output format aligned with Hertz hlog) | `go get github.com/oekit/logx/hlog@latest` |
| logx | `hertzlog` | Hertz log backend bridging — each of the four backends logrus/zap/zerolog/slog implements hlog.FullLogger (dependency isolation; the logx root package pulls in no third-party logging libs) | `go get github.com/oekit/logx/hertzlog@latest` |
| logx | `kitexlog` | Kitex log backend bridging — adapts logx.Logger to Kitex klog.FullLogger (dependency isolation; the logx root package does not pull in kitex) | `go get github.com/oekit/logx/kitexlog@latest` |
| timertask | `redis` | timertask's Redis backend — RedisBackend/ShardManager and reliable delivery; go-redis isolated here, root package has zero redis dependencies (since v0.2.0) | `go get github.com/oekit/timertask/redis@latest` |
| registry | `nacosimpl` | Nacos SPI implementation — Discoverer/ConfigStore/Registrar based on nacos-sdk-go v2 (the heavy nacos-sdk dependency is isolated here; the registry root repo has zero nacos-sdk) | `go get github.com/oekit/registry/nacosimpl@latest` |
| registry | `nacos` | Nacos client facade — Bootstrap config, client factory and config loading (implements core/config.ConfigSource; pairs with ConfigWatcher for hot reload) | `go get github.com/oekit/registry/nacos@latest` |
| kitex | `observability/tracing/instrumentation/kitexotel` | Kitex OpenTelemetry tracing integration — client/server suite + metainfo passthrough (the heavy obs-opentelemetry dependency is isolated here; the kitex root repo returns to zero… | `go get github.com/oekit/kitex/observability/tracing/instrumentation/kitexotel@latest` |
| kitex | `istio` | Kitex xDS / Proxyless / Istio integration bridge — xDS resource manager + dynamic circuit breaking (the heavy kitex-contrib/xds dependency is isolated here; the kitex root repo returns to zero apache/thrift) | `go get github.com/oekit/kitex/istio@latest` |
| kitex | `cmd/thrift2openapi` | thrift IDL (api.* annotation system) → OpenAPI 3.0 document generator (real thriftgo parser, ready to use after go install) — replaces hand-rolled regex per service… | `go get github.com/oekit/kitex/cmd/thrift2openapi@latest` |

> Module source of truth: [matrix.py](https://github.com/oekit/matrix-tools/blob/main/matrix.py);
> machine-readable index: [llms.txt](/llms.txt) · version matrix: [versions.json](/versions.json)

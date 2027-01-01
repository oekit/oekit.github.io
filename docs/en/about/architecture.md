---
title: Architecture Overview
---

# Architecture Overview

oekit consists of 23 independently released root modules + 21 nested modules + 1 BOM umbrella repo = 45 release units (independent SemVer + independent CI per repo). Dependencies run **strictly bottom-up**: upper layers combine freely, lower layers never depend upward, and the full matrix is acyclic.

![oekit module matrix · architecture overview](/architecture.svg)

## Five capability layers

| Capability layer | Modules | Responsibilities |
|---|---|---|
| Application bootstrap · Framework ecosystem | [bootstrap](https://github.com/oekit/bootstrap) · [hertz](https://github.com/oekit/hertz) · [kitex](https://github.com/oekit/kitex) · [middleware](https://github.com/oekit/middleware) · [workflow](https://github.com/oekit/workflow) · [k8s](https://github.com/oekit/k8s) | Composition root and **readiness gate** (`App.Ready` + NNS deferred registration), Hertz/Kitex runtime (`RunServer` variadic `WithOnReady` TCP-probe readiness gate, transportx/chainmw bridging; hertz includes CRUD handler and related subpackages, kitex includes the xDS circuit breaker subpackage), standard middleware stack + chainmw framework-agnostic kernel (one piece of logic, both runtimes), workflow orchestration, K8s client construction and Lease leader election |
| Data access | [gormx](https://github.com/oekit/gormx) · [redisx](https://github.com/oekit/redisx) · [etcdx](https://github.com/oekit/etcdx) · [data](https://github.com/oekit/data) · [timertask](https://github.com/oekit/timertask) | Data access facade data (nine subpackages re-exporting the ekit data/ capability surface + cached write-through invalidation orchestration + twolevel two-level cache/invalidation broadcast): GORM enhancements + framework-agnostic CRUD, Redis client/cache/distributed lock (with renewal)/semaphore/distributed rate limiting, etcd client/service registry & discovery implementation/distributed lock, cache interface + LocalCache/SingleFlightCache (implementations in pkg/cache), sharded scheduled tasks (optional reliable delivery; from v0.2.0 the Redis backend lives in the nested module timertask/redis, the root module has zero redis dependencies + a local subpackage cron scheduler) |
| Communication · Service governance | [httpx](https://github.com/oekit/httpx) · [nns-endpoint](https://github.com/oekit/nns-endpoint) · [network](https://github.com/oekit/network) · [nns](https://github.com/oekit/nns) · [registry](https://github.com/oekit/registry) | HTTP client (LB Selector: RoundRobin/Weighted/consistent hashing/p2c adaptive + registry-based codec json/form + circuit breaker/retry + net/http bridging NewRoundTripper/StdClient), endpoint factory (per-service circuit breaker + retry on instance switch), WS/NATS/MQ, service governance facade, service registry & discovery core + Nacos |
| Observability | [tracing](https://github.com/oekit/tracing) · [metrics](https://github.com/oekit/metrics) | OpenTelemetry + trace_id source of truth, Prometheus elastic metric family |
| Foundation libraries | [pkg](https://github.com/oekit/pkg) (micro utilities) · [concurrency](https://github.com/oekit/concurrency) · [logx](https://github.com/oekit/logx) · [core](https://github.com/oekit/core) · [kitx](https://github.com/oekit/kitx) (reverted from authx on 2027-01-01) | Micro utilities (errors/stringx/cache/container/cli subcommand dispatch/pack migration-tolerant container/…), concurrency primitives + **three-state circuit breaker state machine** (closed/open/half-open + generation binding, probe rate converges while open), unified logging facade (multi-backend/`WithFilter` redaction/Slogger·TraceHandler slog bridge/caller attribution), application building blocks (config multi-source overlay/protocol-agnostic transport context/chain middleware chain/lifecycle), identity & validation + non-cryptographic hashing (uidgen/validator/hash)|

## Key dependency chains

- **Service discovery**: `hertz` / `kitex` → `nns` → `registry` (Nacos implementation + multi-level fallback chain)
- **Readiness gate and deferred registration**: `hertz.RunServer` / `kitex.RunServer` (`WithOnReady`; the callback fires only after TCP probes can connect to every HostPort) → `bootstrap.App.Ready()` → only at this point does `bootstrap/nacos` perform NNS registration; shutdown order nns deregistration → `server.Shutdown` (aligned with kratos Stop)
- **Endpoint resilience**: `nns-endpoint` → `httpx` (per-service circuit breaker + retry on instance switch, consistent with httpx's breaker-outside-retry layering); the httpx / nns-endpoint circuit breaker implementations are based on gobreaker; `concurrency/breaker` provides an independent adaptive circuit breaker state machine and the canonical sentinel `ErrCircuitOpen` (httpx only aliases the sentinel, it does not reuse the state machine). **The two state machines use different numeric orderings (gobreaker: Closed=0/HalfOpen=1/Open=2; concurrency/breaker: Closed=0/Open=1/HalfOpen=2); metric labels are unified through explicit mapping in metrics/resilience — never pass bare ints across modules.**
- **One piece of middleware logic, both runtimes**: `core/chain` (stdlib middleware chain) + `core/transport` (protocol-agnostic transport context) → `middleware/chainmw` (Recovery with panic isolation and reporting / AccessLog skip+redact / MetadataPropagate) → used directly by hertz, bridged for kitex via `kitex/chainmw.ToKitex`
- **Data access**: `hertz/crudh` → `gormx` (generic CRUD handler / transactional lost-update protection); `redisx` → `data` (CacheAside interface and contract suite); `data` is the facade (nine subpackages re-exporting pkg and the sub-repos; cached/twolevel are native subpackages: write-through invalidation cache orchestration + two-level cache with invalidation broadcast)
- **Graceful shutdown**: `hertz.RunServer` / `kitex.RunServer` → `bootstrap` composition root (readiness gate → drain connections → release resources; the Manager proper is `core/lifecycle`, `logx/shutdown` is only a Deprecated alias)
- **Observability end to end**: the whole matrix goes through the `logx` / `tracing` / `metrics` facades; underlying implementations are replaceable

## Design principles

1. **Dependencies run bottom-up** — a module may only depend on lower capability layers; same-layer dependencies are limited to same-swimlane composition (e.g. `nns-endpoint` → `httpx`).
2. **Common abstractions sink into core** — lifecycle, chain, transport sink into core in turn (stdlib only), so downstream is not forced to drag framework dependencies in for generic abstractions (precedent: chain was sunk to prevent hertz pollution).
3. **Independent release per repo** — SemVer is never coupled; `matrix-tools` audits drift weekly (README matrix table / AGENTS.md / version pins).
4. **Layered interfaces, replaceable implementations** — logx, registry, cache, httpx codec and Selector all program against interfaces/registries; business code can inject custom implementations.
5. **AI Agent friendly** — `AGENTS.md` per repo + site-wide [llms.txt](/llms.txt), see the [AI Agent Guide](/en/guide/ai-agent.html).

The complete "module × content × in-matrix dependency" tables are in each repo's README under "Matrix Overview" (auto-generated); the path mapping for migrating from the ekit monolith is in the [Migration Guide](/en/guide/migration.html).

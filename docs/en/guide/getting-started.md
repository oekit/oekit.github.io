---
title: Getting Started
---

Three ways to get started: a single micro library, an observability facade combo, or an HTTP/RPC full-stack skeleton.

> [!IMPORTANT] Go version prerequisite
> Each module's minimum Go version is determined by **its own `go.mod`** (the single source of truth):
> lightweight modules (pkg / logx / core / concurrency / registry / timertask / workflow etc.) require **Go ≥ 1.24**;
> the framework-ecosystem ones (hertz / kitex / httpx / middleware / tracing / k8s / etcdx / network / nns-endpoint)
> require **Go ≥ 1.26**.
> The "align everything at once" umbrella repo snapshot (`go get github.com/oekit/oekit@latest`) uniformly requires **Go ≥ 1.26.0**,
> and bumps the downstream go.mod `go` directive to 1.26.0 (observed as `go: upgraded go 1.24 => 1.26.0`) —
> taking only individual modules on demand is unaffected.

## Three ways to get started

### Option 1: just one micro library

oekit's 38 basic utility packages live in the single module [oekit/pkg](https://github.com/oekit/pkg) (zero third-party dependencies, stdlib only). Go compiles per package — import what you use:

```bash
go get github.com/oekit/pkg@latest
```

```go
package main

import (
    "fmt"

    "github.com/oekit/pkg/errors"
    "github.com/oekit/pkg/stringx"
)

func main() {
    if err := doSomething(); err != nil {
        // nil-safe wrapping + kv correlation fields
        err = errors.Wrap(err, "do something failed", "user_id", 42)
        fmt.Println(errors.Cause(err))
    }
    fmt.Println(stringx.Pluralize(3, "module")) // 3 modules
}
```

### Option 2: observability facade combo

```bash
go get github.com/oekit/logx github.com/oekit/tracing github.com/oekit/metrics github.com/oekit/registry
```

`logx` is the logging facade for the whole matrix (see the [Logging Guide](/en/guide/logging.html)),
`tracing` provides OTel integration and trace_id context, `metrics` provides the Prometheus Registry,
`registry` provides the service registry & discovery abstraction with a Nacos implementation.

### Option 3: HTTP / RPC full-stack skeleton

```bash
# HTTP service: middleware stack + Hertz runtime + application bootstrap
go get github.com/oekit/middleware github.com/oekit/hertz github.com/oekit/bootstrap
# RPC service: Kitex ecosystem
go get github.com/oekit/kitex github.com/oekit/nns github.com/oekit/nns-endpoint
```

For the full-stack skeleton see the [HTTP Service Guide](/en/guide/http-service.html) and the [RPC Service Guide](/en/guide/rpc-service.html).

## Module map

Dependencies run strictly bottom-up — upper layers combine freely, lower layers never depend upward:

| Capability layer | Modules | Description |
|---|---|---|
| Application bootstrap · Framework ecosystem | [bootstrap](https://github.com/oekit/bootstrap) · [hertz](https://github.com/oekit/hertz) · [kitex](https://github.com/oekit/kitex) · [middleware](https://github.com/oekit/middleware) · [workflow](https://github.com/oekit/workflow) · [k8s](https://github.com/oekit/k8s) | Composition root and readiness gate, Hertz/Kitex runtime (`RunServer WithOnReady` TCP probe + transportx/chainmw bridging; includes CRUD handler and xDS circuit breaker subpackage), middleware stack + chainmw framework-agnostic kernel, workflow orchestration, K8s client and Lease leader election |
| Data access | [gormx](https://github.com/oekit/gormx) · [redisx](https://github.com/oekit/redisx) · [etcdx](https://github.com/oekit/etcdx) · [data](https://github.com/oekit/data) · [timertask](https://github.com/oekit/timertask) | SQL/CRUD, Redis (lock renewal/semaphore/rate limiting), etcd (client/service registry & discovery/distributed lock), cache orchestration + two-level cache, scheduled tasks (optional reliable delivery) |
| Communication · Service governance | [httpx](https://github.com/oekit/httpx) · [nns-endpoint](https://github.com/oekit/nns-endpoint) · [network](https://github.com/oekit/network) · [nns](https://github.com/oekit/nns) · [registry](https://github.com/oekit/registry) | HTTP client (Selector load balancing including p2c + registry-based codec + circuit breaker & retry + net/http RoundTripper bridging), endpoint circuit breaker, WS/NATS, service governance, service registry & discovery + Nacos |
| Observability | [tracing](https://github.com/oekit/tracing) · [metrics](https://github.com/oekit/metrics) | OTel tracing, Prometheus metrics |
| Foundation libraries | [pkg](https://github.com/oekit/pkg) · [concurrency](https://github.com/oekit/concurrency) · [logx](https://github.com/oekit/logx) · [core](https://github.com/oekit/core) · [authx](https://github.com/oekit/authx) (formerly kitx) | Micro utilities (import on demand), concurrency primitives + three-state circuit breaker, unified logging facade (redaction/two-way slog bridge), config/transport/chain/lifecycle building blocks, identity & validation + non-cryptographic hashing |

> [!TIP] Tip
> > **Tip**: always use `@latest` for versions. Each repo carries independent SemVer; upgrades are never coupled.

<!-- deps-table:start -->
## How much does installing it drag in (measured from a consumer)

The flip side of "take what you need" is **cost**: how much gets pulled in when you install one module.
The table below shows **measured values** — after `go get github.com/oekit/<unit>@latest` in an empty
consumer module, count the module graph from `go list -m all` (excluding the consumer itself).
These are not declarations from any repo's `go.mod`; declarations don't count as evidence.

Weight tiers: zero third-party / light (≤5) / medium (≤20) / heavy (>20).
Machine-readable version: [deps.json](https://oekit.github.io/deps.json).

Measured by `matrix-tools/scripts/consumer_probe.py`, generated by `gen_deps_doc.py`,
refreshed with the weekly matrix audit.

| Module | Pulls in | Of which third-party | Weight |
|---|---|---|---|
| [`logx`](https://github.com/oekit/logx) | 1 | 0 | zero third-party |
| [`oekit`](https://github.com/oekit/oekit) | 36 | 0 | zero third-party |
| [`pkg`](https://github.com/oekit/pkg) | 1 | 0 | zero third-party |
| [`timertask`](https://github.com/oekit/timertask) | 2 | 0 | zero third-party |
| [`concurrency`](https://github.com/oekit/concurrency) | 3 | 1 | light |
| [`logx/sink`](https://github.com/oekit/logx/sink) | 2 | 1 | light |
| [`workflow`](https://github.com/oekit/workflow) | 5 | 1 | light |
| [`authx`](https://github.com/oekit/authx) | 12 | 9 | medium |
| [`kitex/cmd/thrift2openapi`](https://github.com/oekit/kitex/cmd/thrift2openapi) | 10 | 9 | medium |
| [`redisx`](https://github.com/oekit/redisx) | 17 | 13 | medium |
| [`timertask/redis`](https://github.com/oekit/timertask/redis) | 18 | 13 | medium |
| [`core`](https://github.com/oekit/core) | 17 | 15 | medium |
| [`network`](https://github.com/oekit/network) | 20 | 15 | medium |
| [`registry`](https://github.com/oekit/registry) | 20 | 15 | medium |
| [`bootstrap`](https://github.com/oekit/bootstrap) | 21 | 16 | medium |
| [`logx/hlog`](https://github.com/oekit/logx/hlog) | 25 | 22 | heavy |
| [`data`](https://github.com/oekit/data) | 31 | 25 | heavy |
| [`gormx`](https://github.com/oekit/gormx) | 33 | 30 | heavy |
| [`logx/kitexlog`](https://github.com/oekit/logx/kitexlog) | 45 | 42 | heavy |
| [`logx/hertzlog`](https://github.com/oekit/logx/hertzlog) | 45 | 44 | heavy |
| [`metrics`](https://github.com/oekit/metrics) | 53 | 50 | heavy |
| [`httpx`](https://github.com/oekit/httpx) | 73 | 65 | heavy |
| [`k8s`](https://github.com/oekit/k8s) | 80 | 77 | heavy |
| [`etcdx`](https://github.com/oekit/etcdx) | 97 | 91 | heavy |
| [`tracing`](https://github.com/oekit/tracing) | 117 | 114 | heavy |
| [`nns-endpoint`](https://github.com/oekit/nns-endpoint) | 133 | 121 | heavy |
| [`hertz`](https://github.com/oekit/hertz) | 140 | 124 | heavy |
| [`bootstrap/obs`](https://github.com/oekit/bootstrap/obs) | 144 | 136 | heavy |
| [`bootstrap/nacos`](https://github.com/oekit/bootstrap/nacos) | 149 | 139 | heavy |
| [`nns`](https://github.com/oekit/nns) | 147 | 139 | heavy |
| [`middleware`](https://github.com/oekit/middleware) | 165 | 157 | heavy |
| [`registry/nacos`](https://github.com/oekit/registry/nacos) | 172 | 166 | heavy |
| [`registry/nacosimpl`](https://github.com/oekit/registry/nacosimpl) | 171 | 166 | heavy |
| [`kitex/istio`](https://github.com/oekit/kitex/istio) | 212 | 211 | heavy |
| [`kitex/observability/tracing/instrumentation/kitexotel`](https://github.com/oekit/kitex/observability/tracing/instrumentation/kitexotel) | 227 | 223 | heavy |
| [`kitex`](https://github.com/oekit/kitex) | 304 | 292 | heavy |
<!-- deps-table:end -->

---
title: Migration Guide
---

Migrating from the ekit monolith to oekit: path mapping, API changes, version correspondence, and upgrades within the oekit matrix.

## Path Mapping

| Legacy | New | Status |
|---|---|---|
| git.enjoye.top/enjoydream/ekit/ | `github.com/oekit/<module>` | Monolith frozen, security fixes only |
| github.com/oekit/ (16 micro libs) | github.com/oekit/pkg/ | Micro-repos deleted; old versions still resolve via proxy cache |
| github.com/oekit/pkg/uidgen · validator | github.com/oekit/kitx/uidgen · validator | Split 2026-10-17 (pkg v0.10.0, BREAKING; split into kitx, renamed authx on 2026-11-23, renamed back to kitx on 2027-01-01); package names and behavior contracts unchanged |
| github.com/oekit/authx (module) | github.com/oekit/kitx | Renamed back to kitx on 2027-01-01 (BREAKING since v0.27.0: change import prefix and bump require to v0.27.0; the old module path is frozen at v0.26.4) |
| github.com/oekit/redis | github.com/oekit/redisx | Renamed 2026-10-16 (removes go-redis package name clash); legacy path redirect ≤ v0.4.0 |
| github.com/oekit/gorm | github.com/oekit/gormx | Renamed 2026-10-16 (avoids confusion with gorm.io/gorm); legacy path redirect ≤ v0.2.1 |

### ekit monolith imports → oekit modules (complete path mapping)

> The table below was verified against a real full migration of a monolith project (18 import
> paths → multiple modules), cross-checked against `go doc` / the directory tree. **Since
> 2026-10-17 every module in the matrix has been flattened to the repository root** (no
> `module-name/same-name-subdir` two-level layout); the table below matches the current layout.

| ekit monolith path | oekit new home | Notes |
|---|---|---|
| `config`(`LoadDotEnv` / `Get*` / `OverlayMerge` / `ParseDuration`) | **`github.com/oekit/core/config`** | ⚠️ registry v0.2.6 once had `config/`, **removed in v0.3.0**; config's new home is core/config — don't look in registry. For env-wins semantics use `config.ApplyEnvOverlay[T]` (core v0.8.0) |
| `middleware/traceid/hmw` | `github.com/oekit/middleware/hmw` | Moved to the **module root** (no longer nested under traceid) |
| `middleware` (package name `mw`) | `github.com/oekit/middleware` | Root package `mw` (middleware/middleware two-level layout flattened) |
| `hertz` | `github.com/oekit/hertz` | **Module root** (hertz/hertz two-level layout flattened since v0.6.0); package name remains `hertz` |
| `hertz/sse` | `github.com/oekit/hertz/sse` | sse under the module root |
| `hertz/metrics` | `github.com/oekit/hertz/metrics` | metrics under the module root |
| `handler/validatorh` | `github.com/oekit/hertz/validatorh` | Folded back into the hertz subpackage |
| `handler/crudh` | `github.com/oekit/hertz/crudh` | Same as above |
| `network/octopus` | **Removed** | A business push client is not a general-purpose network client; oekit does not provide one — keep it in your business repo |
| `network/<pkg>`(conn/mq/nats/streamx/wsutil) | `github.com/oekit/network/<pkg>` | Two-level directory flattened in v0.5.0 |
| `bootstrap.Run(Config{...})` | `github.com/oekit/bootstrap` | **Run(Config) removed in v0.4.0** — see the rewrite example below |
| `data/cache`, `data/gormx` | `github.com/oekit/data/cache`, `github.com/oekit/data/gormx` | Direct same-name mapping |
| `concurrency/async` | `github.com/oekit/concurrency/async` | Direct same-name mapping |
| `observability/logx` | `github.com/oekit/logx` | observability dissolved |
| `observability/metrics` | `github.com/oekit/metrics` | Same as above |
| `observability/tracing` | `github.com/oekit/tracing` | Same as above |
| `pkg/*`(errors/stringx/...) | `github.com/oekit/pkg/*` | 16 micro libs folded into pkg |

> [!NOTE] Module layout fully flattened
> Every repo in the matrix that had a "module-name/same-name-subdir" two-level structure has been
> flattened to the repository root (2026-10-17): `registry` (v0.4.0), `nns` (v0.4.0), `workflow`
> (v0.3.0), `kitex` (folded in v0.6.0), `middleware`, `hertz`, `network` (v0.5.0). Imports **no
> longer contain a duplicated module segment**: it is `github.com/oekit/hertz/sse`, not
> `github.com/oekit/hertz/hertz/sse`. bootstrap's `bootstrap/nacos`, `bootstrap/obs`, `logx/sink`
> etc. are **standalone nested modules** (with their own tags), not leftovers of two-level
> directories.
>
> **The full matrix has 21 nested modules** (each released independently; the import path is the
> module path): `bootstrap/nacos`, `bootstrap/obs`, `logx/sink`, `logx/hlog`, `logx/hertzlog`,
> `logx/kitexlog`, `timertask/redis`, `registry/nacosimpl`, `registry/nacos`,
> `kitex/observability/tracing/instrumentation/kitexotel`, `kitex/istio`,
> `tracing/gormotel`, `tracing/redisotel`, `core/transport/hertzbridge`,
> `hertz/crudh`, `hertz/health/redischeck`.
> (`kitex/cmd/thrift2openapi` and `hertz/validatorh` were folded back into their root modules in
> 2027-01 — merge adds 0 dependency modules and import paths stay unchanged.) They are
> the vehicle for **dependency isolation** —
> a consumer that only imports the root module is not pulled into these heavy dependencies
> (`logx/sink` isolates lumberjack, `bootstrap/nacos` isolates ~50 Alibaba Cloud SDKs,
> `timertask/redis` isolates go-redis, `kitex/istio` isolates xds, `kitex/.../kitexotel` isolates
> obs-opentelemetry — without isolation the last two would lift apache/thrift to v0.16.0, breaking
> downstream Thrift code generated against thrift 0.13). Install them only when needed:
>
> ```bash
> go get github.com/oekit/logx/sink@latest
> go get github.com/oekit/bootstrap/nacos@latest
> go get github.com/oekit/timertask/redis@latest
> ```
>
> The full 15 entries (with responsibilities and install lines) are in the "nested modules"
> section of [llms.txt](https://oekit.github.io/llms.txt).

### bootstrap.Run removal rewrite (v0.4.0)

```go
// Old (ekit / oekit ≤ v0.3.x):
app, err := bootstrap.Run(bootstrap.Config{
    ServiceName:     "svc",
    ShutdownTimeout: 10 * time.Second,
}, func(ctx context.Context) error { ... })

// New (oekit ≥ v0.4.0):
b, err := bootstrap.New(
    bootstrap.WithServiceName("svc"),
    bootstrap.WithShutdownTimeout(10*time.Second),
)
if err != nil { ... }
_ = b.Run(func(ctx context.Context) error { ... })
```

When migrating services, note the **readiness gate contract** (since bootstrap/nacos v0.3.0): for
services with `WithNNS` injected, userFn must call `app.Ready()` after the server is ready
(recommended: trigger automatically via hertz/kitex `RunServer`'s `WithOnReady`), otherwise the
service never enters the registry; block in userFn with `<-app.Context().Done()` — returning means
voluntary shutdown. See section 5 of the [HTTP Service Guide](/en/guide/http-service.html).

Metrics / NNS / Tracing components moved to nested modules:

| Legacy | New |
|---|---|
| Metrics component inside bootstrap | `github.com/oekit/bootstrap/obs` |
| Tracing component inside bootstrap | `github.com/oekit/bootstrap/obs` |
| NNS component inside bootstrap | `github.com/oekit/bootstrap/nacos` |

### Rewrite imports in one command

**Long-path rules must come first** (`traceid/hmw` before `middleware`, `hertz/sse` before
`hertz` — otherwise the short prefix matches first and corrupts the long path rewrite):

```perl
perl -pi -e '
s{git\.enjoye\.top/enjoydream/ekit/middleware/traceid/hmw}{github.com/oekit/middleware/hmw}g;
s{git\.enjoye\.top/enjoydream/ekit/hertz/(sse|metrics)}{github.com/oekit/hertz/$1}g;
s{git\.enjoye\.top/enjoydream/ekit/observability/logx}{github.com/oekit/logx}g;
s{git\.enjoye\.top/enjoydream/ekit/observability/metrics}{github.com/oekit/metrics}g;
s{git\.enjoye\.top/enjoydream/ekit/concurrency/async}{github.com/oekit/concurrency/async}g;
s{git\.enjoye\.top/enjoydream/ekit/data/(cache|gormx)}{github.com/oekit/data/$1}g;
s{git\.enjoye\.top/enjoydream/ekit/handler/validatorh}{github.com/oekit/hertz/validatorh}g;
s{git\.enjoye\.top/enjoydream/ekit/network/}{github.com/oekit/network/}g;
s{git\.enjoye\.top/enjoydream/ekit/pkg/}{github.com/oekit/pkg/}g;
s{git\.enjoye\.top/enjoydream/ekit/middleware}{github.com/oekit/middleware}g;
s{git\.enjoye\.top/enjoydream/ekit/hertz}{github.com/oekit/hertz}g;
s{git\.enjoye\.top/enjoydream/ekit/config}{github.com/oekit/core/config}g;
s{git\.enjoye\.top/enjoydream/ekit/bootstrap}{github.com/oekit/bootstrap}g;
' $(grep -rl 'enjoydream/ekit' --include='*.go' .)
```

After it runs, `go mod tidy` + build; bootstrap.Run call sites need manual rewriting per the
previous section (it is not a pure path substitution). For a machine-readable rule table and
call-site-level rewrites see `matrix-tools/scripts/ekit2oekit.py` (`--print-rules`).

> [!WARNING] Note
> > **Type identity**: all modules in the same process must use the **same** `oekit/pkg/errors`.
> > Mixing in the old `oekit/errors` makes BizError As/Is fail to recognize each other (Not Found
> > becomes 500). Since pkg v0.12.0, `errors.New/As/Is/Unwrap` pass through with stdlib-identical
> > types; sentinel errors need only a single import.

## Mixed-dependency transition period

When downstream libraries are still on ekit but the main project has moved to oekit, the
`logx.Logger` interfaces on the two sides are **signature-for-signature identical in shape, but
interface values are not assignable to each other** — `Level` / `Attr` in `SetLevel(Level)` /
`WithAttrs(...Attr)` are named types of their respective packages; the compiler reports:

```text
cannot use ekitLogger (variable of type ekitlogx.Logger)
    as oekitlogx.Logger value in argument to SetLogger:
    wrong type for method SetLevel
    (have SetLevel(ekitlogx.Level), want SetLevel(oekitlogx.Level))
```

### 5-method delegation bridge

Delegate only 5 methods, promote the rest; `Level` is `iota` 0-3 (Debug/Info/Warn/Error) on both
sides, so it converts directly:

```go
// logxbridge is for the transition period only; delete the whole file once downstream releases (about 45 lines).
type bridgedLogger struct{ inner ekitlogx.Logger }

func (b bridgedLogger) WithCtx(ctx context.Context) oekitlogx.Logger {
    return bridgedLogger{b.inner.WithCtx(ctx)}
}
func (b bridgedLogger) WithService(name string) oekitlogx.Logger {
    return bridgedLogger{b.inner.WithService(name)}
}
func (b bridgedLogger) WithAttrs(attrs ...oekitlogx.Attr) oekitlogx.Logger {
    old := make([]ekitlogx.Attr, 0, len(attrs))
    for _, a := range attrs {
        old = append(old, ekitlogx.Attr{Key: a.Key, Value: a.Value})
    }
    return bridgedLogger{b.inner.WithAttrs(old...)}
}
func (b bridgedLogger) WithGroup(name string) oekitlogx.Logger {
    return bridgedLogger{b.inner.WithGroup(name)}
}
func (b bridgedLogger) SetLevel(lv oekitlogx.Level) {
    b.inner.SetLevel(ekitlogx.Level(lv)) // iota 0-3, isomorphic on both sides
}
// remaining methods (Debug/Info/Warn/Error, Ctx*, *f) promote directly or forward in one line
```

When the transition ends (downstream releases catch up with oekit), delete the bridge file and
pass `logx.Logger` directly.

## Upgrading within the oekit matrix (2026-10-17/18 wave)

Downstreams that have already completed the ekit→oekit migration should watch these path/API
changes when upgrading to recent versions:

| Legacy (early oekit) | New | Version |
|---|---|---|
| `github.com/oekit/pkg/uidgen` · `pkg/validator` | `github.com/oekit/kitx/uidgen` · `kitx/validator` | pkg v0.10.0 (BREAKING, mechanical import replacement; split into kitx, renamed authx on 2026-11-23, renamed back to kitx on 2027-01-01) |
| `github.com/oekit/pkg/collectionx` | `github.com/oekit/pkg/container` | pkg v0.9.0 (type names/signatures unchanged) |
| `github.com/oekit/logx/shutdown` | `github.com/oekit/core/lifecycle` | logx v0.5.0 deprecated alias (the real Manager lives in core, zero external deps) |
| `httpx.WithBalance(strategy)` / `loadbalance.Balancer` family | `httpx.WithSelector(sel)` / `loadbalance.NewSelector("roundrobin")`; `NewConsistentHashBalance` → `NewConsistentHashSelector`; `WeightedResolver` → `InstanceResolver` | httpx v0.4.0 (BREAKING, no compatibility path; since v0.5.0 Selector also has a p2c adaptive policy) |
| `registry/registry`, `nns/nns`, `workflow/workflow`, `kitex/kitex`, `middleware/middleware`, `hertz/hertz` two-level paths | each module root (`github.com/oekit/<mod>`) | registry/nns v0.4.0 · workflow v0.3.0 · kitex v0.6.0 · middleware/hertz flattened |
| `logx.NewFileSink` and other root-package Sinks | `github.com/oekit/logx/sink` nested module | logx v0.4.0 |
| `bootstrap.Run(Config{...})` | `bootstrap.New(With*...)` + `b.Run(fn)` + readiness gate `app.Ready()` | bootstrap v0.4.0 / v0.6.0 |
| self-implemented `concurrency.Breaker` interface | since v0.13.0 the interface adds `State()` (external implementers must add the method; `NewBreaker` users are unaffected); same release changes behavior: the open state admits no traffic (probabilistic formula admission removed, only forcePass probe + half-open probe after cooldown) | concurrency v0.13.0 |
| `timertask.NewRedisBackend` / `RedisBackend` / `ShardManager` / `NewShardManager` | nested module `github.com/oekit/timertask/redis` (`redis.New(...)`) | timertask v0.2.0 (BREAKING — the Redis backend moved out of the root package into a nested module; the root package requires only pkg; neither `import timertask` nor `import timertask/local` pulls redis into the module dependency surface, so pure-stdlib embedded scenarios work; `Task`/`Handler`/all `With*` options and `LocalBackend` are **completely unchanged**) |
| the `data/timertask` shell's 4 forwarding symbols `RedisBackend` / `NewRedisBackend` etc. | depend on `github.com/oekit/timertask/redis` directly | data v0.15.0 (facade tracks versions: the shell syncs with the source repo; the Redis shape is no longer forwarded through the data facade) |
| `kitex.NewLogger` (Kitex klog→logx bridge, in the `github.com/oekit/kitex` repo) | `kitexlog.NewLogger` in `github.com/oekit/logx/kitexlog` | logx v0.2.0 (**non-breaking optional migration** — the old `kitex.NewLogger` remains as a Deprecated delegating alias and still works; but users who only want the log bridge, after moving to `logx/kitexlog`, **no longer need to import the heavy kitex module** — one whole kitex less in the dependency graph) |

## API change table (relative to the ekit monolith)

| Legacy (ekit monolith) | New (oekit) | Notes |
|---|---|---|
| middleware package (incl. contrib) | oekit/middleware (package `mw`) + contrib subpackage | Split out in Round-2, became its own repo in Round-3 |
| handler/crudh·validatorh | oekit/hertz/crudh·validatorh | Split out as standalone repo oekit/handler in Round-3, folded back into hertz subpackages on 2026-10-16 |
| nns.MakeHTTPEndpoint / MakeGRPCEndpoint | oekit/nns-endpoint: `endpoint.NewHTTPEndpointFactory(nnsClient.ServiceClient())` | Round-4 split; factory lifecycle is managed by the caller |
| observability/logx · metrics · tracing | oekit/logx · oekit/metrics · oekit/tracing | observability dissolved in Round-2 |
| bootstrap.Run(Config{...}) | bootstrap.New(WithServiceName, WithShutdownTimeout) + b.Run(fn) | Run(Config) removed in v0.4.0; Metrics/NNS/Tracing moved to bootstrap/obs, bootstrap/nacos |
| workflow (in the monolith) | oekit/workflow | Depends on logx, split into its own repo |
| examples/kitex (in the monolith) | oekit/kitex-examples | The kitex main repo shed the bootstrap chain |

## Version table (2026-10-18 snapshot, late)

| Module | Version | Module | Version |
|---|---|---|---|
| pkg | v0.14.0 | registry | v0.4.1 |
| concurrency | v0.16.0 | timertask | v0.1.9 |
| logx | v0.7.0 | nns / nns-endpoint | v0.4.1 / v0.2.3 |
| core / kitx | v0.9.1 / v0.2.0 | middleware | v0.11.0 |
| metrics / tracing | v0.1.7 / v0.2.2 | gormx / redisx / data | v0.6.0 / v0.9.0 / v0.14.0 |
| httpx | v0.6.1 | bootstrap | v0.6.2 |
| hertz / kitex | v0.7.0 / v0.6.2 | workflow / kitex-examples | v0.3.1 / v0.1.17 |
| etcdx / k8s / network | v0.1.5 / v0.1.2 / v0.5.4 | | |

Pull this verified compatible combination in one shot: `go get github.com/oekit/oekit@latest` (BOM
snapshot, [MATRIX.md convention](https://github.com/oekit/oekit)); each module follows its own tag
(`go get github.com/oekit/<mod>@latest`), the table above is only a migration snapshot; for the
machine-readable live matrix see [versions.json](/versions.json).

## Where the archived repos went

- ekit monolith (git.enjoye.top) — frozen, full history and architecture docs (docs/PLATFORM_CONTRACT.md)
- oekit/observability — dissolved in Round-2 (repo deleted): logx→oekit/logx, metrics→oekit/metrics, tracing→oekit/tracing
- oekit/{errors,validator,stringx,slicex,enumx,convert,encoding,jsonrepair,httpjson,mathx,pathx,pagination,ptrx,timex,uidgen,cache} — Round-4 micro libs, folded into oekit/pkg (repos deleted; uidgen/validator were split out again to oekit/kitx in pkg v0.10.0, renamed oekit/authx on 2026-11-23, renamed back to oekit/kitx on 2027-01-01)

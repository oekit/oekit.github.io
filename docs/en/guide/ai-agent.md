---
title: AI Agent Guide
---

Get humans and AI agents both using oekit correctly within 5 minutes: machine-readable entry points, a module selection decision tree, and hard rules that must be followed.

## Three entry points for agents

  
| Entry point | Address | Purpose |
|---|---|---|
| llms.txt | [oekit.github.io/llms.txt](https://oekit.github.io/llms.txt) | Machine-readable index of the whole matrix: one-line descriptions of 23 independently released root modules + 23 nested modules + 1 BOM umbrella repo `oekit` = 47 release units + all documentation links — one fetch builds a global picture |
| AGENTS.md | repository root of each repo | That repo's authoritative development rules: hard rules for error handling/logging/concurrency + this repo's package list. Must be read before changing code |
| go doc | `go doc github.com/oekit/` | Interface signatures follow the source; every repo ships tests — for suspicious usage go straight to the _test.go files |

  
## Module selection decision tree

  
```bash
Need strings/slices/type conversion/time/IDs?
  └─ go get github.com/oekit/pkg     // foundation micro utilities (zero third-party dependencies; import on demand)
  └─ go get github.com/oekit/authx   // identity & validation + non-cryptographic hashing (uidgen/validator/hash; formerly kitx)
Error handling? For services use pkg/errors (BizError dual codes); for libraries use stdlib errors/%w + sentinels
Need logging? ── github.com/oekit/logx      // WithService + Ctx* methods
Sending HTTP requests?
  ├─ Calling an internal service (needs discovery/circuit breaker/retry/LB) → oekit/httpx + oekit/nns
  ├─ Existing net/http code, one line to join governance → oekit/httpx NewRoundTripper/StdClient (v0.6.0)
  └─ Plain HTTP with JSON parsing      → pkg/httpjson (zero dependencies)
Building an HTTP service? ── oekit/middleware + oekit/hertz + oekit/bootstrap
Building an RPC service? ── oekit/kitex (+ oekit/nns + oekit/nns-endpoint)
Need a database? ── oekit/gormx (CRUD Service)
Need Redis? ── oekit/redisx (+ distributed rate limiting ratelimit / distributed lock & semaphore distlock)
Need cache orchestration? ── oekit/data (cache/cached write-through invalidation/twolevel two-level broadcast)
Need etcd? ── oekit/etcdx (client/service registry & discovery/distributed lock); need a K8s client or Lease leader election? ── oekit/k8s
Rate limiting / circuit breaking / load shedding?
  ├─ Distributed rate limiting → oekit/redisx ratelimit subpackage; brute-force lockout → oekit/concurrency Lockout
  ├─ In-process rate limiting / three-state adaptive circuit breaker / CPU load shedding / sliding window → oekit/concurrency (ratelimit/breaker/shedding)
  └─ HTTP server overload protection → oekit/middleware SheddingMiddleware (opt-in)
```

  
## Hard rules red lines (violating them produces broken code)

  
1. **Error handling (two tiers by form)**
    - **Service form** (has a handler layer / HTTP status mapping): use only `github.com/oekit/pkg/errors`
      (BizError dual codes). Mixing in the old `oekit/errors` makes BizError As/Is mutually invisible —
      a Not Found breaks into 500 (this has actually happened in production).
    - **Library form** (imported SDK/component library, no handler): stdlib `errors` /
      `fmt.Errorf("%w")` plus exported sentinels/error types is enough; BizError is **not** required.
      If interoperability with oekit services is needed, the only requirement is that the error chain
      be traversable by `errors.Is/As`.
1. **Logging uses kv style** (all forms): `log.Info("msg", "key", val)`, not printf style;
   with ctx use `CtxInfo/CtxError` (carries trace_id automatically).
1. **SDK packages declaring a package-level logger must use `logx.Delegating("component-name")`** (all forms);
   `logx.Default()`/`WithService` are forbidden (init-order issues make consumer configuration ineffective).
1. **Bare `go func` is forbidden** (all forms): use the GoSafe family from `concurrency/async` (auto-recovers panics).
1. **A long-running service must block on `<-app.Context().Done()` inside bootstrap.Run** (service form) —
   the service ends as soon as userFn returns.
1. **`app.Ready()` must fire once the server is ready** (service form, bootstrap/nacos v0.3.0+):
   prefer `WithOnReady` on hertz/kitex `RunServer` — if the readiness gate is never triggered, NNS registration
   never happens and the service cannot be discovered.

## Five steps to onboard a new module

```text
1. Locate the module repo with the decision tree above
2. go get github.com/oekit/<mod>@latest
3. Read that repo's AGENTS.md (hard rules) + README quick-start examples
4. Write code; for uncertain APIs use go doc / go straight to the source and _test.go
5. Test conventions: table-driven + t.Run subtests; file names xxx_test.go
```

  
> [!TIP] Tip
> > **Tip for agents**: modules in this matrix upgrade frequently (0.x stage); check the latest tag before pinning a version.
> > **When checking tags always use `GOPROXY=direct`** — the default proxy's version list cache lags, and on
> > high-frequency release days `go list -m -versions` returns a stale list, leading you to think you have
> > pinned the latest:
> >
> > ```bash
> > GOPROXY=direct go list -m -versions github.com/oekit/pkg
> > GOPROXY=direct go list -m github.com/oekit/pkg@latest
> > ```
> >
> > The old paths `git.enjoye.top/enjoydream/ekit` (monolith, frozen), `yi-nology`,
> > `openekit` have all migrated to `github.com/oekit` — do not generate code against the old paths.

  
## Unified CI rules (change CI in exactly one repo)

  Every module repo's `.github/workflows/ci.yml` is a **thin call layer** pointing at
  the shared reusable workflow `go-ci.yml@main` in [oekit/.github](https://github.com/oekit/.github)
  (gofmt → golangci-lint → vet → race tests → coverage gate → coverage artifact).

  - **To upgrade the lint version / add gate steps: change only `oekit/.github`; merging takes effect across the whole org** —
    do not copy rules into each module repo's ci.yml (that is the pre-migration pattern).
  - Each repo's ci.yml carries only per-repo parameters: `go-version` (tracks the repo go.mod major/minor),
    `coverage-threshold` (default 30, 0 disables), `test-script`, `additional-script`,
    `test-nested` (default true — the shared workflow auto-discovers nested go.mod submodules and
    runs build + test -race on them; nested-module testing is handled by it, no extra per-repo script needed).
  - Known exceptions: the nested submodules of `bootstrap` and `logx` (nacos/obs, hlog/hertzlog/kitexlog/sink)
    are handled automatically by `test-nested`; `kitex-examples` only builds, no tests
    (`test-script: go build ./...` + coverage gate disabled).
  - **Security scanning (Go CodeQL)**: the shared reusable workflow `codeql-go.yml@main`
    (default `security-extended` query suite, manual build mode covering the root module + all nested
    submodules) — schedule-only (weekly on Mondays) + manual dispatch, **never a PR/push gate**; static
    security findings do not block merges. First batch covers 4 security-sensitive repos:
    `pkg`, `authx`, `logx`, `httpx`.
  - Onboarding a new repo: copy the template from the `.github` README, or run its `scripts/sync-callers.sh`
    to generate one from a full legacy ci.yml.
  - A caller referencing `@main` takes effect immediately; for stability pin to a tag instead (e.g. `@v1`).

  
## How humans should use this

  The same entry points are simpler for humans: pick a repo from the module map on the [home page](/en/) →
  the README top holds a copy-pasteable minimal example →
  go deeper in the [guide](/en/guide/getting-started.html); each module's "Matrix Overview" table tells you what
  it depends on and what depends on it, so you avoid pulling in layers you do not need.

---
layout: home
hero:
  name: "oekit"
  text: "Open Easy Kit"
  tagline: "Open · Easy · Toolkit — 23 independently released root modules + 21 nested modules + 1 BOM umbrella repo = 45 release units: micro utilities, identity & validation, logging/tracing/metrics facades, service registry & discovery, HTTP/Kitex ecosystem, application bootstrap"
  actions:
    - theme: brand
      text: Get Started
      link: /en/guide/getting-started.html
    - theme: alt
      text: AI Agent Guide
      link: /en/guide/ai-agent.html
    - theme: alt
      text: GitHub
      link: https://github.com/orgs/oekit/repositories
features:
  - icon: 🟢
    title: Open
    details: Everything under the MIT license; the source is the documentation. All repositories are public, auditable, and forkable — no platform lock-in.
  - icon: ⚡
    title: Easy
    details: Each module does one thing and works on import; micro libraries have zero dependencies, or at most one internal dependency.
  - icon: 🧰
    title: Kit
    details: From the pkg micro libraries to Hertz/Kitex ecosystem adapters — same conventions, same layered interfaces.
  - icon: 🤖
    title: AI Agent friendly
    details: An authoritative AGENTS.md in every repo, a machine-readable llms.txt index across the site, and hard rules such as type identity written down.
---

## Module matrix

Dependencies run strictly bottom-up — upper layers combine freely, lower layers never depend upward (full picture in the [Architecture Overview](/en/about/architecture.html)):

![oekit module matrix · architecture overview](/architecture.svg)

| Capability layer | Modules |
|---|---|
| Application bootstrap · Framework ecosystem | [bootstrap](https://github.com/oekit/bootstrap) · [hertz](https://github.com/oekit/hertz) · [kitex](https://github.com/oekit/kitex) · [middleware](https://github.com/oekit/middleware) · [workflow](https://github.com/oekit/workflow) · [k8s](https://github.com/oekit/k8s) |
| Data access | [gormx](https://github.com/oekit/gormx) · [redisx](https://github.com/oekit/redisx) · [etcdx](https://github.com/oekit/etcdx) · [data](https://github.com/oekit/data) · [timertask](https://github.com/oekit/timertask) |
| Communication · Service governance | [httpx](https://github.com/oekit/httpx) · [nns-endpoint](https://github.com/oekit/nns-endpoint) · [network](https://github.com/oekit/network) · [nns](https://github.com/oekit/nns) · [registry](https://github.com/oekit/registry) |
| Observability | [tracing](https://github.com/oekit/tracing) · [metrics](https://github.com/oekit/metrics) |
| Foundation libraries | [pkg](https://github.com/oekit/pkg) (micro utilities) · [concurrency](https://github.com/oekit/concurrency) · [logx](https://github.com/oekit/logx) (unified logging facade) · [core](https://github.com/oekit/core) · [kitx](https://github.com/oekit/kitx) (identity & validation + hash; reverted from authx on 2027-01-01)|

Every module's GitHub README contains a copy-pasteable minimal example; inter-module dependencies are listed in each repo's "Matrix Overview" table.

## Quick start

```bash
# Micro utilities (zero third-party dependencies; import what you need)
go get github.com/oekit/pkg@latest

# Identity & validation
go get github.com/oekit/kitx@latest

# Full HTTP stack
go get github.com/oekit/middleware@latest github.com/oekit/hertz@latest
```

## Compatibility

| Old path (archived/deleted) | New path |
|---|---|
| `git.enjoye.top/enjoydream/ekit/…` (monolith, frozen) | `github.com/oekit/…` |
| `github.com/oekit/<micro>` (16 micro libraries) | `github.com/oekit/pkg/<micro>` |
| `github.com/oekit/pkg/uidgen`, `github.com/oekit/pkg/validator` (split out in v0.10.0) | `github.com/oekit/kitx/uidgen`, `github.com/oekit/kitx/validator` |
| `github.com/oekit/pkg/collectionx` (absorbed in pkg v0.9.0) | `github.com/oekit/pkg/container` |
| `github.com/oekit/logx/shutdown` (alias, deprecated) | `github.com/oekit/core/lifecycle` |
| `registry/registry`, `nns/nns`, `workflow/workflow`, `kitex/kitex`, `middleware/middleware`, `hertz/hertz` double-nested paths (flattened on 2026-10-17) | `github.com/oekit/<mod>` (module root) |
| `httpx.WithBalance` / `loadbalance.Balancer` family (removed in httpx v0.4.0) | `httpx.WithSelector` / `loadbalance.Selector` |

Old versions still resolve from the Go module proxy cache.

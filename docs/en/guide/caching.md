---
title: Caching Guide (data)
---

A three-part cache toolkit for data access, all from the single `github.com/oekit/data` module (≥ v0.8.1):
`cache` (interfaces and backends), `cached` (cache CRUD orchestration), `twolevel` (two-level cache + cross-instance invalidation broadcast).

## Toolkit Overview

| Subpackage | Role | In one line |
|---|---|---|
| `cache` | interfaces and backends | `Cache`/`CacheAside`/`BatchGetter` interfaces + LocalCache/SingleFlightCache + key construction |
| `rediscache` | Redis backend | Redis implementation of CacheAside (pipelined MGet) |
| `cached` | orchestration | layers cache-aside semantics onto crud repositories: **writes invalidate the cache, queries build it** |
| `twolevel` | composition | L1 local + L2 remote read-through/write-through + Redis pubsub cross-instance invalidation broadcast |

## Hand-rolled Cache-Aside: cache + rediscache

```go
import (
    "github.com/oekit/data/cache"
    "github.com/oekit/data/rediscache"
)

local := cache.NewLocalCache(cache.LocalConfig[HotConfig]{
    TTL: 30 * time.Second,
    Source: loadHotConfig, // fall back to source on miss
})
remote := rediscache.NewRedisCache(redisCli, rediscache.RedisConfig[HotConfig]{
    Prefix: "hot:", TTL: 24 * time.Hour, Source: loadHotConfig,
})
cfg, err := local.GetOrLoad(ctx, "tenant:acme")
```

- `GetOrLoad` falls back to source on miss and backfills; a `(nil, nil)` from Source caches a null marker (guards against penetration)
- Wrapping the backend with `cache.NewSingleFlightCache(backend)` guards against breakdown (concurrent requests for the same key hit the source only once)
- When multiple keys share one source loader, use the keyed variant (`GetOrLoadWithSourceTTLKeyedEntry` + `cache.KeyedEntry`,
  since pkg v0.72.0) — source-loading merges no longer mix values across keys; the null marker and TTL are isolated per `(cacheKey, mergeKey)`
- `RedisCache.MGet` (since redisx v0.20.0) batches round-trips at **500 keys per batch**;
  sharded clients (Cluster/**Ring**) automatically degrade to **per-key GETs** (under Ring a raw MGET
  routes by the first key only and silently misses other shards' keys), warning once per instance
- `Pipeline.Del/Exists` validates multi-key batches **at enqueue time** on sharded clients —
  cross-slot/shard keys fail fast with `ErrCrossSlotKeys` (detectable via `errors.Is`) instead of a
  CROSSSLOT error at Exec; standalone/sentinel/master-replica setups are unaffected

## Cache CRUD in Three Lines: cached

Layer cache-aside semantics onto a `gormx/crud` repository and use it directly as the repository for `crud.NewBaseService`:

```go
import (
    "github.com/oekit/data/cache"
    "github.com/oekit/data/cached"
    "github.com/oekit/data/crud"
)

repo := cached.NewRepository[User, int64](rawRepo,
    // backend factory: the decorator injects the source-loading function; backend shape and TTL are yours to choose — TTL must be finite,
    // it is the only safety net when cache deletion fails
    func(src cache.SourceFunc[User]) cache.CacheAside[User] {
        return cache.NewSingleFlightCache(cache.NewLocalCache(cache.LocalConfig[User]{
            TTL: 10 * time.Minute, Source: src,
        }))
    },
    cached.WithID[User, int64](func(u *User) int64 { return u.ID }), // can be omitted when embedding gormx.BaseModel
)
svc := crud.NewBaseService[User, int64, CreateUserReq, UpdateUserReq](repo)
```

Once integrated, every operation gets the orchestration automatically:

| Operation | What happens |
|---|---|
| `GetByID` | check the cache first; on miss, load from source and backfill (null marker guards against penetration + SingleFlight guards against breakdown) |
| `GetOne` / `List` | pass-through by default; with query caching enabled, keys use "table version + query fingerprint" |
| Create / Update / Delete / Batch* | **write to the database first; on success**, delete entity keys + bump the table version; a failed invalidation does not roll back the write (errors go through `WithOnError`, TTL is the safety net) |
| `RunInTx` | in-transaction writes only collect an invalidation list; **after a successful commit**, invalidate it in one shot; rollbacks do not invalidate; in-transaction reads pass through |
| `GetByIDs` | one MGet round-trip fetches real values in batch; keys that come back absent fall back to individual GetOrLoad |
| Exists / Count / GetByCondition | always pass through |

### Query Cache (opt-in)

List invalidation semantics are "modify one row → every list cache for that table is invalidated" (table-level version scheme): trade hit rate for consistency:

```go
entityQ := cache.NewLocalCache(cache.LocalConfig[User]{TTL: 5 * time.Minute})
page := cache.NewLocalCache(cache.LocalConfig[cached.QueryPage[User]]{TTL: 5 * time.Minute})
versions := cache.NewLocalCache(cache.LocalConfig[string]{TTL: 24 * time.Hour}) // give version keys a long TTL

qc, err := cached.NewQueryCache[User](entityQ, page, versions, 5*time.Minute) // ttl must be positive
repo := cached.NewRepository[User, int64](rawRepo, factory,
    cached.WithID[User, int64](idOf),
    cached.WithQueryCache[User, int64](qc),
)
```

`ForUpdate` reads are never cached; negative results are not cached; query parameters with indistinguishable values reject the fingerprint and degrade to pass-through.

### Bloom Filter Against Penetration (optional, use with care)

```go
bf, _ := redisCli.NewBloomFilter(ctx, "cached:user:bloom", 0.001, 1_000_000)
cached.WithBloomFilter[User](bf) // ask the bloom filter before hitting the source; "definitely absent" costs zero repository calls
```

Prerequisites: **all writes go through this decorator** (Create Adds automatically, and it takes effect after transaction commit too) + preheating of existing IDs +
monotonically increasing IDs. Violations open a "data disappears" window (bounded by the null marker TTL). Read failures are fail-open.
Batch reads (`GetByIDs`) support the optional `BloomMExister` interface (since data v0.28.0) —
once `redisx.BloomFilter` implements it, the whole key batch is checked in a **single round-trip**
instead of key-by-key probing.

## Multi-instance Two-Level Cache: twolevel

L1 local + L2 Redis read-through/write-through. For multi-instance deployments, attach a `Bus` (Redis pubsub) to broadcast
invalidations and evict L1 copies on every instance:

```go
import (
    "github.com/oekit/data/twolevel"
    redisx "github.com/oekit/redisx"
)

rdb, _ := redisx.NewClientFromAddr(addr, password, 0)
tlc, _ := twolevel.NewTwoLevelCache[User](localL1, redisL2With(src),
    twolevel.WithBus[User](twolevel.NewBus(rdb, "evict:user")))
_ = tlc.Start(ctx)   // start the subscription loop
defer tlc.Close(ctx)
```

- It implements `CacheAside[T]` — drop it straight into the `cached.NewRepository` factory, and the cached write path's
  invalidation automatically "deletes from both levels + broadcasts to all instances"
- Del goes **remote first, then local** (the reverse order lets a stale local value outlive the entire L1 TTL); SetWithTTL's explicit TTL
  applies to both layers at once; null-marker protection against penetration is delegated entirely to the L2 marker
- Only invalidation is broadcast, never backfills; publishing is best-effort (remote instances fall back to TTL)
- **Hard close-order contract** (since data v0.28.0): call `TwoLevelCache.Close(ctx)` before closing the
  underlying redis client — the reverse order leaves a zombie subscription ("parent client closed, subscription
  loop still reconnecting in the background"; PubSub reconnects are bound to fail); the accompanying subscription
  health probe (periodic PING of the underlying client) surfaces that shape early

## Semantic Boundaries You Must Know

> [!WARNING] Five Rules
> > 1. **The pattern is Cache-Aside (delete the cache after write), not dual-write** — delete cache + TTL-based self-healing;
> >    dual-write has two classes of inconsistency that cannot be cured: partial failure and concurrent overwrite
> > 2. **TTL must be finite** — it is the only safety net when invalidation fails; TTL=0 is forbidden in two-level cache
> >    scenarios (one lost broadcast means unbounded staleness)
> > 3. **Returned values are read-only** — a cache hit returns a reference held by the backend (LocalCache is zero-copy);
> >    mutating it pollutes the cache and data-races with concurrent readers
> >    (enable `LocalConfig.CloneOnRead` when you need a freely mutable copy — pkg v0.16.0 onward;
> >    off by default, still zero-copy shared references)
> > 4. **Invalidation is best-effort** — a failed cache delete after a successful write does not roll back the write,
> >    errors are reported through `WithOnError`
> > 5. **Concurrent backfill has a window race** (miss → load stale value → concurrent write → backfill stale value), inherent to
> >    cache-aside, covered by TTL

## Dependency Versions

- `github.com/oekit/data` ≥ **v0.15.0** (the semantic surface of this guide; current latest v0.28.0 — since v0.9.0
  `cache`/`cachetest` are back to pure re-export facades, and native implementations remain only in the cached/twolevel subpackages;
  the v0.28.0-tagged features above require ≥ v0.28.0)
- Companions: pkg ≥ v0.74.1 (BatchGetter + cachetest contract clock injection `RunWithClock`;
  LocalCache optional shapes — `NoBackgroundSweep`/`CloneOnRead`/`EvictPolicy` LRU/`GetEx` hit flag;
  since v0.72.0 keyed shared source loading via `GetOrLoadWithSourceTTLKeyedEntry` + `cache.KeyedEntry`
  isolated per `(cacheKey, mergeKey)`),
  redisx ≥ v0.20.0 (RedisCache.MGet 500-key batching + Ring degradation to per-key GETs,
  `Pipeline.Del/Exists` sharded enqueue-time validation `ErrCrossSlotKeys`, distlock Semaphore)

Install with `go get github.com/oekit/data@latest` in all cases; see the site's
[versions.json](/versions.json) for the version matrix.

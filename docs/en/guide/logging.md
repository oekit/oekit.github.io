---
title: Logging Guide (logx)
---

A unified interface-oriented logging facade: pluggable backends, kv structured logging, automatic caller attribution, trace_id injection, redaction, and a two-way bridge with slog.

## Core Design

`logx` is an interface facade; the underlying implementation can be swapped out wholesale. The interfaces are split into four layers, depend on only what you need:

| Interface | Methods | Purpose |
|---|---|---|
| CoreLogger | Debug/Info/Warn/Error | kv structured (printf style forbidden) |
| FormattedLogger | + Debugf/Infof/Warnf/Errorf | printf style |
| ContextLogger | + CtxDebug/CtxInfo/… (8 in total) | extracts trace_id from ctx automatically |
| Logger | + WithService/WithAttrs/WithGroup/WithCtx/SetLevel | derive child loggers |

Since v0.4.0 the root package is **pure stdlib with zero external dependencies**: Sink capabilities such as rotating files live in the nested module `logx/sink` (bundles lumberjack), so consumers that only use the facade no longer inherit the dependency.

## Service Integration

```go
import "github.com/oekit/logx"

var svcLog = logx.WithService("order-service")

func handle() {
    svcLog.Info("creating order", "order_id", ord, "amount", amt)
    svcLog.CtxError(ctx, "create failed", "err", err) // trace_id attached automatically
}
```

- kv style is the **default convention**; printf style (`Infof`) is reserved for cases that genuinely need formatting
- The `LOG_LEVEL=DEBUG|INFO|WARN|ERROR` environment variable applies uniformly to all backends. For in-process parsing use
  `logx.ParseLogLevel(s)` (returns `(Level, error)` since v0.7.0; a bad value no longer yields nil);
  for "fall back to default on bad config" use `logx.ParseLogLevelOr(s, logx.LevelInfo)`
- The trace_id for `Ctx*` methods is extracted automatically once `traceid.Middleware()` from the tracing module has injected it into ctx
- For expensive kv pairs on hot paths, check the level first: `logx.Enabled(logger, logx.LevelDebug)` (LevelEnabler;
  implementations that do not support it conservatively return true)

## SDK / Foundation Library Integration: Delegating

> [!WARNING] Note
> > **Hard rule**: SDK foundation packages **must not** declare package-level loggers with `logx.Default()` or `WithService` — package-level vars are evaluated at init time, before main()'s SetDefault, so any later configuration by the consumer never takes effect. Always use `Delegating` for lazy resolution.

```text
var flowLog = logx.Delegating("workflow") // resolves Default() only at call time; the component name is rendered as component=workflow
```

## Redaction and Dropping: WithFilter

```go
// credential-type keys are replaced with *** (covers all Core/Ctx/Fmt paths; child loggers derived via With* keep the rule)
safeLog := logx.WithFilter(svcLog, logx.FilterKey("password", "token", "authorization"))
// drop the whole record on match (e.g. noisy healthchecks)
quietLog := logx.WithFilter(svcLog, logx.FilterFunc(func(msg string, kvs []any) bool {
    return msg == "healthcheck ping"
}))
```

## Interoperating with slog (two-way bridge + trace injection)

```go
import (
    "log/slog"

    "github.com/oekit/logx"
)

// forward bridge: third-party libraries expecting *slog.Logger can consume the logx ecosystem directly
sl := logx.Slogger(svcLog)             // levels mapped by name, WithGroup becomes a key prefix
h := logx.SlogHandler(svcLog)          // for when you only need the slog.Handler shape

// TraceHandler: wrap any slog.Handler to inject trace_id automatically
// ——the only way for bare slog projects to join trace correlation (no injection when ctx has no trace; no duplication when it already does)
std := slog.New(logx.TraceHandler(slog.NewJSONHandler(os.Stdout, nil)))
```

Trace sources uniformly go through the extractor registered via `SetTraceExtractor` (consistent with logx/hmw/hertzotel);
customize the key name with `logx.WithTraceKey("trace_id")`.

## Audit Trail: NewAuditLogger

```go
auditLog := logx.NewAuditLogger("order-service") // level locked to LevelInfo
```

Purpose-built for audit/compliance/security trails: level locked at Info, **not subject to `LOG_LEVEL` demotion**; `SetLevel` calls to WARN/ERROR are rejected — "audit trails are never silently filtered by deployment configuration" is a facade-level guarantee.

## Backends and SetDefault

```go
import "github.com/oekit/logx"

logx.SetDefault(logx.NewSlogLogger("my-service")) // structured JSON; NewStdLogger is also available (default LevelInfo)
```

The bridge subpackages `hlog`/`hertzlog`/`kitexlog` are **standalone nested modules** (since v0.2.0), pulled in on demand;
the main module carries zero Hertz/Kitex dependencies: `go get github.com/oekit/logx/hlog` (and `/hertzlog`, `/kitexlog`).

| Backend | Location | Use case |
|---|---|---|
| stdLogger | logx root package `NewStdLogger` | standard library log (default level Info, zero Hertz dependency) |
| slogLogger | logx root package `NewSlogLogger` | structured JSON output |
| sink nested module | [oekit/logx/sink](https://github.com/oekit/logx/tree/main/sink) `NewFileSink`/`NewRotatingSink`/`NewMultiSink` | file / size-based rotation / multi-target (a single failing sink does not block the whole) |
| hlog adapter | [oekit/logx/hlog](https://github.com/oekit/logx/tree/main/hlog) `NewHlogLogger` | matches Hertz hlog output format (falls back to string concatenation) |
| hertzlog bridge | [oekit/logx/hertzlog](https://github.com/oekit/logx/tree/main/hertzlog) | logrus/zap/zerolog/slog four backends → hlog |
| kitexlog bridge | [oekit/logx/kitexlog](https://github.com/oekit/logx/tree/main/kitexlog) `NewLogger` | Kitex klog → logx (FullLogger + Control fully implemented, caller attribution fixed) |

> [!WARNING] Note
> > **Recursion guard**: passing a Logger from the hlog backend back into `hertz.NewLogger`/`kitexlog.NewLogger` recurses infinitely — use `NewSlogLogger` or `NewStdLogger` for framework logs (kitexlog panics defensively).

Sink usage (nested module):

```go
import "github.com/oekit/logx/sink"

fileSink, _ := sink.NewFileSink("/var/log/my-service/app.log")
rotSink, _ := sink.NewRotatingSink("/var/log/my-service/app.log", 100) // 100MB
// the Sink interface can be implemented to plug into Loki/OTLP; MultiSink isolates single-point failures
```

## Where Did Graceful Shutdown Go?

The shutdown manager proper has moved to `github.com/oekit/core/lifecycle` (`lifecycle.Manager`: closer/teardown registration,
signal listening, Drain reference counting, per-job timeouts, panic isolation; logging via injected `*slog.Logger`).
`logx/shutdown` retains only Deprecated type alias forwards; use `core/lifecycle` directly in new code.

## Caller Attribution

Each backend tracks the real caller automatically (the `caller` field); internal frames are skipped by module path prefix.
Bridge adapters (e.g. the kitex/hertz logging bridges) register their own files via `logx.SkipCallerFiles(file)`,
so the caller on framework logs points at the real caller rather than the bridge frame.

---
title: Error Handling Guide
---

pkg/errors is an error chain that runs from the storage layer to the HTTP response: Wrap/Cause, BizError dual codes, and a unified Fail exit.

## Wrap and unwrap

```go
import "github.com/oekit/pkg/errors"

if err := db.Query(...); err != nil {
    // nil-safe (avoids fmt.Errorf %!w() ambiguity); kv fields for structured log correlation
    return errors.Wrap(err, "query user", "user_id", uid)
}
// checking still goes through stdlib errors.Is / errors.As; unwrap to the root with Cause
if errors.Is(err, sql.ErrNoRows) { ... }
root := errors.Cause(err)
```

> Since pkg v0.12.0, `errors.New/As/Is/Unwrap` provide stdlib-shaped pass-through shims —
> downstream sentinel errors (`var ErrXxx = errors.New(...)`) no longer need a double import,
> and **type identity** can be enforced end to end with the single `pkg/errors`.

## BizError: business code and HTTP code on two tracks

```go
// BizCode is written into the response body; when HTTPCode is 0 it is derived from BizCode via StatusMapper
err := errors.NewBizError(40010, "库存不足")
// explicit dual codes
err := errors.NewBizErrorWithStatus(40010, 409, "库存不足")
// named factories (set both codes): NewNotFoundError / NewBadRequestError / …
err := errors.NewNotFoundError("order not found")
```

- `ValidationError` (from authx/validator validation failure) automatically Unwraps to BizError mapped to 400
- Panics in concurrent tasks are collected by `concurrency/async` into typed `*PanicError{Value, Stack, Task}`
  (from v0.8.0; distinguishable via `errors.As`, carries the stack) — panics go through the same Is/As chain
- Business exceptions from the peer side of a Kitex RPC are converted to a local BizError via [oekit/kitex](https://github.com/oekit/kitex)'s `WithBizErrorBridge()` (timeout→50400/504, no-instance→50300/503, ACL→40301/403)

## Unified exit: middleware.Fail

```go
import mw "github.com/oekit/middleware"

func getOrder(ctx context.Context, c *app.RequestContext) {
    ord, err := svc.Get(ctx, id)
    if err != nil {
        mw.Fail(ctx, c, err) // BizError→corresponding code; crud.ErrNotFound→404; registry.ErrNoInstances→503; fallback 500
        return
    }
    mw.SuccessResp(c, ord)
}
```

The 500 path logs a structured record automatically (`logx.CtxError`, carrying trace_id); error details are not leaked to the client.

> [!WARNING] Warning
> > **Type identity**: BizError recognition via `errors.As/Is` depends on consistent import paths. The entire chain (storage layer → service → handler/middleware) must use the **same** errors package. Mixing `oekit/pkg/errors` with the old `oekit/errors` breaks 404 detection into 500 (the two type families do not recognize each other).

## Rules

- Every error must be handled; discarding with `_` is forbidden
- Wrap with `errors.Wrap` (or `fmt.Errorf("...: %w", err)`) so the chain stays Is/As-able
- Package-level sentinels use `var ErrXxx = errors.New(...)`
- Treat Redis `redis.Nil` as a cache miss, not an error
- Business errors are always BizError; the HTTP layer goes uniformly through `mw.Fail`; handlers must not each write their own response format

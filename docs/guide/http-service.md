---
title: HTTP 服务指南
---

config + gorm + crud + middleware + hertz + nns + bootstrap：从零组一个生产级 HTTP 服务。

## 依赖

```bash
go get github.com/oekit/core github.com/oekit/logx github.com/oekit/registry \
  github.com/oekit/gormx github.com/oekit/middleware github.com/oekit/hertz github.com/oekit/bootstrap
```

## 1. 配置加载

```go
import "github.com/oekit/core/config"

func init() { config.LoadDotEnv(".env") }          // 可选：本地 .env
cfg, err := config.LoadBootstrap[MyConfig]("dev")   // 自动选 etc/config-dev.yaml
_ = config.ApplyEnvOverlay(&cfg)                    // env 优先于配置文件（12-factor，core v0.8.0 起）
token := config.Get("API_TOKEN")                    // 环境变量优先
d := config.ParseDuration(cfg.WorkerInterval, time.Second)
```

> 配置加载已自 `registry/config` 迁至 `core/config`（2026-10-16，core v0.4.0）；
> Nacos 远端配置源适配器仍在 `registry/nacos.NewConfigSource`。
> 多源叠加热更（如「yaml 基线 + Nacos 覆盖」）用 `config.NewOverlaySource(base, override...)`
> 配合 `ConfigWatcher[T]`；`default/env/range/options` struct tag 校验开箱即用。

### 三个加载入口（core v0.11.0 起）

配置从哪来，决定用哪个入口——三者**共享同一条解码线**，因此 tag 校验与
严格模式的诊断**与来源无关**：

```go
// ① etc/ 约定：etc/config.yaml → etc/config-<envFlag>.yaml
cfg, err := config.LoadBootstrap[MyConfig]("dev")

// ② 任意路径：CLI -config 参数、容器内固定挂载位（如 /app/plugins.yaml）
err = config.LoadFile("/app/plugins.yaml", &cfg)

// ③ 字节源：API 下发、模板渲染、测试夹具
err = config.Unmarshal([]byte(raw), &cfg)
```

> ⚠️ `Unmarshal` 是「**yaml 优先于 env**」：env 非零值**不会**覆盖文件值。
> 需要 12-factor（env 优先）在 yaml 填充后调 `config.ApplyEnvOverlay(dst)`。

### 严格模式：未知键拒载（core v0.10.0 起）

默认行为不变（未知键静默忽略）；传 `config.WithStrict()` 后**未知键直接拒载**，
错误同时回答三件事——**在哪一层写错了**（嵌套路径）、**这一层有哪些合法键**、
**你是不是想写别的**（近似拼写建议）：

```go
cfg, err := config.LoadBootstrap[MyConfig]("dev", config.WithStrict())
// parse config file etc/config-dev.yaml: config: 未知配置键 "llm.base_ur"（是否想写 "base_url"？）；该层合法键：api_key, base_url, timeout_ms
```

合法键最多列 12 个（200+ 字段的结构体全列出来是噪音）；`UnknownKeyError`
是导出的类型，`errors.As` 后可取 `Path` / `Legal` / `Near` 自己处理。
错误前缀按入口不同：`LoadBootstrap`/`LoadFile` 带文件路径，`Unmarshal` 只有 `parse config:`。

## 2. 存储层：gormx + crud

```go
import (
    "github.com/oekit/gormx"
    "github.com/oekit/gormx/crud"
    "github.com/oekit/gormx/crud/gormrepo"
)

db, err := gormx.Open(dialector, gormx.WithConnectionPool(10, 100, time.Hour))
// 第二个类型参数 ID 为实体主键类型（gormx v0.6.0 起）：int64 自增 / string 文本主键 / UUID 均可
repo := gormrepo.NewGormRepository[Project, int64](db)
svc := crud.NewBaseService[Project, int64, CreateProjectReq, UpdateProjectReq](repo)
```

> [!TIP] 提示
> > **并发语义**：repo 实现 `TxRepository` 时（GormRepository 已实现），Update 自动走「事务 + FOR UPDATE 行锁读」消除丢更新；afterUpdate 钩子失败整体回滚。
> > gormx v0.17.0 起 `Delete` 也接入同一事务对称（删除失败/钩子失败整体回滚），并新增
> > `SetBeforeUpdateTx`/`SetAfterUpdateTx`/`SetBeforeDeleteTx`/`SetAfterDeleteTx` 事务感知钩子
> > （钩子在事务内执行，失败即回滚）；`gormrepo.BatchCreate` 显式包裹事务——
> > `SkipDefaultTransaction` 开启时也不再部分提交。
> > `IntSoftDelete`（int 软删除列）与唯一索引共存有「死行占用唯一键」陷阱，v0.17.0 起
> > godoc 明示警示并给出 `UniqueAliveIndexSQL` DDL 辅助（活行唯一索引）。
> > 想给 CRUD 叠加缓存读写编排（写后失效/事务提交后失效），在 repo 外包一层 `data/cached`——见《[缓存指南](/guide/caching.html)》。

## 3. HTTP 层：crudh + middleware 栈

```go
import (
    hertzserver "github.com/cloudwego/hertz/pkg/app/server"
    "github.com/oekit/hertz/crudh"
    mw "github.com/oekit/middleware"
)

h := hertzserver.New(hertzserver.WithHostPorts(":8080"))
// 标准栈：TraceID → Recovery → Response → AccessLog（零指标强制）
// Recovery 入栈——引擎无默认 PanicHandler，裸奔会直接断连
for _, m := range mw.DefaultMiddleware(mw.StackConfig{SkipPaths: []string{"/healthz"}}) {
    h.Use(m)
}
// 需要 HTTP 指标时显式拼在栈最前（middleware v0.2.0 起 Prometheus 从默认栈拆出）
pm := mw.NewPrometheusMetrics(mw.PrometheusConfig{ServiceName: "order-service"})
h.Use(pm.Middleware())
crudh.NewHandler(svc).RegisterRoutes(h.Group("/api/v1"), "/projects")
```

常用中间件（同在 oekit/middleware）：

```go
h.Use(mw.RateLimitMiddleware(mw.WithRateLimit(100, 200)))
h.Use(mw.BearerTokenAuth(mw.WithBearerToken(token), mw.WithAuthSkipPaths("/healthz")))
// contrib 桥接：JWT/Sessions/Swagger/CSRF/pprof/Debug/Gzip/ETag/Lark… 见仓库 contrib/ 目录
```

> middleware v0.30.0 起限流中间件的三个硬契约：① `RateFunc` 对**同一个限流 key**
> 必须解析出**稳定配额**（配额变更经换桶热更生效，勿逐请求翻转——否则换桶抖动可在
> 指标里观测到异常）；② `WithRateLimitMaxEntries(n)` 容量护栏——自定义 KeyFunc
> （如按 header API key 分桶）被刷时限流表无上限增长，表满后**未登记 key** 一律 429；
> ③ `RateFunc` 返回非法配额默认 panic（fail-fast），配置源可能偶发坏值时 opt-in
> `RateLimitInvalidRateReject` 改为拒绝该请求。

> **跨协议复用**：同一套 Recovery/AccessLog/元数据透传逻辑有 transport 无关版本
> `mw/chainmw`（基于 `core/chain` + `core/transport`）——Hertz 服务可直接用根包栈，
> Kitex 服务经 `kitex/chainmw.ToKitex` 复用同一实现（panic 上报钩子已做隔离，
> 监控 SDK panic 不影响业务；middleware v0.30.0 起上报钩子还有**时间预算**——
> 缺省 1s，`WithRecoveryReporterBudget` 调整，慢 reporter 超时即放弃并记日志，
> 不拖住请求路径）。凭证路径脱敏：`mw.WithAccessLogRedactPathPrefixes`。

### 适用边界：响应体自管的服务（middleware v0.11.0+）

标准栈面向**响应契约统一、由中间件包装**的服务（handler 用 `SuccessResp`/`ErrorResp`
或返回裸 JSON，`ResponseMiddleware` 统一成 `{code, data, message, trace_id}`）。如果
响应由各 handler 自己构造（与既有 API 对齐、自定义字段名、null 字段整个不出现等），
不要让中间件接管响应——两条路：

```go
// 一键：TraceID → Recovery → AccessLog，响应构造权完全留在 handler
h.Use(mw.DefaultMiddleware(mw.StackConfig{DisableResponseWrap: true})...)

// 手拼：最小安全栈 + 按需挂访问日志
h.Use(mw.MinimalMiddleware()...)
h.Use(mw.AccessLogMiddleware())
```

访问日志要落到自家 `access_log` 表用 `WithAccessLogSink`——同一份记录（与日志同源、
Path 已脱敏）旁路交给你的 DAO，`c` 可读鉴权中间件注入的 userId；sink 出错或 panic
只记 Warn、不影响响应；`SkipPaths` 命中不触发。中间件也可按路由组装配（Hertz
`Use`/`Group` 接受变参，栈切片直接 `...` 展开，组内再叠自家 JWT/ApiKey）：

```go
h.Use(mw.DefaultMiddleware(mw.StackConfig{
    DisableResponseWrap: true,
    SkipPaths:           []string{"/healthz", "/metrics"},
    AccessLogOptions: []mw.AccessLogOption{mw.WithAccessLogSink(
        func(ctx context.Context, c *app.RequestContext, rec mw.AccessRecord) error {
            uid, _ := c.Get("userId")
            return accessLogDAO.Save(ctx, uid, rec) // 落库失败不拖垮请求
        })},
})...)
api := h.Group("/api", mw.DefaultMiddleware(cfg)...)
user := api.Group("/user", auth.Required(svc))
```

无论哪种形态 **Recovery 都是硬性要求**（Hertz 无默认 PanicHandler，缺失则 panic 直接
断连）；`mw.RecoveryMiddleware(mw.WithRecoveryErrorHandler(...))` 可换成自己的 500 响应体。

## 4. 服务注册：nns 一行接入

```go
import (
    "github.com/oekit/nns"
    nacospkg "github.com/oekit/registry/nacos"
    "github.com/oekit/registry"
)

nnsc := nns.New(nacospkg.Bootstrap{ServiceName: "order-service"},
    nns.WithStaticInstance("dep-svc", []registry.Instance{{IP: "10.0.0.1", Port: 9000}}))
_ = nnsc.Init(ctx, "order-service", []string{"dep-svc"})
// mock/本地开发：nns.WithMockMode(true) 全链路无 Nacos 依赖
```

## 5. 生命周期：bootstrap + 就绪门

```go
import (
    "github.com/oekit/bootstrap"
    bootstrapnacos "github.com/oekit/bootstrap/nacos"
    "github.com/oekit/hertz"
)

b, _ := bootstrap.New(
    bootstrap.WithServiceName("order-service"),
    bootstrapnacos.WithNNS(cfg.Nacos, cfg.Port, cfg.DepServices), // 注册发现（按需注入）
)
_ = b.Run(func(app *bootstrap.App) error {
    h := hertzserver.New(...)
    hertz.RunServer(app, "order-service", h,
        hertz.WithOnReady(func(ctx context.Context) { app.Ready() })) // 就绪门
    hertz.AddShutdownHook(h, func(ctx context.Context) error {
        return flushLastBatch(ctx)                 // 关停前刷数据
    })
    nnsc.RunWithLifecycle(app, "order-service", 8080,
        registry.WithWeight(99), registry.WithMetadata(map[string]string{"region": "cn-east"}))
    <-app.Context().Done() // 阻塞直到收到 SIGINT/SIGTERM；userFn 返回 = 主动关机
    return nil
})
```

> [!WARNING] 就绪门契约
> > **bootstrap/nacos v0.3.0 起，NNS 注册延迟到 `app.Ready()` 之后**（修复「注册先于
> > server 监听、反注册后于 server 关闭」双序错误）：`hertz.WithOnReady` 在全部
> > HostPort TCP 探活可建连后才回调（默认超时 5s，`hertz.WithReadyProbeTimeout` 调整；
> > 探活超时按启动失败触发优雅关机）。**userFn 里必须触发 `app.Ready()`**（推荐就用
> > `WithOnReady`），否则服务永远不会进入注册中心。关停序由生命周期保证：
> > nns 反注册 → server.Shutdown。

> [!WARNING] 注意
> > **时间关系**（K8s 必须满足）：client 发现延迟 < preStop 宽限 < server 最大延迟 < `ExitWaitTime`（默认 5s，`server.WithExitWaitTime` 调整）< `terminationGracePeriodSeconds`。有长耗时请求时调大 ExitWaitTime（保持其小于 bootstrap 单资源关闭预算，实际排空上限 = min(两者)）。

## 6. 健康检查 / 指标 / SSE

```go
import (
    "github.com/oekit/bootstrap/healthz"
    hertzmetrics "github.com/oekit/hertz/metrics"
    ekitsse "github.com/oekit/hertz/sse"
)

// K8s liveness/readiness：多 check 并发、总超时、panic 隔离
healthz.RegisterHealthRoutes(h, healthz.WithHealthCheck("db", pingDB))
// Prometheus（oekit/metrics）
h.GET("/metrics", hertzmetrics.MetricsHandler())
// SSE 流式推送（基于 Hertz 官方 protocol/sse）
h.GET("/stream", func(ctx context.Context, c *app.RequestContext) {
    s := ekitsse.NewStream(c)
    defer s.Close()
    _ = s.Send("progress", map[string]any{"percent": 50})
})
```

> 业务级健康门（依赖就绪才算 Ready）可配合 `healthz` 检查通过后再调 `app.Ready()`——
> TCP 探活只保证「端口可建连」，不保证业务健康。

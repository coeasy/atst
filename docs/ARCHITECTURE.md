# atst 架构（ARCHITECTURE）

> 本文只描述**当前代码事实**（v2.1.0，`/v13/` 单一执行内核）。演进历史与变更原因见
> [`CHANGELOG.md`](../CHANGELOG.md) 与 [`migration/v2.md`](migration/v2.md)；早期方案里的
> L1/L2 缓存、UnifiedQuoteAPI 门面、五级降级路由、sources/sinks 层、信封运行时、
> `execution/` DAG 与 `provider/` 路由件均已物理删除，不再是事实。

## 1. 项目定位

通达信（TDX）行情数据通用协议基础设施：协议编解码 → 多源 Provider → 统一查询内核 →
CLI / HTTP / WS / MCP 服务面。同步交付物为 `atst` Python 包，**协议实现 100% 自有**
（洁净室流程，协议事实源于自有抓包与本地文件分析，禁止复制开源代码）。

设计目标：

- **协议全覆盖**：7709 标准 / 7727 扩展市场 / MAC 专属 / F10 资料 / 商品语义，未知命令走
  L2 启发式 + L3 原始透传，**永不丢包**。
- **数据全兼容**：市场 × 品种 × 周期 × 口径差异全部参数化为 `DataProfile`。
- **实时为一等公民**：PushChannel + 增量合并 + 断线补数 + 背压 + 重连。
- **Provider-first 运行时**：公开查询先编译为单 Provider / 单 Channel 的 `QueryPlan`，
  跨 Provider fallback 只能由显式策略层触发。
- **零缓存直达数据源**：每次公开查询都编译为唯一 `QueryPlan` 并直接请求绑定的 Provider；
  不存在结果级缓存、结果级负缓存或请求合并层（web 传输层对失败主机有进程级 TTL 排序，
  只改变尝试顺序、不省掉任何一次数据请求），provenance 始终反映真实直连。
- **Fail-closed Streaming**：canonical stream 采用显式 `StreamState`，worker 半死、启动失败、
  stop 超时与终态重启都不能静默生成第二 worker。

## 2. 唯一主执行链

```
CLI / HTTP(runtime_http) / WS(runtime_ws) / MCP(server/mcp)
        │  （四个服务面全部只翻译，委托 Client，禁止任何执行逻辑）
        ▼
atst.Client / AsyncClient（client/api.py，唯一业务入口，217 capabilities）
        │  QuerySpec（query.py：capability + symbols + provider + currentness …）
        ▼
UnifiedRuntime（runtime/kernel.py，唯一内核，零缓存）
        │  QueryPlanner.compile(spec) → QueryPlan（单 Provider / 单 Channel）
        ▼
DirectProviderExecutor（runtime/executor.py）
        │  DIRECT_BINDINGS[(provider, channel, capability)] → 精确 executor 方法
        ▼
providers/ 注册表（Provider / Channel / Capability 单一事实源）
   ├─ tdx        → protocol/ + client/ + transport/（85 命令、61 解析器、连接池）
   ├─ tencent/sina/eastmoney/baidu/jsl/boc/cninfo/ths/wallstreet → sources/<provider>/（按 Provider 归组）
   ├─ local_vipdoc → reader/（本地 .day/.lc1/.lc5/.dat/gpcw 二进制）
   ├─ iwencai    → sources/ 问答式源
   ├─ builtin    → 内置聚合/常量
   └─ derived    → 显式聚合能力
        │  QueryResult（result.py：data + meta.provenance 溯源）
        ▼
跨 Provider 回退：仅限显式 FallbackPolicy → ProviderOrchestrator（runtime/orchestration.py，
唯一通道），四面入口的 provider= 与 fallback= 互斥（同时给出即 ValidationError）。
流式：StreamSpec / StreamPlanner（stream_contract.py）→ StatefulQuoteStream（streaming/）
```

**核心不变量**（由 `tests/provider_isolation/`、`tests/runtime/`、`tests/streaming/` 锁定）：

- **零缓存**：每次请求直达绑定 Provider，无结果/负/提升缓存，无请求合并。
  `provider_health`（`runtime/autoselect.py`）是进程级 TTL 排序反馈——只记"谁刚
  失败过"并把 auto 候选沉尾，不缓存任何查询结果，进程重启即失忆（P1-4 文档同步）。
- **provider-first**：一个 Plan 永不私选第二 Provider；provenance 校验失败即抛。
- **单内核**：执行只发生在 `UnifiedRuntime → DirectProviderExecutor`。
- **配置面即执行面契约**：`Config` 里每个键都被内核读取并改变行为，配置 → 传输只有
  `atst.transport.pool.pool_settings_from_config` 一个翻译点，无第二读者
  （`tests/runtime/test_kernel_config_wiring.py`、
  `tests/transport/test_pool_settings_from_config_contract.py`）。

## 3. 分层与包职责（含实现细节）

| 层 | 模块 | 状态 / 实现要点 |
|---|---|---|
| 协议层（冻结） | `codec/`（帧/变长数/字符集）、`protocol/`（命令账本 + 三级解析 L1/L2/L3）、`transport/`（池/心跳/测速）、`client/`（`api.py` 唯一业务入口 `Client`/`AsyncClient` + `core.py` 共享纯协议 SSOT + `sync.py`/`async_.py` `TdxClient` + `factory.py` 按市场族造客户端的 `get_client`）、`charset/` | 独立完备。`COMMANDS` 账本 85 条、`PARSERS` 三级解析器 61 个；未知命令走 L3 原始透传。 |
| 数据源层 | `providers/`（`__init__.py` 聚合 + `registry.py` 冻结词汇 + `contract.py` 隔离契约 + 14 个声明模块 `tdx.py`/`local_vipdoc.py`/`tencent.py`/`sina.py`/`eastmoney.py`/`baidu.py`/`jsl.py`/`boc.py`/`iwencai.py`/`cninfo.py`/`ths.py`/`wallstreet.py`/`builtin.py`/`derived.py`）、`sources/`（九个 Provider 子包 `tencent`/`sina`/`eastmoney`/`baidu`/`jsl`/`boc`/`cninfo`/`ths`/`wallstreet` 各承载一家适配器，跨 Provider 的域模块留包根）、`reader/`、`profile/`（DataProfile 复权/周期口径） | 活。`ProviderSpec`/`ChannelSpec` 是 Provider/Channel/Capability 唯一事实源；每 Provider 一个声明模块同时登记 channel→adapter 与 capability→实现绑定；`ChannelSpec.operationally_supports()` 按 `capabilities - unavailable_capabilities` 判「声明了但已下线」。 |
| 契约层（无执行） | `query.py`、`result.py`、`batch.py`、`typed_query.py`、`stream_contract.py`、`errors.py`、`error_envelope.py`、`diagnostics.py`（运行期告警码与「未证实」登记簿）、`providers/`（声明）与 `runtime/`（校验）（capability 目录与调用校验、Provider channel→adapter 绑定表、Provider 隔离契约/守卫/一致性审计） | 活。 |
| 内核层 | `runtime/`（`kernel.py` 唯一内核、`executor.py` 精确绑定执行、`orchestration.py` 显式跨源编排、`autoselect.py` 显式自动选源（`provider="auto"`）的候选排序与运行时健康反馈、`audit.py` 启动三方对账、`bindings.py` 绑定投影、`execute_capability.py`/`execute_channel.py`/`execute_composed.py`/`composed.py` 执行体、`capability_contract.py` 规划期签名校验、`capability_audit.py`/`provider_audit.py`/`provider_guard.py` 一致性与隔离审计、`identity.py`/`provenance.py` 执行身份与溯源守卫、`freshness.py` 当期性证据校验） | 活。`UnifiedRuntime` 是配置面唯一读者；`DIRECT_BINDINGS` 启动时由 `audit_runtime()` 三方对账。 |
| 流式层 | `streaming/`（`base.py` 传输与订阅底座、`engine.py` 引擎、`state.py` 状态格、`stateful.py` `StatefulQuoteStream`/`AsyncStatefulQuoteStream`、`push.py` 推送面） | 活，入参契约在根级 `atst.stream_contract`。`StreamState` 五态：`CREATED`/`RUNNING`/`STOPPING`/`CLOSED`/`FAILED`。 |
| 服务面层 | `cli/`、`server/`（`runtime_http.py` HTTP 面、`runtime_ws.py` JSON-RPC 分派、`runtime_ws_server.py` WS 服务器、`serialization.py` 结果序列化、`wire_fields.py` 三面入参白名单、`server/mcp/` MCP 面）、`output/`（DataFrame/Parquet/DuckDB）、`sink/` | 活，全部 Client-backed。`WS` 控制面：`subscribe`/`unsubscribe`/`list` + `push` 帧（snapshot/tick/error），订阅表**每连接私有**。 |
| 类型化糖衣 | `typed_query.py`（`CapabilityQuery` + Domain Record）、`domain/`（records/symbol/日历） | 全量接通：`Client.typed` / `AsyncClient.typed`，字段名与内核方法签名一一对应。 |
| 基础设施 | `config/`（6 源合并 + 严格校验）、`observability/`（Prometheus 风格指标，零硬依赖）、`feedback/`（错误/用量上报） | 活。 |
| 实验模块 | `labs/trade/`（交易协议模拟器，纯内存模拟，不接入内核；打包排除） | 独立实验面。 |

> 根级白名单 11 项（`__init__.py` / `_version.py` / `batch.py` / `diagnostics.py` /
> `error_envelope.py` / `errors.py` / `query.py` / `result.py` / `stream_contract.py` /
> `typed_query.py` / `__main__.py`）由 `tests/architecture/test_namespace_layout.py` 钉死；
> 新增顶层模块必须同步进 README 结构树与 `__all__` ⇔ `_LAZY`。

## 4. Provider 注册表与跨源编排

`PROVIDERS`（`providers/__init__.py`）是静态、不可变的 Provider / Channel / Capability 单一事实源，
回答「谁能提供某能力、走哪条 Provider 内部 Channel」。Provider 身份是信任边界：选 `tdx` 绝不会
静默执行腾讯/东财/新浪；主机故障转移仍合法地发生在选中的 TDX Provider 内部。本地 vipdoc 数据是
独立 Provider，历史文件永远不能冒充实时 TDX 网络数据。

- **单 Plan 执行**：`QueryPlanner.compile` 产出单 Provider / 单 Channel 的 `QueryPlan`，
  `DirectProviderExecutor` 按 `DIRECT_BINDINGS`（`(provider, channel, capability) → executor 方法`，
  运行时从注册表生成，299 条；专用执行体覆盖 7 项能力（如 `_tdx_quotes`/`_tdx_bars`/`_web_quotes`），
  其余回落 `_migrated_capability`）精确派发。
- **跨源回退**：`FallbackPolicy` + `ProviderOrchestrator` 是**唯一**跨 Provider 容错通道；
  禁止隐式跨 Provider fallback（`DataSourceRouter` 已退化为单 Provider 选择器）。
- **组合能力（`composed`）**：`adjusted_bars` / `daily_enriched` / `sync_daily` 三者的数据由
  内核拼装，不对应任何单一上游。它们在注册表里挂在名义 Provider `derived`（`backend="composed"`，
  由 `providers/ 声明聚合 + runtime/capability_contract.py` 的 `COMPOSED_CAPABILITIES` 派生），因此 **`provider=` 参数的含义与
  其余能力不同**——它指的是"取**未复权原始 K 线**的那条腿"，不是"谁来执行"，`Client.call`
  会把这个值归位到 `options.kwargs` 而不是路由字段。复权事件另由 `event_source` 决定
  （缺省 `eastmoney`，即 `RPT_SHAREBONUS_DET` + `RPT_IPO_ALLOTMENT` 两路按除权日合成；
  `tdx` 走 `0x000F`，其记录布局未由真机 golden 锁定，会被布局闸当场拒成 E1010）。
- **聚合 Provider 边界（P1-4）**：`builtin`（内置聚合/常量）与 `derived`（显式聚合能力）
  的结果不是单一上游直出——真实出数源经 `Provenance.upstream` 披露（如 `provider=derived`
  的某条腿实际由 eastmoney 出数，则 `upstream="eastmoney"`）。`provider=` 是路由事实，
  `upstream=` 是量纲/口径事实；wire 面在无聚合转手时不下发该键（`atst/result.py`、
  `server/serialization.py`）。
- **当期性**：`currentness` 由 `runtime/freshness.py` 校验，不是只声明无人读的字段。

## 5. 双异步分层（长期维护）

异步面有**两层**，服务不同需求，二者都受支持、都长期维护：

| 层 | 入口 | 定位 | 生命周期 |
|---|---|---|---|
| 业务查询 | `atst.AsyncClient` | 同步内核的 `asyncio.to_thread` 包装，与 `Client` 同一套 Provider/能力契约 | 由调用方持有，`close()` 释放 |
| 协议访问 | `client/async_.py::AsyncTdxClient` + `transport/async_.py::AsyncConnectionPool` | 真异步 TDX 协议栈（长连接、并发请求、原生 asyncio 取消/超时） | 由调用方持有，`close()` 收口连接池 |

边界（不要跨层混用）：

- 需要"统一 Provider 查询"（quotes/bars/复权/财务/服务面）时用 `AsyncClient`；
- 需要"直接对 TDX 主站发命令、自己解析帧"时用 `AsyncTdxClient`；
- 不要用 `AsyncTdxClient` 绕开统一内核的业务查询，也不要让两层共享同一份
  连接池或事件循环生命周期。

`AsyncTdxClient` / `AsyncConnectionPool` **不再处于废弃周期**：2026-11-28 裁决撤销
"计划物理移除"，构造时不再发 `DeprecationWarning`。同步/异步奇偶由
`tests/client/test_sync_async_surface_contract.py`（方法集与签名逐字镜像）与
`tests/transport/test_async_*.py`（序号不变量、关闭原子性、截止时间、断线重连）
钉住。

## 5.1 流式订阅

`StreamSpec`/`StreamPlanner` 把订阅请求编译为单 Provider 的流式计划，`StatefulQuoteStream` 维护
显式 `StreamState` 状态机（`CREATED → RUNNING → STOPPING → CLOSED`，异常走 `FAILED`）。
推送协议为 `push` 帧三类：`snapshot`（首帧全量）/ `tick`（增量）/ `error`；订阅表每连接私有，
`bind_connection` 用 `get_running_loop()` 绑定事件循环，断开即清空本连接订阅。

Fail-closed 要点（`tests/streaming/` 锁）：worker 半死、启动失败、stop 超时、终态重启都不能
静默生成第二 worker；`stop()` 必须排空在途数据后再原样抛回取消。

## 6. 服务面（只翻译，不执行）

| 服务面 | 入口 | 实现要点 |
|---|---|---|
| CLI | `cli/`（40 叶子命令） | 只翻译为 `Client` 调用；`build_parser()` 是四面共用的参数契约。 |
| HTTP | `server/runtime_http.py`（`/v13/`，12 路由） | `create_runtime_app()` 绑定 `Client`；`wire_fields.py` 三面（CLI/HTTP/WS）入参白名单。 |
| WS | `server/runtime_ws.py` + `runtime_ws_server.py` | `RuntimeJsonRpcHandler` 绑定 `Client`（非 raw runtime），内部读 `client.runtime.planner`；方法 `subscribe`/`unsubscribe`/`list`/`push`。 |
| MCP | `server/mcp/`（10 工具） | stdio MCP 面，同样只翻译为 `Client.call(<capability>, …)`。 |

四面入口都经 `Client.call(<capability>, …)` / `Client.typed` 这一个业务入口；
没有第二层门面（`UnifiedQuoteAPI` 已物理删除，不再是接口）。

## 7. 配置（6 段 / 6 源合并）

`atst.config.schema.Config` 由 6 段组成：`core` / `hosts` / `rate_limit` / `routing` / `web` /
`security`（均为 dataclass，loader 对未知段 fail-closed；`cache`/`output`/`profile`/`sources`/
`observability`/`compatibility` 七段已删除）。其中 `routing` 只服务 `provider="auto"` 的
候选排序（`auto_providers` 偏好 + `auto_health_ttl` 健康反馈窗口），由
`UnifiedRuntime` 传给 `QueryPlanner`。`Client()` 缺省经 `atst.config.get_config()` 取
**6 源合并**的进程级惰性单例（env / file / …，显式构造参数仍优先），`UnifiedRuntime` 是配置面
唯一读者；配置 → 传输只有 `transport/pool.pool_settings_from_config` 一个翻译点。取舍与键全集见
[docs/configuration.md](configuration.md)。

## 8. 契约与真相源

| 事实 | 唯一真相源 |
|---|---|
| Provider / Channel / Capability | `atst/providers/__init__.py`（`PROVIDERS` 注册表） |
| 可执行绑定 | `runtime/executor.py`（`DIRECT_BINDINGS`，启动时 `audit_runtime()` 三方对账） |
| capability 语义 / 参数校验 | `query.py`（`QuerySpec`）+ `providers/ 声明聚合 + runtime/capability_contract.py`（`validate_call`） |
| 协议命令账本 | `protocol/` YAML 规范 + golden_audit（L1 解析器全部手写；`tools/codegen.py` 仅生成 stub 骨架供人工落地，不是 spec→L2 自动路径，与「协议全覆盖」叙事无关——P2-8） |
| 公开导出面 | `atst/__init__.py::__all__`（懒加载 `_LAZY`） |
| 配置结构 | `atst.config.schema`（6 段，全部由内核读取；用户面 `docs/configuration.md`） |
| 配置 → 传输层参数 | `atst.transport.pool.pool_settings_from_config`（唯一翻译点） |

## 9. 门禁与防回潮

- **投影型文档生成制**（`scripts/gen_docs.py` + `tests/architecture/test_generated_docs.py`）：
  Web 源登记表、capability × provider 矩阵、四张服务面、命令账本的数字与成员一律由运行时
  现读现生成到 `docs/generated/`；守卫只判「生成物 == 重新生成的结果」（`make docs-check`）。
- **单内核守卫**（`tests/architecture/test_single_kernel_guards.py`）：已删模块/符号不可再现、
  `atst.runtime.__all__` 仅内核、runtime 不再引用已删分层、`Client` 执行面类型为 `DirectProviderExecutor`。
- **命名空间守卫**（`tests/architecture/test_namespace_layout.py`）：根级白名单 11 项、旧模块路径不可导入。
- **本地门禁**：`pytest`（全量离线）+ `ruff check` + `mypy atst/`（CI 参数，0 项）+ 覆盖率
  （阈值单一事实源 `pyproject.toml [tool.coverage.report] fail_under`）。

## 10. 开发环境（重要）

- 本机裸 `python` 是坏掉的 WindowsApps stub（`python -c` 静默返回，什么都不执行）。
- 仓库里的 `.venv` 由 uv 创建，它**不是**一个自足的入口面：`Scripts/` 里只有 `pythonw.exe`
  （没有 `python.exe`），`pytest.exe`/`mypy.exe` 两个 trampoline 脚本在 Windows 上以
  「uv trampoline failed to canonicalize script path」失败，`ruff.exe` 正常。
- 可用路线只有两条：`uv run …`（PATH 加 `~/.local/bin`），或直接调用 uv 管理的解释器跑
  `python -m pytest` / `python -m mypy`，并把 `.venv/Lib/site-packages` 与仓库根一起放进 `PYTHONPATH`。
- 跑全量测试必须设 `CODEBUDDY_SAFE_DELETE_ENABLED=0` 并把 `--basetemp` 指到 OS 临时目录，
  否则 turn 内累积删除会撞 safe-delete 批量护栏被 `SystemExit` 误判为测试失败。

# atst 项目独立审计报告（2026-11-28）

> 审计口径：用户指定「完全从零重审」——不采信 `docs/REFACTOR_PLAN.md`、`docs/arch-review/`
> 及历史记忆中的旧结论，全部判断来自当前源码、测试、公开文档，以及 2026-11-28 的
> 真机复测。证据文件：`labs/live_reaudit_20261128.py`、`reports/live_reaudit_2026-11-28.json`。
> 审计对象：`atst 2.2.0`（`atst/_version.py`），工作区 `P:/github_public/tstdx`。
> 真机日期为周六（非交易日）：盘中专属断言按设计跳过，日线/快照类断言有效。

## 0. 结论速览

| 问题 | 结论 |
|---|---|
| 核心功能是否全部实现？ | **否**。核心 7 能力 + 复权 + 周边服务面代码完整且真机可用；但发现面把一批「必抛错」能力标为 alive，另有若干能力只有声明/实验性实现。 |
| 主体链路是否全部贯通？ | **主干贯通、支链不全**。quotes / bars / batch / snapshot / minute / trades / finance / security_count / capital_changes / adjusted_bars 已真机验证；复权链的内层溯源丢失、composed 旁路、Web 源静默换源、部分协议族无真样本，属于「能出数但契约不严密」。 |
| 最严重的工程缺陷 | FLOAT32 日线写回必抛 `struct.error`；未验证协议族以 0.9 置信度呈现；`security_list` / goods / ex / mac 能力宣称可用但实际 fail-fast。 |
| 是否建议 v2.3 breaking 重构？ | **是**，但 breaking 只针对「本来就走不通的公开面」和「已废弃的 legacy async 栈」；主干链路应以坐实契约为主，不推翻重写。详见 `docs/REFACTOR_PLAN_V2.3.md`。 |

---

## 1. 主要功能盘点（现算，非沿用旧文档）

### 1.1 数据查询核心

| 功能组 | 入口 | 实现位置 | 真机状态（2026-11-28） |
|---|---|---|---|
| 顶层快捷函数 | `atst.quote/history/quotes/minute/trades` | `atst/__init__.py:77-133,171-224` → `atst/client/quick.py:76-179` | 复用进程级 Client，随 Client 链路验证 |
| Client 核心 7 能力 | `Client.quotes/bars/snapshot/minute/trades/security_count/security_list` | `atst/client/api.py:53-63,446-734` | 除 `security_list` 外全部真机出数（见 §4） |
| 批量 | `Client.quotes_batch` | `atst/client/api.py:474-558`、`atst/batch.py:33-41` | 4 标的批量全部 ok；四态语义 `ok/failed/missing/not_attempted` |
| 泛型调用 | `Client.call/execute/typed` | `atst/client/api.py:233-428` | `call("security_count")` 真机通过；typed 契约 64 项 |
| 复权 | `Client.adjusted_bars`、`bars(adjust=...)`、`capital_changes` | `atst/client/api.py:565-790`、`atst/domain/adjust.py:373` | qfq/hfq 各 5 根出数；Web 服务端 fqt 与自算两条路径并存 |
| 能力发现 | `Client.capabilities/capability_statuses` | `atst/providers/discovery.py:227-291` | 发现面 217 项；状态面存在自相矛盾（见 §3 P0-2） |

### 1.2 数据源与 Provider

- 14 个 Provider：TDX + 本地 vipdoc + 10 个 Web 源（腾讯、新浪、东财、百度、集思录、中行、i问财、巨潮、同花顺、华尔街见闻）+ builtin/derived，声明层在 `atst/providers/__init__.py:80-108`；迁移能力目录 212 项，合并后公开发现面 217 项。
- canonical 路由：`source='web'` 被拒绝（`atst/providers/registry.py:288-306`），缺省 TDX；港美股/北交的 quotes 与 bars 缺省转 Web（`atst/providers/registry.py`、`atst/query/spec.py:290`）。
- 量纲单源：`atst/sources/_scale.py:38-62`；会话/cookie 注入与 E7000/7010/7020/7030 错误族在 `atst/sources/_base_core.py:88-95,269-277`、`atst/errors.py:424-464`。
- derived/builtin 合计 120 余项代理 sina session（`atst/providers/derived.py:25-156`），出数源经 `Provenance.upstream` 披露，缺省 sina（`atst/runtime/execute_capability.py:45-58`）。

### 1.3 协议与本地数据

- 命令账本 85 条（`atst/protocol/commands.py:95-313`）：5 条 L1、9 条 `verified=True`、11 条 offline、3 条 degraded；解析器 61 个；分派严格 L1→L2→L3（fatal 不降级），见 `atst/protocol/registry.py:356-478`。
- 帧构造/解压由 `FrameSpec` 驱动（`atst/codec/framing.py:98-133`），握手三帧来自 spec + 捕获 seq；read 侧精确长度 + wall-clock deadline + seq 校验与断线重建（`atst/transport/base.py:332-391,527-533`），连接池带代际租约/心跳/主机热切（`atst/transport/pool.py:203-204,421-436,765-828,1043-1110`）。
- 本地数据 reader：`atst/reader/formats.py` 处理 `.day/.lc1/.lc5/block/*.dat/gpcw`；`atst/reader/tdx_config.py` 解析板块/行业 cfg；`atst/reader/profile.py:694` 低于 0.5 置信度 fail-closed。

### 1.4 外围服务面

- HTTP 12 路由（`atst/server/runtime_http.py:106-323`）、WS 13 方法（`atst/server/runtime_ws.py:226-243`）、MCP 10 工具（`atst/server/mcp/_tools_spec.py:53-235`）、CLI 33 命令（`atst/cli/parser.py:98-514`）。
- 流式：重连预算 30（`atst/streaming/stateful.py:31`），同步 stop 用 2s join + `_hard_stop`（`atst/streaming/base.py:454-477`），异步 30s shield deadline（同文件 `:690-739`）；WS 等价订阅共享轮询、按连接 fan-out（`atst/server/runtime_ws.py:81-104,617-703`）。
- 输出/落地：DataFrame / Parquet / CSV / DuckDB（`atst/output/__init__.py:74-437`）、vipdoc `.day` 增量写回（`atst/sink/local_day.py:98-340`）。

### 1.5 工程体系

- 344 个 `test_*.py`；离线全量 88.08% line（本地复测）；`pyproject.toml:106-112` 声明 unit/integration/golden/slow/network 标记，PR 门禁排除 network。
- Golden 样本 568 份：98 份真机自采、470 份合成；L1 闸只要求每条 verified 命令至少 1 份 real（`atst/tools/golden_audit.py:387-396`）。
- CI 13 作业（`ci.yml`）+ 发布链 27 作业（`wheels.yml`），前者在同一次 pytest 中生成 `coverage.xml`（`:81-90`），后者含字节级复现、15 格安装矩阵、OIDC。

---

## 2. 架构与实现细节

### 2.1 主链路分层

```
用户面（top-level / Client / CLI / HTTP / WS / MCP）
        │  QuerySpec.build / parse_query_call
        ▼
查询层（atst/query/spec.py,planning.py）—— 整数后闸、options 白名单、channel/provider 校验
        ▼
内核层（atst/runtime/kernel.py,executor.py,orchestration.py,composed.py）
        │  DIRECT_BINDINGS / MIGRATED_BINDINGS（atst/runtime/bindings.py:29-76）
        ▼
能力/Provider 层（atst/runtime/execute_capability.py,atst/providers/*）
        ▼
出数层：TDX 7709 协议栈（transport→protocol→codec） / 本地 vipdoc / 10 家 Web 适配器
        ▼
结果层（atst/result.py, domain/records.py）：QueryResult + ResultMeta + Provenance
```

- **quotes 主链**：`api.py:446` → `build` → `execute` → `kernel.py:107` → `planning.py:292` → `executor.py:235` → `bindings.py:42` → `execute_channel.py:16` → `sync.py:376` → `_t_quotes`(0x0530) → `core.py:278` → `executor.py:279/309`（空结果严格闸）→ `result.py:323`。全败抛异常，部分失败 `QUOTES_PARTIAL_FAILURE`（`execute_channel.py:33-36`）。
- **bars 主链**：`api.py:565-623` → 同一内核；`adjustment` 非空时 tdx 直连 E1010 fail-fast（`execute_channel.py:45-53`），Web 源把 `adjust` 映射成 `fqt`（`atst/sources/eastmoney/adapters.py:263`）；`_t_bars` 负责分页/截断（`atst/client/_templates_standard.py:88,162`）。
- **adjusted_bars**：`api.py:772-790` → `api.py:370-408` → `kernel.py:258` → `execute_capability.py:61` → `composed.py:128` 原始 bars → `:92` 事件 → `:102` 窗口延伸 → `:114` `AdjustEngine.apply`（`atst/domain/adjust.py:373`）。
- **批量**：auto 在 `api.py:525-558` 逐只走完整候选链；非 auto 在 `kernel.py:141` 并发 fan-out。`not_attempted` 只进 items、不进 requested（`kernel.py:204-210`）。

### 2.2 关键不变量（代码确实在守）

1. **fail-closed**：offline/experimental 命令发包前拦截（`core.py:366-416`），低置信度档案拒绝（`reader/profile.py:694`），空结果在严格模式升级为失败（`executor.py:309`），复权缺前收事件给告警而非伪造权威值（`domain/adjust.py:384` 实测告警）。
2. **禁止跨 Provider 静默 fallback**（`providers/registry.py:14-16`）；显式 fallback 才写 `provenance.fallback`（`runtime/orchestration.py:136-147`）。
3. **身份一致性**：`ResultMeta.from_plan` 结果身份校验（`:124-152`）+ 内核二次校验（`kernel.py:122`）。
4. **发布身份**：版本单一源 `atst/_version.py`，tag 触发构建，`docs/releases/vX.md` 是硬门禁；发布正文来自该文件（已在本轮之前修复 CI checkout 缺失）。

---

## 3. 不合理之处 / 问题清单

> 严重度：P0 = 正确性/契约欺骗（应进 v2.3 必修）；P1 = 高风险或可观测性缺口；P2 = 卫生/文档。
> 每条都标注证据与亲自核验结果。

### P0（必修）

1. **FLOAT32 本地日线写回必崩**：`atst/sink/local_day.py:253-255` 为 FLOAT32 档案赋 float，`:268` 却一律用 `<IIIIIfII`（价格 uint32）打包，实测 `struct.error: required argument is not an integer`。内置 DAY 档案目前都是 uint32（`atst/reader/profile.py:295,308,335`；`:321` 的 FLOAT32 是分钟档案且因时间编码先被拒绝），所以只有自定义「YYYYMMDD + FLOAT32」档案会踩中——但这是一条宣称支持、实际必炸的分支。**已亲自复现。**
2. **发现面与实现自相矛盾**：`atst/providers/tdx.py:64-71` 把 goods/ex/mac 标为 `live=True`，`atst/providers/discovery.py:209` 对未迁移能力一律 `status="alive"`；但 `atst/client/core.py:396-416` 对这些方法一律 E9010、`Client.security_list` 的 docstring 明写「总是抛 CommandOffline」（`api.py:714-734`）。用户看到 217 项「可用能力」中有一批实际走不通。**已核验代码。**
3. **未验证语义以高置信度呈现**：`atst/protocol/registry.py:269` 让所有 L2 拿 `confidence=0.9`，`:79-80` 随即 `ok=True`；85 命令中只有 5 条 L1、9 条 verified，49 条 L2 解析器无 golden。`0x000F` 资本变动的块头回声不符只告警却仍返回脏数据（`_std7709_bars.py:33-61,438-440`）——本轮真机 `capital_changes` 拿到 45 行，正是这类 L2。**已核验。**
4. **复权链绕开内核且丢失内层上下文**：`atst/runtime/composed.py:175-176` 在 `event_source="tdx"` 时直接用 executor 的私有 client 调 `capital_changes`，不经 `execute_subquery`（`executor.py:221-233`），无健康记账/预算继承/溯源；`composed.py:94,130`、`execute_composed.py:238` 只取内层 `.data` 丢 `.meta`，内层告警随内层 sink 丢失。**已核验代码。**
5. **显式 source 被静默改写**：`atst/sources/_session_market.py:432` 当 `source='sina'` 且 `adjust != ''` 时直接选 eastmoney 绑定。用户显式点名 sina、结果 `provenance` 与出数源不符，与「禁静默换源」不变量冲突。**已核验代码。**
6. **fundgz 下线信号不可达**：`atst/sources/adapters_fund.py:208-213` 用响应体文本判下线，但真实 HTTP 404 会先被基类抛成可重试 E7000（`_base_core.py:269-277`）；罐头只覆盖 200+HTML（`tests/sources/test_fund.py:119-124`）。**代码路径核验；外部站点本次未单独复测。**

### P1（高风险）

7. **auto 语义分叉**：`_CORE_METHOD_BINDINGS`（`api.py:53-63`）把 minute/trades/security_count/security_list/snapshot 直转 runtime，不经 `_execute_auto`；同一 `auto` 在 quotes/bars/batch 走跨源编排（`orchestration.py:196`），此处只有静态一跳（planning.py:157），无跨源告警。
8. **协议证据面薄**：0x0530 五档 bid/ask 从未解码（`_std7709_quote.py:400-402`，本轮真机所有 tdx 报价 bid/ask 均为空，印证）；0x052D 指数位 golden 零样本（`0x052D_SECURITY_BARS.yaml:265-270`），错位时首行仍可能「看起来对」；7727/GOODS/MAC 族仅合成载荷自证（`tests/protocol/test_7727_goods_mac_coverage.py:1-13`）；sniffer 落盘默认关闭（`generic.py:320-330`）。
9. **真机链未进 PR 门禁**：核心链真发 7709 的探针只在定时 `live-smoke.yml:12-16`，不在 `ci.yml:54-93`；Golden 83% 为合成，L1 仅要求 ≥1 real（`golden_audit.py:387-396`）。本轮真机全绿只能证明「此时此地可用」，不能替代持续门禁。
10. **外围面离线测试几乎全靠假客户端**：CLI 33 命令用 `FakeClient`（`tests/unit/test_cli_runtime_handlers.py:64-125,620-664`），WS 流用 `_FakeAsyncClient`（`tests/server/test_runtime_ws_streaming.py:73-97`）。证明接线，不证明真 Provider 可用。
11. **WS 运维风险**：端口固定 8765 且无鉴权/TLS，`--port` 只影响 HTTP（`atst/cli/cmds_hosts.py:359`）；多连接共享一个 Client/UnifiedRuntime 的隔离性未验证（`runtime/kernel.py:44` 无线程安全声明）；慢客户端丢帧（`runtime_ws.py:908-909`）。
12. **`.day` 追加非原子**：`atst/sink/local_day.py:220-221` 崩溃可能留下半条记录，reader 会拒绝整个文件（`reader/formats.py:247-248`）。
13. **Web 源数据质量缺口**：腾讯 K 线 qfq 的 amount 全 0（本轮真机告警 `web_tencent_amount_all_zero`）；北交 `bj833171` 报价 OHLC/量全 0 但状态 ok；fundgz / 百度资金流下线、jsl/iwencai 需外部 cookie 属外部不可控（`sources/sources.py:471` 等）。

### P2（卫生/文档）

14. `docs/api/README.md:124` 称 MCP 9 工具，代码实为 10（`_tools_spec.py:53-235`）——**已核验**。
15. derived/builtin 120 余项代理 sina，健康度与真实端点脱钩但量纲靠 source 声明（`providers/__init__.py:100-108`）：设计取舍，需要文档显式披露。
16. `tests/client/test_request_chain_health.py:52-56` 的回放 fixture 取「最新」样本目录，新增采集会静默换输入，回放判据不稳定。

### 明确撤回的两条初判（避免过度指控）

- 「CI 覆盖率地板闸空转」**不成立**：`ci.yml:81-90` 在同一次 pytest 生成 `coverage.xml`，地板回归判据能看到它；只有单独跑该测试文件时才 skip。
- 「内置 DAY 档案都是 uint32 所以 FLOAT32 写回不可达」**不精确**：内置的 FLOAT32 档案是分钟级、被时间编码先挡住；自定义 YYYYMMDD+FLOAT32 档案仍会踩中，缺陷成立但触发面比初判窄。

---

## 4. 核心功能完整性判定

| 判定 | 项目 | 依据 |
|---|---|---|
| ✅ 可用且真机验证 | `quotes`（沪深 tdx / 港美北 tencent）、`bars`（沪深 tdx / 港美北 eastmoney / 分钟 tdx）、`quotes_batch`、`snapshot`、`finance`、`security_count`、`minute`、`trades`、`capital_changes`、`adjusted_bars` qfq/hfq、`bars(adjust=, provider=tencent)`、`call()`、能力发现 217 项 | 本轮探针 30+ 项逐条记录于 `reports/live_reaudit_2026-11-28.json`；`pytest -m network`：22 passed / 3 skipped（周六盘中断言按设计跳过） |
| ✅ 本地数据可用 | 官方客户端 `tdxbk.cfg` 58 条、`tdxhy.cfg` 5670 条、`sh600519.day` 解码（末根 2026-11-25 close 1474.84） | 同上探针 |
| ✅ 协议直连可用 | 主机池前 8 台 2s 探测全通；`TdxClient` 直连 quotes/bars/security_count 出数 | 同上探针 |
| ⚠️ 代码完整但契约不严 | 复权（`event_source=tdx` 旁路；窗口外事件红利被忽略并告警）、Web qfq 成交额为 0、北交报价 OHLC 为 0、`f10(  filename='')` 必须显式传参 | 探针告警 + 源码 |
| ❌ 声明存在但走不通 | `security_list`（offline）、goods/ex/mac 五方法（experimental E9010）、CLI `blocks`/`goods` 死链、fundgz 估值（下线信号不可达）、港美股 `all_market`（未实装即报错，`_session_market.py:265`）、巨潮北交公告恒 0（`cninfo/adapters.py:20`） | 源码核验 |
| ❓ 证据不足 | 0x052D 指数 bars、五档盘口、7727/GOODS/MAC 协议族、gpcw 文件头、OTLP↔proto3 映射 | golden 无样本 / 无真机样本 |

---

## 5. 主体链路贯通性判定

**贯通（端到端有真实出数）**：
`Client.quotes / bars / quotes_batch / snapshot / minute / trades / finance / security_count / capital_changes / adjusted_bars` → QuerySpec → 内核 → Provider → 结果封送，全部在本轮真机拿到非空数据；港美北路由、显式 provider 切换、能力泛型调用也通过。

**部分贯通（能出数但语义有洞）**：
- 复权链：`derived` 能出 qfq/hfq，但内层 meta/告警丢失、`event_source=tdx` 绕过内核；窗口外现金红利按近似因子处理（真机告警已捕获）。
- Web 服务端复权：腾讯可用但 amount 全 0；东财 push2 本轮直连可用（此前某时段 WAF 断连属外部波动）。
- 外围面：HTTP/WS/MCP/CLI 的**接线**测试全绿，真实 Provider 端到端只有 CLI/WS 的部分 fake 覆盖。

**未贯通 / 断链**：
- 发现面标为 alive 的 offline/experimental 能力（§3 P0-2）。
- `fundgz` 下线判定、`all_market`、北交公告。
- 0x052D 指数位与 7727 族的解析正确性没有真机证据；五档盘口声明但未解析。

---

## 6. 证据索引

- 本轮真机原始记录：`reports/live_reaudit_2026-11-28.json`（逐项 ok/错误/耗时/响应摘要）。
- 可复跑探针：`labs/live_reaudit_20261128.py`（Client 面、显式 provider、复权、能力调用、主机池、TdxClient 直连、本地官方客户端文件）。
- 标记网络测试：`tests/live/*`、`tests/sources/*`；本轮 `pytest -m network` 结果 22 passed / 3 skipped / rc=0。
- 审计依据的源码位置已在各条目中以 `file:line` 给出；所有断言均以当前工作区源码为准。

> 本报告刻意不复用旧审计的结论；若旧文档与新证据冲突，以本报告及上面的原始证据为准。

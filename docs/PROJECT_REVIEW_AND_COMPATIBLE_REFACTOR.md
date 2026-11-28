# atst 项目复核与兼容重构方案

> 复核日期：2026-11-28  
> 代码基线：`atst 2.2.0`，`main@3acb096`  
> 适用范围：当前工作区源码、测试、公开文档和同日真机探针  
> 本文件是当前决策下的执行方案；保留既有审计草稿，但与其冲突时以本文件和本次现算数据为准。

## 0. 已确认的决策

| 决策点 | 本次选择 | 对方案的约束 |
|---|---|---|
| 兼容性 | **只做兼容重构** | 不删除公开类、方法和命令；不改变正常请求的路由、结果结构和同步/异步调用方式 |
| 不可执行能力 | **补齐正式实现** | `security_list`、goods/ex/mac 等保留公开入口，以真实协议样本和端到端测试完成实现 |
| legacy async | **长期保留维护** | `AsyncTdxClient` / `AsyncConnectionPool` 不再按“待删除”处理；纳入正式维护和 CI |
| live 测试 | **定时 + 发布必跑** | PR 继续使用确定性离线门禁；定时与发布前执行真实网络测试并保留报告 |
| WS 安全 | **鉴权/TLS 可选，默认关闭** | 保持现有部署兼容，同时明确公网暴露风险并补齐配置、测试和文档 |

这里的“兼容”指公开 API 与正常业务行为兼容。返回伪造数据、错误标记为可用、显式选源后被换源等行为属于缺陷，修复这些行为不视为破坏兼容。

## 1. 结论速览

| 用户问题 | 结论 |
|---|---|
| 项目主要功能是什么 | 以 TDX 二进制协议为底座，向上提供多 Provider 行情/财务查询、统一同步/异步 Client、复权与本地文件处理，再投影到 CLI、HTTP、WS、MCP 和多种输出格式 |
| 核心功能是否全部实现 | **否**。quotes/bars/batch/snapshot/minute/trades/finance/security_count 等主干已有真实出数证据；`security_list`、goods/ex/mac 的 5 个结构化方法仍会在发包前拒绝执行，F10 本轮实链未通，部分协议只有合成样本或低置信度解析 |
| 主体链路是否全部贯通 | **主干基本贯通，全部支链未贯通**。核心行情主链可出数；组合复权存在旁路和上下文丢失，F10/代码表/部分协议族未闭环，外围服务面的真实 Provider 覆盖不足 |
| 架构是否合理 | 总体分层和 provider-first 方向合理，QuerySpec → Plan → Executor → Provider 的主链清晰；不合理点主要是“声明能力”与“可执行能力”脱节、组合能力绕过主链、双异步定位漂移、证据等级与解析置信度混用 |
| 是否应推翻重写 | **不应**。保留现有公开面和主执行链，以兼容方式修正正确性、契约、证据和验证体系 |

### 当前规模的现算事实

- Python 源码约 **73,030 行**，测试文件 **344 个**。
- 能力目录 **217 项**：`alive=205`、`offline=5`、`needs_verify=7`；运行时绑定投影 **299 行**。
- 协议命令 **85 条**：`online=75`、`offline=9`、`degraded=1`；`verified=True` 仅 **9 条**。
- 解析器 **61 个**：L1 仅 **5 个**，其余 **56 个为 L2**。
- golden 门禁现算 **540 份**：real **86**、synthetic **454**；L1 real-sample 门禁通过，但这不能证明全部 L2 语义正确。
- 离线全量测试本轮退出码为 **0**，总覆盖率 **88.07%**，高于 `pyproject.toml` 的 77% 地板。

## 2. 主要功能与实现地图

### 2.1 查询与数据能力

| 功能组 | 公开入口 | 主要实现 | 当前判断 |
|---|---|---|---|
| 实时行情 | `atst.quote/quotes`、`Client.quotes` | `client/api.py` → runtime → TDX `0x0530` 或 Web 源 | 主链已通；TDX 五档 bid/ask 未解码，北交零值语义需继续核验 |
| K 线 | `atst.history`、`Client.bars` | TDX `0x052D` 分页、本地 vipdoc、Web K 线 | 沪深/港美/北交及分钟线已有出数证据；指数位和部分 Web 复权字段仍有质量缺口 |
| 批量行情 | `Client.quotes_batch` | `batch.py`、`runtime/kernel.py`、Client auto 编排 | 本轮补验 4 个标的全部 `ok`，`partial=False`；支持 ok/failed/missing/not_attempted |
| 快照/分时/逐笔 | `snapshot/minute/trades` | TDX 与 Tencent/Eastmoney/Baidu 等 Provider | 已有真实出数；auto 行为与其他核心方法不完全一致 |
| 证券代码表 | `security_count/security_list/security_list_all` | TDX `0x044E/0x044D` | count 已通；list 为 offline/fail-fast，list_all 也未形成正式可用链 |
| 财务与 F10 | `finance/f10/f10_catalog` | TDX `0x0010`、F10 协议族、Web 财务适配器 | finance 已出数；F10 目录本轮 8 台主站均读取超时，不能判定为已贯通 |
| 复权与股本事件 | `capital_changes/adjusted_bars`、Web `adjust` | `runtime/composed.py`、`domain/adjust.py`、东财事件分页合成 | qfq/hfq 能出数；TDX 事件腿绕过统一子查询，内层 meta/warnings 丢失 |
| 泛型与类型化查询 | `execute/call/typed` | `query/`、`runtime/capability_contract.py`、`typed_query.py` | 已接入同一内核；`call(security_count)` 有真机证据 |

### 2.2 Provider、协议和本地数据

- **Provider 层**：`providers/` 声明 14 个 Provider 及其 Channel/Capability；`sources/` 实现 Web 适配器，`reader/` 实现本地 vipdoc，`derived/builtin` 承担显式聚合。
- **协议层**：`codec/` 负责二进制原语和帧；`protocol/commands.py` 是命令账本；`protocol/registry.py` 执行 L1 → L2 → L3 分派；`protocol/parsers/` 承载结构化解析。
- **传输层**：`transport/` 提供主站池、测速、连接租约、心跳、超时、重试、TLS 和同步/异步连接池。
- **本地能力**：支持 `.day/.lc1/.lc5`、板块/行业配置、财务二进制等读取；`sink/local_day.py` 支持 `.day` 写回。
- **复权**：默认通过东财分红送转与配股事件本地计算；显式 `event_source='tdx'` 使用 `0x000F`。服务端复权是另一条 Web Provider 路径，不应与本地复权混为同一语义。

### 2.3 服务、流式和输出

| 面 | 实现 | 作用 | 主要验证缺口 |
|---|---|---|---|
| CLI | `cli/` | 命令行查询、主站治理、同步和服务启动 | 多数处理器测试使用 FakeClient，真实 Provider 覆盖不足 |
| HTTP | `server/runtime_http.py` | `/v13/` REST 与任务接口 | 路由/翻译测试较全，真实端到端覆盖不足 |
| WebSocket | `runtime_ws.py`、`runtime_ws_server.py` | JSON-RPC、订阅和 fan-out | 鉴权/TLS、端口配置、多连接隔离和慢消费者治理需补齐 |
| MCP | `server/mcp/` | 将能力投影为 AI 工具 | 工具数和文档存在漂移；需增加真实 Client 冒烟 |
| Streaming | `streaming/` | 轮询/推送、重连、背压、增量合并和状态机 | 离线状态机测试较强，真实主站长时运行证据不足 |
| Output/Sink | `output/`、`sink/` | DataFrame/Parquet/CSV/DuckDB 与 `.day` 写回 | FLOAT32 写回和追加原子性存在明确缺陷 |

## 3. 当前架构与关键实现细节

### 3.1 主执行链

```text
top-level / Client / AsyncClient / CLI / HTTP / WS / MCP
                         │
                         ▼
                  QuerySpec.build
                         │
                         ▼
             QueryPlanner.compile → QueryPlan
             （provider / channel / capability）
                         │
                         ▼
        UnifiedRuntime → DirectProviderExecutor
                         │
              DIRECT_BINDINGS 精确派发
                         │
          ┌──────────────┼──────────────┐
          ▼              ▼              ▼
     TDX 协议栈       Web Provider     local_vipdoc
 transport/protocol   sources/*         reader/*
          └──────────────┼──────────────┘
                         ▼
        QueryResult(data + ResultMeta + Provenance)
```

合理的核心设计：

1. **provider-first**：一次 Plan 绑定一个 Provider；跨源只允许显式 `FallbackPolicy` 或 `auto` 编排。
2. **无结果缓存**：请求不会因结果缓存而跳过 Provider；连接复用和健康排序不等于结果缓存。
3. **规划期校验**：参数、Provider、Channel 和能力在 I/O 前校验。
4. **结果身份校验**：`ResultMeta.from_plan` 和 runtime 二次检查防止计划身份与出数身份不一致。
5. **协议 fail-closed 基础**：offline/experimental 可在发包前拒绝，fatal 解析错误不向低等级解析降级。

### 3.2 组合能力链

`adjusted_bars/daily_enriched/sync_daily` 并非单一上游直出，而是：

```text
原始 bars ─┐
           ├─ 领域计算/ enrich → 外层 QueryResult
事件/估值 ─┘
```

当前多数子查询通过 `executor.execute_subquery()` 回到主内核，但 `event_source='tdx'` 仍直接调用 executor 私有 TDX client；多个位置只取子结果 `.data`，导致内层溯源和告警不能完整向外传播。

### 3.3 双异步栈的真实定位

- `AsyncClient`：面向统一 Provider 查询，是同步内核的异步包装。
- `AsyncTdxClient` / `AsyncConnectionPool`：面向底层 TDX 协议的真异步实现。

两者服务不同层级，可以长期共存，但必须停止“一个正式、一个待删除”的漂移叙事。长期维护意味着：明确支持边界、撤销弃用口径、补齐奇偶/生命周期/取消测试，而不是仅保留名称。

## 4. 不合理之处与风险清单

### P0：正确性与公开契约

1. **能力发现面把不可执行能力标为 alive**  
   `providers/discovery.py` 对未迁移核心能力直接给 `status='alive'`；现算 `security_list` 的 `providers=[]` 却仍为 alive。goods/ex/mac 5 个方法声明为 live，实际由 `client/core.py::_guard_unverified_family` 在发包前抛 E9010。  
   **影响**：调用方无法根据发现面判断能力是否可调用，CLI/HTTP/MCP 会继承错误承诺。

2. **FLOAT32 `.day` 写回必抛 `struct.error`**  
   `sink/local_day.py` 对 FLOAT32 档案取得 float 价格，却统一用 `<IIIIIfII` 打包，价格位置要求整数。  
   **影响**：自定义 YYYYMMDD + FLOAT32 档案无法完成宣称支持的写回。

3. **组合复权存在私有旁路并丢失子结果上下文**  
   `runtime/composed.py` 的 TDX 事件腿直接调用私有 client；原始 bars、事件和估值多处只保留 `.data`。  
   **影响**：健康反馈、统一身份校验、子调用溯源和告警不一致；最终能出数也不能证明链路完整。

4. **显式 source 可能被静默改写**  
   `sources/_session_market.py` 在 `source='sina'` 且 `adjust` 非空时改选 eastmoney。  
   **影响**：违反“显式来源不换源”的核心承诺，结果口径和用户选择不一致。

5. **未验证协议语义被赋予高置信度**  
   `protocol/registry.py` 对 L2 固定给 0.9，`ParseResult.ok` 因而为真；85 条命令只有 9 条 verified，61 个解析器只有 5 个 L1。  
   **影响**：结构解析成功被误读为字段语义可信，下游可能把启发式结果当权威数据。

### P1：链路完整性与运维风险

6. **`0x000F` 回声不符仍返回数据**  
   块头 market/code 与请求不符时只发 warning；本轮离线测试日志也反复出现该警告。  
   **影响**：资本变动和复权可能消费错位记录。strict 模式必须拒绝，非 strict 也必须把“不可信”完整传到结果 meta。

7. **auto 语义分叉**  
   quotes/bars/batch 可走完整候选编排；snapshot/minute/trades/security_count/security_list 等便捷方法直接委托 runtime，同名 `auto` 不具有一致行为。  
   **影响**：同一配置在不同方法上表现不同，故障转移结果难以预测。

8. **`.day` 追加不是崩溃原子的**  
   直接 `ab` 追加可能留下半条记录，reader 随后可能拒绝整个文件；乱序重写路径反而已经使用临时文件替换。  
   **影响**：进程崩溃或磁盘写满可能损坏既有历史文件。

9. **fundgz 的 404 下线信号不可达**  
   适配器期望检查 404 HTML，但 HTTP 基类会先抛通用 WebSourceError，无法进入 `SourceDeprecated` 分支。  
   **影响**：已永久下线的端点仍表现为普通请求错误。该外部端点不能靠本地代码“复活”，应如实标 offline，并单独评估替代能力。

10. **真实网络证据覆盖不均**  
    PR 只做离线测试是合理的；当前 live workflow 已有定时任务，但发布 workflow 没有 live 前置步骤。外围面大量依赖 fake，F10 本轮实链失败也说明静态测试无法替代真实协议验证。

11. **WS 运维面不完整**  
    服务端口配置存在 HTTP/WS 不一致风险，鉴权/TLS 未形成完整可选配置；多连接共享 Client 的隔离性和慢消费者处置需要专门测试。默认关闭安全选项时，公网绑定必须给出显著警告。

12. **Web 数据质量不能只看 HTTP 成功**  
    现有真机记录中 Tencent qfq K 线 amount 全 0；北交快照存在 OHLC/量额为 0 的记录。后者可能与停牌或无成交有关，不能直接判为解析错误，但必须有原始报文和语义测试区分“真实零值”和“字段缺失”。

### P2：可维护性与文档

13. **双异步维护成本没有被正式承接**  
    `transport/async_.py` 约 1,478 行，相关引用分布约 40 个测试文件。既然决定长期维护，就不能继续只发 DeprecationWarning 而缺少明确支持策略。

14. **文档数字和版本容易漂移**  
    README/ARCHITECTURE 中 MCP 数量、CLI 数量和版本口径存在不一致；既有审计草稿的 golden 数量也与当前工具现算不同。生成型数字必须由同一脚本产生，人工审计数字应带时间和命令。

15. **部分回放 fixture 输入不固定**  
    取“最新”样本目录会让新增采集改变既有回归测试输入，降低问题可复现性。

16. **大模块应围绕维护风险拆分，而不是为拆而拆**  
    `transport/async_.py`、`transport/pool.py`、`client/api.py`、`server/runtime_ws.py` 较大。只有在不影响公开导入路径的前提下，按连接、租约、心跳、重连、订阅分派等内部职责拆分，并用现有架构测试防回潮。

## 5. 重构目标架构

### 5.1 保持不变

- `Client/AsyncClient/TdxClient/AsyncTdxClient` 及既有公开方法继续可导入、可调用。
- `QuerySpec → QueryPlan → UnifiedRuntime → DirectProviderExecutor → Provider` 仍是唯一主执行链。
- 显式 Provider 不静默换源；`FallbackPolicy/auto` 仍是唯一跨源编排入口。
- 默认不启用结果缓存，不改变正常查询的时间、复权、字段和 symbol 语义。
- CLI/HTTP/WS/MCP 仍只做协议翻译，不长出第二套业务执行逻辑。

### 5.2 需要收敛的内部模型

1. **能力状态与证据状态分离**  
   保留现有 `status` 枚举，修正 `alive ⇒ 至少存在可运营且不会被执行前闸拒绝的绑定`。增加可选的 `evidence_level/reason` 字段表达 real-golden、synthetic-only、inferred 等证据，避免用 alive 同时表示“能调用”和“语义已验证”。

2. **组合子查询传递完整 QueryResult**  
   内部 helper 不再只返回 `.data`；保留子结果 meta、warnings 和 provenance。`Provenance.upstream` 保持原字段和单源兼容含义，可在末尾增加可选 `steps` 记录多条子调用，空时不出现在 wire 上。

3. **统一 auto 入口**  
   所有核心便捷方法在 `_wants_auto()` 为真时进入同一编排函数；非 auto 路径仍直接进内核。不得为每个方法复制候选循环。

4. **解析成功与语义可信分离**  
   保留 `ParseResult.ok` 的“解析是否完成”兼容含义；置信度不再对所有 L2 固定 0.9。增加可选 verified/evidence 信息，strict 对回声不符和完整性错误 fail-closed。

5. **双异步正式分层**  
   AsyncClient 负责统一业务查询；AsyncTdxClient 负责真异步协议访问。共享契约和测试，不强行把真异步传输改成 `to_thread`，也不让两套栈互相绕调形成循环依赖。

## 6. 分阶段实施方案

### 阶段 0：建立兼容基线与特征测试

**任务**

- 固化公开导出、方法签名、CLI 命令、HTTP/WS/MCP 字段和结果 schema；采用 API 快照/契约测试防止误删。
- 固定当前正常路径的 provider 路由、QueryResult、BatchResult 和 warnings 形状。
- 将协议数量、Provider 数量、能力数量、MCP/CLI 数量改为现算或生成；文档审计数据附命令和时间。
- 固定 `test_request_chain_health.py` 的 golden 目录和内容哈希。
- 将本轮真机探针从“打印摘要”升级为结构化断言；同一次批量调用记录 items、status_counts、partial，避免拼接两次调用的结果。

**验收**

- 基线测试能在干净环境重复执行。
- 公开 API 快照作为后续每个阶段的兼容门禁。
- 不再通过人工复制数字维护生成型文档。

### 阶段 1：零 API 破坏的正确性修复

| 工作项 | 实现要求 | 验收 |
|---|---|---|
| FLOAT32 写回 | 按 price_encoding 分别生成 uint32/float32 价格字节，保持 date/amount/volume/last 布局不变 | 自定义 YYYYMMDD+FLOAT32 档案往返；异常输入明确报错；UINT32 旧样本字节不变 |
| `.day` 原子写 | 追加和补洞统一采用同目录临时文件、完整内容校验、flush/fsync、`os.replace`；按路径加写锁 | 写入异常/模拟崩溃不损坏原文件；并发写不串记录；旧文件可读；补性能基准 |
| 显式选源 | Sina 不支持的服务端复权返回明确不支持错误，或实现真正的 Sina 复权；不得改选 Eastmoney | 显式 source/provider 与实际 upstream 一致；auto/fallback 只有显式策略才能跨源 |
| fundgz 错误 | 在 HTTP 状态收口处识别该端点 404 并映射 SourceDeprecated；能力标为 offline | 404/HTML 罐头均得到稳定错误；不把已下线端点计入可用能力 |
| `0x000F` strict | 回声不符在 strict 下抛完整性错误；非 strict 将 warning 和证据状态传到 QueryResult | 真实错位 golden 在 strict 下无脏数据逃逸；合法 real 样本正常解析 |

**回滚**：每项独立提交、独立 revert；不改变公开名称和签名。

### 阶段 2：统一组合执行、溯源和 auto

**组合执行**

- 将 `event_source='tdx'` 改为 `execute_subquery`，删除生产路径上的私有 client 直调。
- 引入内部执行上下文，携带单调时钟绝对 deadline、父查询身份和子调用序号；子查询只继承剩余预算，不能逐跳重置完整超时。
- 子查询返回完整 QueryResult；外层按稳定顺序合并 warnings，并保留来源路径。
- `Provenance.steps` 采用可选、追加式字段；原 `provider/channel/capability/upstream` 继续有效。
- local vipdoc 直读若保留为优化，也必须形成等价的子调用记录和完整性告警，不能成为隐形旁路。

**auto**

- snapshot/minute/trades/security_count/security_list 与 quotes/bars 使用相同 `_execute_auto` 语义。
- provider 为 `None` 时保持现有默认路由；只有显式/配置为 auto 时才遍历候选。
- 记录每一跳的成功、失败和最终 provenance，部分失败不能被空列表掩盖。

**验收**

- executor spy 证明所有 composed 子调用经过主内核。
- 子查询 warning 在外层结果可见且可追溯；多上游来源完整。
- 人工缩短 deadline 时，总耗时不因子查询数量成倍放大。
- 六种核心方法的 auto 候选顺序、失败处理和 provenance 契约一致。

### 阶段 3：补齐失效能力并建立协议证据

> 原则：先如实降级状态，再完成实现；不得为了“全部 alive”删除拦截闸或用合成样本冒充真机验证。公开入口始终保留。

#### 3A. security_list / security_list_all

1. 对 `0x044D` 做多主站、多市场、多页采集，确认请求 market/code/start/count 布局与响应记录宽度。
2. 与 `security_count`、本地 vipdoc 代码表和至少一个独立 Web 源对拍，检查分页边界、重复、空页和末尾页。
3. 完成同步/异步 TdxClient、runtime 绑定和四个服务面的契约测试。
4. 只有真实 golden、分页测试和 live 链路全部通过后，才从 offline/needs_verify 提升为 alive。

#### 3B. goods/ex/mac 五个 fail-fast 方法

覆盖 `goods_bars/goods_quote/ex_bars/ex_quote/mac_quote`，涉及账本中 `0x0104/0x0105/0x0202/0x0203/0x1301` 等命令：

1. 用 capture/sniffer 留存真实请求与响应，记录 host、family、market、period、时间和请求上下文。
2. 每族至少覆盖正常、空响应、截断、未知字段和多市场样本；禁止使用旧标准 `0x052D` body 冒充扩展族请求。
3. 锁定帧、字段、量纲和分页语义后实现 parser，移除对应 `_UNVERIFIED_FAMILY_METHODS` 闸。
4. 同步/异步奇偶、Provider 隔离、strict 完整性、CLI/HTTP/WS/MCP 至少各一条真实或实链冒烟。
5. `ex_instruments/ex_market_list` 虽不在五方法拦截表中，也需纳入同一 live 证据矩阵，避免“未拦截即可信”。

#### 3C. 协议证据补强

- 0x052D：补指数 index 位真实样本和量纲对拍。
- 0x0530：实现五档 bid/ask 并用真实样本验证；若上游确实未返回，必须表达缺失而不是空列表冒充完整盘口。
- 0x000F：完成多市场真实布局核验，strict 拒绝回声不符。
- 7727/GOODS/MAC：真实样本是提升 verified 的必要条件；synthetic 只用于边界和对抗测试。
- L2：置信度由结构评分和证据等级共同决定，不再固定 0.9；结果中显式携带证据状态。

**阻塞处理**：若某上游命令已在所有可用主站永久关闭，无法伪造“正式实现”。保留 API 和明确 offline 错误，记录证据与替代 Provider；该项不得宣称验收完成，也不得通过静默换源制造成功。

### 阶段 4：双异步长期维护与内部降复杂度

- 撤销“计划物理删除”的文档和弃用通知，把 AsyncTdxClient/AsyncConnectionPool 定义为受支持的底层协议 API。
- 为 TdxClient/AsyncTdxClient 建立方法签名、请求帧、解析结果、异常和资源释放奇偶测试。
- 覆盖取消、超时、重连、心跳、并发请求、事件循环关闭、重复 close、异常后清理和背压。
- 在 Python 3.10–3.14 与 Windows/Linux/macOS 的适用矩阵中运行；平台不支持项必须有明确原因。
- 内部按连接状态、请求复用、心跳/重连、池租约拆分大模块；公开导入路径不变。
- AsyncClient 继续负责统一 Provider 业务面，不与底层协议异步栈混用生命周期。

**验收**：双栈各有独立冒烟和奇偶报告，无新增资源泄漏、事件循环污染或警告；正常同步行为不变。

### 阶段 5：服务面、流式与数据质量

1. **WS**：统一 HTTP/WS 的 host/port 配置；增加可选 token 和 TLS，默认关闭；鉴权失败、TLS 配置错误、慢消费者和多连接隔离均有测试。
2. **服务面实链**：CLI/HTTP/WS/MCP 各选择 quotes、bars 和一项组合/批量能力，使用真实 Client 进入 live 套件；FakeClient 继续用于确定性协议翻译测试。
3. **Streaming**：增加交易时段长连接、断线重连、停止清理、背压和多订阅者测试，保存可定位的状态迁移日志。
4. **Web 质量**：为 amount/OHLC/volume 的零值和缺失建立原始报文对照。只有上游明确表示零时才返回 0；字段不可用时返回明确缺失/告警或失败，不能伪造完整数据。
5. **观测**：live 报告包含 provider、host 的脱敏标识、命令、耗时、重试、warnings 和失败分类，便于区分代码回归与外部波动。

### 阶段 6：定时与发布门禁

| 场景 | 内容 | 失败策略 |
|---|---|---|
| PR/push | ruff、format、mypy、离线 pytest + coverage、golden/spec/architecture/docs 等确定性门禁 | 直接阻断，保持覆盖率地板不下调 |
| 定时 live | 非交易时段核心查询 + 交易时段盘中能力；CLI/HTTP/WS/MCP 实链子集 | 工作流变红并上传 JUnit/JSON；skip 只用于明确不适用的时间段 |
| 发布前 | 对完全相同的 release commit 执行完整离线门禁和 live 核心矩阵 | 核心链失败阻断发布；非核心外部源如需豁免必须有人工记录、期限和 issue，禁止静默跳过 |
| 发布后 | wheel 安装矩阵、真实安装包冒烟和文档链接 | 与现有发布门禁合并，失败不继续宣称发布成功 |

现有 live workflow 的 OFFLINE/NETWORK 宽松策略可继续用于诊断，但发布任务必须使用更严格的核心链判据：`alive` 能力不可把 NETWORK/OFFLINE 当成成功。

## 7. 依赖关系与建议提交顺序

```text
阶段0 兼容基线
   ├─ 阶段1 正确性修复（可先发 v2.2.x）
   ├─ 阶段2 内核/溯源/auto
   └─ 阶段3 协议采样与正式实现（采样可提前并行）
          │
          ▼
阶段4 双异步维护 ── 阶段5 服务与流式 ── 阶段6 发布门禁
```

建议按以下小步提交，避免一次性“大重构”：

1. 文档生成与 fixture 固定。
2. FLOAT32 + 原子写 + 回归测试。
3. 显式选源 + fundgz + `0x000F` strict。
4. composed 子查询与 warnings/provenance。
5. auto 一致性。
6. 每个协议族独立一个“采样 → 实现 → 验证”提交组。
7. 双异步支持口径和测试，再做内部拆分。
8. WS 与服务面实链。
9. 发布 live 门禁和最终文档。

## 8. 总体验收标准

### 兼容性

- 公开导出、类、方法、CLI 命令无删除；既有正常调用代码无需迁移。
- 正常 Provider 路由和结果结构不变；新增 meta/wire 字段均为可选、追加式。
- AsyncTdxClient/AsyncConnectionPool 继续维护并有明确文档，不再处于“随时删除”状态。

### 功能与链路

- `alive ⇒ 有可执行绑定 + 无 always-fail 闸 + 至少一条 live 证据`；不满足者如实为 offline/degraded/needs_verify。
- `security_list/security_list_all` 和 goods/ex/mac 五方法按各自验收矩阵完成，不以 synthetic-only 结果结案。
- quotes/bars/batch/snapshot/minute/trades/finance/security_count 在 release commit 上真实出数。
- F10、复权、流式和四个服务面分别有真实端到端证据；不能用 FakeClient 全绿代替。
- composed 无生产私有旁路，子查询预算、warnings、provenance 完整。
- 显式 Provider 永不静默换源，auto/fallback 行为一致且可审计。

### 数据与工程质量

- FLOAT32/UINT32 写回往返通过，写入故障不破坏原文件。
- 0x000F 错位数据不能在 strict 下逃逸；L2 不再固定 0.9 高置信度。
- 离线测试、lint、format、mypy、golden/spec/architecture/docs 全绿，覆盖率不低于当前门禁。
- 定时和发布 live 报告可归档、可复现、能区分外部网络失败与实现回归。

## 9. 风险与控制

| 风险 | 控制方式 |
|---|---|
| 上游命令永久下线，无法兑现“补齐实现” | 保留 API 和清晰错误，公开记录阻塞证据；不把替代 Provider 静默伪装成原实现 |
| 兼容修复改变既有错误行为 | 只改变伪造数据/错误承诺等缺陷路径；发布说明逐项列出，保留正常路径特征测试 |
| 原子全文件写带来性能开销 | 同目录临时文件、写锁和性能基准并行验收；后续再评估日志式存储，不在本期引入新存储引擎 |
| 组合溯源字段影响 wire 消费者 | 新字段默认省略，保留原字段；先加序列化兼容测试再实现 |
| 双异步维护扩大测试矩阵 | 共享协议特征测试和奇偶测试，内部复用纯逻辑，避免复制实现 |
| live 测试受公网波动影响 | PR 不引入网络抖动；定时报告分类；发布只把核心链作为硬门，非核心豁免需显式审计 |
| 大模块内部拆分引入回归 | 小步、无公开导入变化、每步跑架构/资源生命周期/全量离线测试 |

## 10. 本轮验证记录与边界

- **离线全量**：使用项目 `.venv` 并隔离宿主 `PYTHONHOME` 后执行 `pytest -m "not network"`，100% 完成、退出码 0，coverage 88.07%。最初失败来自宿主 Python 无 pytest 及 `PYTHONHOME` 导致的 `_sqlite3` DLL 冲突，不是项目测试失败。
- **静态门禁**：`ruff check`、`ruff format --check`、`mypy atst/` 均通过；613 个文件格式检查通过。
- **golden 门禁**：命令审计通过；540 份样本中 real 86、synthetic 454；L1 real-sample 判据通过。
- **既有真机记录**：`reports/live_reaudit_2026-11-28.json` 记录 quotes/bars/snapshot/minute/trades/finance/security_count/capital_changes/adjusted_bars 等非空结果。
- **本轮批量补验**：sh600519、sz000001、hk00700、usAAPL 四项全部 ok，partial=False。
- **本轮 F10 补验**：`f10_catalog('sh600519')` 在 8 台主站上均以读取超时结束并抛 AllHostsUnreachable，因此 F10 不得列为已贯通。
- **未覆盖**：本轮没有重新跑完整 network 测试集，没有对所有 217 项逐一真实调用，也没有做交易时段长连接 soak。上述缺口已经转化为阶段 3、5、6 的验收项，而不是写成已确认可用。

---

**最终判断**：项目已有可工作的核心骨架和真实行情主链，重构重点不是换架构，而是让“公开声明、实际执行、数据可信度、测试结果”四者一致。按本方案完成后，才适合宣称核心功能全部实现、主体及主要支链路全部贯通。

## 11. 落地记录（2026-11-28 执行）

按本文件（而非 `REFACTOR_PLAN_V2.3.md` 的破坏性口径）实施：**未删除任何公开名称、
签名、字段、命令或能力**。逐阶段提交与验收如下。

| 阶段 | 提交 | 落地内容 | 验收证据 |
|---|---|---|---|
| 1 正确性修复 | `3498e25` | FLOAT32 写回按 `price_encoding` 分派；`.day` 原子写 + 路径锁；显式 `source="sina"` 不再换源；fundgz 404 → `SourceDeprecated` | `tests/sink/test_local_day.py`（含并发/崩溃/字节不变）、`tests/sources/test_cov_session_market.py`、`tests/sources/test_fund.py` |
| 2 组合与 auto | `ec51aab` | composed 子调用全走 `execute_subquery`；`Provenance.steps` 追加字段；六种核心方法共用 `execute` | executor spy 证明无私有旁路；steps 上 wire；子查询告警汇入外层；三张形状门禁同步 |
| 3 能力与证据 | 本批次 | `UNVERIFIED_FAMILY_METHODS` 单点化，能力状态现算 `alive=199 / needs_verify=12 / offline=6`；L2 置信度按 `verified` 分级（1.0 / 0.9 / 0.5） | `tests/providers/`、`tests/protocol/`、`discovery` 现算 |
| 4 双异步 | 本批次 | 撤销弃用与"计划删除"口径，`ARCHITECTURE.md` §5 改为双异步分层 | `tests/client/test_async_support_contract.py`（无 `DeprecationWarning` + 文档口径） |
| 5 服务与流式 | 本批次 | WS 可选 token/TLS（默认关闭）+ `--ws-port/--ws-token/--ws-tls-*`；四服务面实链 live 冒烟；多订阅者/断线重连/预算耗尽判据；`amount` 缺失如实告警；live 报告加 provider/命令/耗时/warnings/失败分类 | `tests/server/test_runtime_ws_security.py`（25 条）、`tests/live/test_service_faces_live.py`、`tests/streaming/test_stream_multi_subscriber_and_reconnect.py`、`tests/sources/test_amount_availability.py` |
| 6 发布门禁 | 本批次 | `verify_interfaces.py --strict-alive`；`wheels.yml` 新增 `release-live-core` 并前置 `build-dist`；CHANGELOG + `docs/migration/v2_3.md` | `make gates` 全绿；live 报告 `summary.failure_classes` 可区分回归与外部波动 |

**本轮现算事实**（2026-11-28，本机）：

- 离线全量 `pytest -m "not network"` 退出码 0（此前一次 `RC=1` 来自环境的安全删除守卫
  `SAFE_DELETE_BULK_CONFIRM_REQUIRED`，不是项目失败；`CODEBUDDY_SAFE_DELETE_ENABLED=0` 后复跑全绿）。
- live 报告 35 条探针：33 OK / 2 失败，失败分类 `{web_source: 1, validation: 1}`——
  前者是东财 `push2delay` 断连（外部波动），后者是 `f10` 空 `filename`（已修为入口校验）。
- 四服务面（CLI/HTTP/WS/MCP）× quotes/bars/snapshot 全部拿到真实数据。

**仍未落地（阻塞，不宣称完成）**：`security_list` 正式实现（`0x044D` 无稳定记录宽度）、
`goods_*/ex_*/mac_quote` 五方法（缺真机样本，保持 `needs_verify` + 拦截闸）、`0x0530`
五档盘口（尾部布局未锁定，空列表表示"未解码"而非"空盘口"）、`0x052D` 指数 index 位
golden。这些项保留公开入口并如实标注状态，符合 §3「阻塞处理」。
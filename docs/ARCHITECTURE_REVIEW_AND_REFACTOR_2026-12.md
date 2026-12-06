# atst 架构复审与重构方案（2026-12）

> 审计口径：**不采信** `docs/PROJECT_AUDIT_2026-11-28.md`、`docs/REFACTOR_PLAN_V2.3.md`、
> `docs/REFACTOR_PLAN_V2.4.md` 的既有结论，全部判断来自当前工作区源码现读与现算
> （`atst/` 238 个 `.py` / 73,534 行，`tests/` 353 个 `test_*.py` / 76,526 行）。
> 审计日期 2026-12-03。本文**未跑真机探针**，所有"现状"均为静态现读/现算，
> 可由文中给出的 `file:line` 与现算命令复现；涉及真实出数的判断以代码路径为据，
> 不冒充真机结论。
>
> 文档定位：**架构级复审 + 可执行重构方案**。与既有计划的关系是「替代其 Part B 方向 2/3，
> 补充其未识别的 A1/A2/A3」；已落地项（FLOAT32、原子写、composed 旁路、0x000F strict、
> 发现面一致性）不重复列出。

---

## 0. 结论速览

| 问题 | 结论 |
|---|---|
| 架构是否合理？ | **主干合理，边缘分层失真**。`QuerySpec → QueryPlan → DirectProviderExecutor → Provider` 这条链是真的、有守卫、有测试；但 `web_session` 后端把「Provider」退化成字符串标签，真正的取数发生在 183 个 `@staticmethod` 里，内核的预算、溯源、隔离三条不变量在这一层**全部失效**。 |
| 最严重的架构缺陷 | **A1：`WebQuoteSession` 上帝对象 + 183 个静态方法各自造源**。`derived` 的 117 项 catalog 能力标称 `upstream=sina`，其中至少 **115 处** 实际直连东财/百度/腾讯/天天基金。这直接违反项目旗舰不变量「数据可追溯、不静默换源」。 |
| 最严重的实现缺陷 | **A3：字符串反射派发无结构契约**。`getattr(session, meta.method)` 的 `method` 拼错只有运行期 `AttributeError`；返回 `Any`，靠事后 `_canonical_rows` 兜形状。 |
| 是否有必要重写？ | **否**。协议栈、内核、错误体系、架构守卫都是资产。需要的是**把 web_session 后端从「门面」改成「真 Provider 边界」**，并把四面投影从手写改成生成。 |
| 建议节奏 | 阶段 0（止血，零 breaking）→ 阶段 1（元数据单源）→ 阶段 2（session 隔离，核心）→ 阶段 3（派发契约）→ 阶段 4（四面生成）→ 阶段 5（大模块拆分）→ 阶段 6（类型面）→ 阶段 7（门禁/发布）。 |

---

## 1. 基线事实（2026-12-03 现算）

### 1.1 规模

| 项 | 现算值 | 备注 |
|---|---|---|
| 源码 | 238 个 `.py` / 73,534 行 | `atst/` |
| 测试 | 353 个 `test_*.py` / 76,526 行 | 测试/源码 ≈ 1.04 |
| 能力 | **217** 项（alive 199 / needs_verify 12 / offline 6） | `capability_statuses()` 现读 |
| 迁移绑定 | `MIGRATED_BINDINGS` **282** 条 | 一个能力可有多条 provider 绑定 |
| 执行绑定 | `DIRECT_BINDINGS` **299** 条 | `(provider, channel, capability)` 三元组 |
| Provider | 14 个（tdx / local_vipdoc / 9 Web / builtin / derived） | |
| 服务面 | CLI 33 顶层命令、HTTP 12 路由、WS 13 方法、MCP **10** 工具 | MCP 实际 10，非文档写的 9 |
| 公开导出 | `atst.__all__` 52 项 | 懒加载 `_LAZY` |
| 类型面 | 0 个 `.pyi`；`Any` 出现 **737** 处；`pyproject` 标 `Typing :: Typed` | 名不符实 |
| 覆盖率地板 | `fail_under = 77` | 本机实测 88.08%，**棘轮未上** |

### 1.2 包体量分布

```
atst/sources/      21,873 行  ← 30%，最大
atst/transport/     6,448
atst/protocol/      5,413
atst/tools/         4,919
atst/client/        4,508
atst/providers/     3,342
atst/runtime/       3,331
atst/domain/        3,145
atst/server/        2,857
atst/cli/           2,320
atst/streaming/     2,110
```

单文件 Top 5：`transport/async_.py` 1,471 · `transport/pool.py` 1,230 · `client/api.py` 1,060 ·
`tools/capture.py` 990 · `server/runtime_ws.py` 984。`providers/eastmoney.py` 947 行里
**94 条是纯声明绑定**。

---

## 2. 架构全景（代码事实）

### 2.1 设计意图链

```
Client.call(capability, **kwargs)
  └─ QuerySpec.build            (atst/query/spec.py:224)
      └─ QueryPlanner.compile   → QueryPlan（单 provider / 单 channel）
          └─ UnifiedRuntime.execute          (atst/runtime/kernel.py:107)
              └─ DirectProviderExecutor      (atst/runtime/executor.py)
                  └─ DIRECT_BINDINGS[三元组] → executor 方法
                      └─ _migrated_capability (atst/runtime/execute_capability.py:61)
                          ├─ backend=tdx_client   → TdxClient
                          ├─ backend=web_session  → WebQuoteSession(source=upstream)
                          ├─ backend=direct_adapter → ChannelAdapter
                          └─ backend=web_adapter  → factory 类
                      └─ QueryResult(data + ResultMeta + Provenance)
```

这条链本身是好的：规划期 `validate_call` 绑真实签名（`capability_contract.py:178`）、
结果身份校验（`result.py` + `kernel.py:122`）、启动三方对账（`audit.py:20`）、
`tests/architecture/` 21 个守卫文件。**问题不在链上，在链的末端。**

### 2.2 真实的末端（web_session 后端）

```
provider=derived, capability=limit_pool
  upstream_for(meta) = "sina"                        (execute_capability.py:45)
  WebQuoteSession(source="sina", timeout=hop)         (execute_capability.py:77)
    └─ getattr(session, "limit_pool")(...)            (execute_capability.py:78)
        └─ @staticmethod                             (_session_info.py:83)
            └─ EastmoneyLimitPoolSource()             ← 硬编码东财
                └─ GET push2ex.eastmoney.com          ← 真实出数源
  Provenance(provider="derived", upstream="sina")     ← 与事实不符
```

这不是假设：`limit_pool` 的 `default_provider` 现算就是 `derived`（`describe_capability`
现读），而 `_session_info.py:83-93` 是无参静态方法。**默认路径的溯源就是错的。**

### 2.3 分层职责（现读）

| 层 | 模块 | 评价 |
|---|---|---|
| 协议层 | `codec/` `protocol/` `transport/` `client/` `charset/` | **强**。85 命令 / 61 解析器 / 三级分派 / 真机 golden |
| Provider 声明 | `providers/*.py`（14 模块） | 结构对，但声明方式冗余（见 A2） |
| 取数实现 | `sources/`（21,873 行） | **失真最严重**。Provider 边界只存在于注册表，不存在于对象（见 A1） |
| 内核 | `runtime/` | 结构对，派发靠字符串反射（见 A3） |
| 服务面 | `cli/` `server/` | 四面各自手写投影（见 A4） |
| 契约 | `query.py` `result.py` `typed_query.py` `errors.py` | `typed_query.py` 手写 724 行，与签名重复（见 A7） |

### 2.4 新增一个能力现在要改几处（现读）

这是判断「架构成本」最直接的一把尺子。以新增一个 Web 能力 `foo_bar` 为例：

| # | 位置 | 性质 | 可否生成 |
|---|---|---|---|
| 1 | `providers/<provider>.py` 的 `_c("catalog", "foo_bar")` | 通道声明 | ✅ 可由绑定表派生 |
| 2 | 同文件 `CapabilityBinding(capability="foo_bar", method="foo_bar", …)` | 执行绑定 | ❌ 必须手写 |
| 3 | `sources/_session_*.py` 的 `@staticmethod def foo_bar(...)` | 实现 | ❌ 必须手写 |
| 4 | `runtime/execute_capability.py`（仅当 backend 不是四种既有之一） | 分派 | ✅ 应表驱动 |
| 5 | `cli/parser.py` + `cli/cmds_*.py` | CLI 投影 | ✅ 可由 schema 生成 |
| 6 | `server/runtime_http.py`（若要对等 REST） | HTTP 投影 | ✅ 可由 schema 生成 |
| 7 | `server/mcp/_tools_spec.py`（若要对等 MCP） | MCP 投影 | ✅ 可由 schema 生成 |
| 8 | `docs/generated/*` 重新生成 + 手写文档数字 | 文档 | ✅ 已是生成制（部分） |

**结论**：8 处里只有 2 处是真正的新逻辑（2、3），其余 6 处是投影或派生。
当前把它们全压在人身上，这正是 A2/A4 的成本来源。

### 2.5 本地门禁与开发环境（现读）

- `make gates` = `lint` + `type-check` + `test` + `test-bridges` + `audit-golden` +
  `audit-spec` + `audit-adversarial` + `audit-reachability` + `audit-originality` +
  `benchmark-smoke` + `interface-probe` + `audit-docs` + `docs-check`，共 **13 项**。
- `docs/ARCHITECTURE.md §10` 称「`.venv/Scripts` 里只有 `pythonw.exe`，没有 `python.exe`」，
  但本机 `P:/github_public/tstdx/.venv/Scripts/python.exe` **存在且可用**（本文所有现算均由它执行）。
  该段说明已过期，属 A8 同类漂移。
- `pytest` 需设 `CODEBUDDY_SAFE_DELETE_ENABLED=0` 与独立 `--basetemp`，否则批量删除会触发
  safe-delete 护栏被误判为失败——这条仍然有效。

---

## 3. 架构设计问题

### A1 · Provider 隔离在 session 层失守（P0，旗舰不变量被违反）

**现象**

1. `WebQuoteSession` 继承 `_SessionBase + 4 个域 Mixin + 20 个能力 Mixin`（`sources/session.py:225-231`），
   一个对象暴露全部 Web 源的取数方法。
2. 基类只校验 `source` 字符串是否合法（`session.py:127-137`），会话来源在方法体里几乎不被读取：
   `_session_*.py` 全量只有 **5 处** `self.source_name`（全在 `_session_market.py:173,184,268,271,273`
   的 quote / all_market），其余 178 个取数方法**结构上就无法感知会话来源**——它们是 `@staticmethod`。
3. `_session_*.py` 共 **183 个 `@staticmethod`**，其中 **125 处** `Source(client=_shared_http())`
   直接自建源，**115 处** 是非新浪源（东财/百度/天天基金/腾讯）。
4. `_shared_http()` 是进程级单例（`_session_market.py:73-94`），源实例 `close()` 对它无效。

**后果**

| 失效的不变量 | 证据 |
|---|---|
| 「数据可追溯、不静默换源」 | `derived.limit_pool` 标 `upstream=sina`，实打东财 |
| 「零缓存、预算内直达」 | 静态方法不接收 `hop`，`deadline_ms=5000` 对 115+ 能力不生效 |
| 「一次请求绑定一个 Provider」 | 内核层成立；session 层没有守卫，只能靠绑定表写对 |
| 「连接生命周期归调用方」 | 全局 client 跨请求复用，`close()` 关不掉 |

**判定**：这不是「大文件」式的风格问题，是**旗舰契约的实现层缺口**。任何新接一个 Web 源，
都会复制这套「静态方法 + 硬编码源 + 全局 client」的形状。

---

### A2 · 能力元数据三本账、两套词汇（P1）

| 账本 | 位置 | 条数 | 运行时读取 | 词汇 |
|---|---|---|---|---|
| ① 绑定表 | `providers/*.py::BINDINGS` | 282 条（含 `derived` 由 catalog 表派生的 120 条） | ✅ 内核 | `limit_pool` / `hot_rank` … |
| ② 通道声明 | 同文件 `_c("catalog", "limit_pool", …)` | 34 组 | ✅ 注册表 | 同上 |
| ③ 源规格 | `sources/sources.py:170` `SourceSpec.capabilities` | 34 组 | ❌ **零读取**（仅测试断言） | `quote` / `kline` / `rank` / `tick` … |

- ① 与 ② 同文件双写，靠 `audit_capability_bindings` 双向对账兜底（`runtime/capability_audit.py:29-80`）——
  安全，但作者每加一个能力要写两遍。
- ③ 是**死账 + 异词汇**：`sources.py` 用 `quote/kline/rank/tick`，内核用 `quotes/bars/board_rank/ticks`。
  只有 `tests/sources/test_hot_rank.py:152` 在断言它，**它无法发现真实路由缺口**。
- 同源问题：`config/schema.py:203` 校验 `web.rate_limit` 的 key，但全仓**零消费点**
  （`grep "web.rate_limit"` 仅 3 处，全在 schema 自身）。`web.*` 四键实际只服务 legacy
  `WebQuoteClient`，与架构文档「Config 里每个键都被内核读取并改变行为」冲突。

**判定**：单一事实源只成立了一半。③ 应删除或由 ① 派生；`web` 段应显式标 legacy 或删除。

---

### A3 · 字符串反射派发，无结构契约（P0）

```python
# atst/runtime/execute_capability.py:74-80
if meta.backend == "web_session":
    with executor._client_session(WebQuoteSession(upstream_for(meta), timeout=hop)) as session:
        return getattr(session, meta.method)(*args, **call_kwargs_for(meta, plan.provider, kwargs))
```

| 缺口 | 证据 | 后果 |
|---|---|---|
| `method` 拼错只在运行期炸 | `audit.py:45-58` 只校验 `DirectProviderExecutor` 的方法存在性，**不校验 session 方法** | 绑定表与实现分叉时，启动对账仍绿 |
| 返回 `Any` | 函数签名 `-> Any` | 能力返回形状无声明，靠 `executor.py:339-340` `_canonical_rows` 事后规整 |
| 参数契约靠手写 | `_validate_web_adapter` 对 web_session 走手工契约，不读真实签名 | 与 tdx 路径的 `inspect.signature` 绑定不是同一强度 |

**判定**：299 条执行绑定里 **282 条**（94%）走 `_migrated_capability` 这条路
（`Counter(b.executor_name for b in DIRECT_BINDINGS)` 现算），只有 17 条有专用执行体。
等于「精确派发」在末端退化成「按名字猜」。
阶段 2 修好 A1 之后，这里应自然收敛为「每个 Provider 只暴露自己能力的方法」。

---

### A4 · 四面手工投影 O(4N)（P1）

| 面 | 实现 | 规模 | 新增一个能力要改 |
|---|---|---|---|
| CLI | `cli/parser.py` 手写 33 组 `add_argument` | 2,320 行 | 1 处 parser + 1 处 handler |
| HTTP | `server/runtime_http.py:106-307` 手写 12 路由 | 每路由独立函数 | 1 路由 + 1 序列化分支 |
| WS | `server/runtime_ws.py:425` `_dispatch` 139 行 if/elif | 984 行 | 1 分支 + 1 参数校验 |
| MCP | `server/mcp/_tools_spec.py:53-235` 手写 10 张 `inputSchema` | 237 行 | 1 schema |

`wire_fields.py` 解决的是「声明了但没读」的**拒绝**，不解决**声明生成**。
证据：`ARCHITECTURE.md` 写「MCP 9 工具」「CLI 38 叶子命令」，实际 10 / 33 顶层——
手写数字没有契约测试。这与上一轮建议的「capability schema 导出」是同一件事的两面。

**判定**：通用面（`atst query` / `POST /v13/query/{capability}` / MCP `query_capability`）能触达
全部 217 项，但**没有参数契约**，调用方只能猜 `kwargs`；便捷面只有 10~33 个。
两头都缺：便捷面覆盖窄（O(4N) 手写），通用面无 schema（A3）。
应改为「能力 schema 是唯一事实源，便捷面从 schema 生成投影，通用面用 schema 校验」。

---

### A5 · 大模块职责过载（P1）

| 模块 | 行数 | 单类承担的职责 |
|---|---|---|
| `transport/pool.py` | 1,230 | `ConnectionPool` 一个类：槽位、租约、熔断、后台测速、主机热切、心跳、空闲清扫、`request` / `request_multi` / `iter_frames`、health —— **9 项** |
| `transport/async_.py` | 1,471 | `AsyncTcpConnection` + `AsyncSlot` + `AsyncConnectionPool` 全量镜像 |
| `client/api.py` | 1,060 | `Client`（32 方法）+ `AsyncClient`（32 方法）+ 批量 + 复权 + 自动选源 |
| `server/runtime_ws.py` | 984 | JSON-RPC 分派 + 订阅表 + `_SharedPoller` 引用计数 + 推送 + 错误映射 |
| `providers/eastmoney.py` | 947 | 94 条声明绑定（数据用 Python 代码写） |
| `sources/session.py` | 243 | 20 个 Mixin 的组合根（本身不长，但扇出 21,873 行） |

**判定**：拆 `pool.py` 的收益最大（并发核心，改动最频繁，9 职责混在一起导致每次改动
都要重跑全部传输测试）。`eastmoney.py` 的 94 条绑定应表驱动化（YAML/JSON 或数据文件），
把「声明」和「代码」分开。

---

### A6 · 同步/异步双栈重复（P1）

同步 `pool.py` 与异步 `async_.py` 各一套槽位/租约/心跳/重连/熔断。当前靠
`tests/transport/test_async_*.py` 保证不变量，但**语义等价没有机械判据**：
- 同步有 `_trigger_background_speedtest`，异步只有 `start_heartbeat`（`async_.py:1368`）；
- 同步 `_sweep_idle` 无异步对应；
- 熔断/健康反馈在两侧的实现细节不同。

**判定**：双栈是已裁决的长期口径（`ARCHITECTURE.md §5`），不必合并；但需要一份
**行为矩阵测试**（同一组故障注入，两侧断言相同的状态迁移），否则漂移不可见。

---

### A7 · 类型面名不符实（P1）

| 项 | 现状 |
|---|---|
| `.pyi` | 0 个；`py.typed` 只覆盖显式方法 |
| `Any` | 737 处，集中在 `client/` `runtime/` `sources/` 边界 |
| `typed_query.py` | 724 行手写 60+ dataclass，字段与 capability 签名重复 |
| `QuerySpec.options_json` | `str` 类型逃生舱（`query/spec.py:244`），结构化数据被序列化成字符串再解析 |
| 泛型面 | `Client.call(name, **kwargs) -> QueryResult[Any]` 无补全、无静态检查 |

**判定**：`pyproject` 声明 `Typing :: Typed`，但泛型面是 `Any`，等于「只有 18 个便捷方法有类型」。
与上一轮 zzshare 对比的结论一致：这是对外可用性的硬伤，不只是内部洁癖。

---

### A8 · 文档数字手写漂移（P2）

| 位置 | 写的 | 实际 |
|---|---|---|
| `docs/ARCHITECTURE.md` §6 | MCP 9 工具 | 10 |
| `docs/ARCHITECTURE.md` §6 | CLI 38 叶子命令 | 33 顶层（叶子数需现算） |
| `docs/api/README.md:124` | MCP 9 工具 | 10 |
| `docs/REFACTOR_PLAN_V2.4.md` §1 | alive=195 / offline=5 | 199 / 6（第二轮后已变） |
| `docs/ARCHITECTURE.md` §10 | `.venv/Scripts` 无 `python.exe` | 实际存在且可用（本文现算即用它） |

`docs/generated/` 有生成制，但**手写文档里的数字不在生成制内**，也没有契约测试。
同类漂移在 v2.3/v2.4 已出现两次（MCP 9→10、alive 195→199）。

---

## 4. 实现细节问题

| 编号 | 问题 | 证据 | 影响 | 优先级 |
|---|---|---|---|---|
| D1 | 静态方法绕过请求预算 | `_session_*.py` 183 个 `@staticmethod` 不接收 `timeout` | `deadline_ms` 对 115+ 能力不生效 | P0 |
| D2 | 全局共享 client 不可关闭 | `_session_market.py:73-94` | 长进程无法释放连接；与 `Client.close()` 契约冲突 | P1 |
| D3 | 溯源 `upstream` 缺省 `"sina"` | `execute_capability.py:45-58` | 绑定缺 `source` 时静默标新浪，掩盖真实源 | P0 |
| D4 | 空结果判据按能力特判 | `executor.py:331-334` 只判 `bars`/`quotes` | 新增能力漏判「空页 = 历史耗尽」 | P1 |
| D5 | 单位归一三处实现 | `_scale.py` + `normalize.py` + 各 adapter | 新源容易漏一处，产生 100/10000 倍错误 | P1 |
| D6 | 覆盖率地板 77 vs 实测 88 | `pyproject.toml:171` | 11 个点的回归空间，等于没有地板 | P1 |
| D7 | 18 处 TODO 未登记 | `codegen.py` / `prober.py` / `sniff.py` | 模板 TODO 与真债务混在一起，无法跟踪 | P2 |
| D8 | 外围面靠 Fake | `tests/unit/test_cli_runtime_handlers.py` 等 | 证明接线，不证明真 Provider 可用 | P1 |
| D9 | `web.rate_limit` 死旋钮 | `config/schema.py:203` 零消费 | 用户以为限流生效 | P1 |
| D10 | 错误信封按关键字脱敏 | `error_envelope.py` | 新增诊断字段默认可见（fail-open），需评审是否可接受 | P2 |
| D11 | `options_json` 字符串化 | `query/spec.py:244` | 结构化 options 被序列化，类型信息丢失 | P2 |
| D12 | 6 项 offline 能力仍在公开面 | `security_list` 等 | 调用方按 `capabilities()` 选能力会踩空（已有 `needs_verify` 机制，但状态值需持续校准） | P2 |

---

## 5. 重构方案

### 总原则

1. **不重写协议栈与内核**。主干有真机证据与架构守卫，重写是负收益。
2. **先把「门面」改成「边界」，再谈拆分**。A1/A3 不解决，拆大文件只是把缺陷切成小块。
3. **每阶段独立可发布、可回滚**。除阶段 2 外均零 breaking；阶段 2 的公开 API 不变。
4. **判据优先于文档**。每个阶段先写「怎么证明改对了」的契约测试，再改代码。

---

### 阶段 0 · 止血（0.5–1 人日，零 breaking，可随补丁发）

| 动作 | 文件 | 验收 |
|---|---|---|
| 文档数字契约测试：`ARCHITECTURE.md` / `docs/api/README.md` 里的 MCP/CLI/能力计数必须等于现算值 | `tests/architecture/test_generated_docs.py` 扩展 | 改代码不改文档 ⇒ 测试红 |
| 覆盖率棘轮：`fail_under` 77 → 当前实测下浮 1 点（88 → 87） | `pyproject.toml:171` | 覆盖率下降 1 点即红 |
| TODO 登记：区分「模板 TODO」（codegen 生成物）与「真债务」，后者进 `docs/tech-debt.md` | `atst/tools/codegen.py` 等 | `grep TODO` 只剩模板类 |
| 删 `web.rate_limit` 或标注 legacy 并加 `# legacy:` 前缀 | `config/schema.py:203` | 配置文档与代码一致 |

**风险**：极低。**回滚**：逐项 revert。

---

### 阶段 1 · 元数据单源化（2–3 人日，零 breaking）

目标：把 A2 的三本账收敛成一本，并顺手产出「能力 schema」（上一轮建议的第 1 项）。

| 动作 | 细节 |
|---|---|
| 1.1 `ChannelSpec.capabilities` 由 `BINDINGS` 派生 | 在 `providers/__init__.py` 组装时生成，`_c(...)` 只保留 `live/local/periods/unavailable`。删掉 34 处重复能力名。`audit_capability_bindings` 保留（防派生逻辑回归） |
| 1.2 删除 `SourceSpec.capabilities` | `sources/sources.py:170`；同步改 `tests/sources/test_hot_rank.py:152`、`test_margin.py:132` 两处断言为「从注册表现算」 |
| 1.3 新增 `capability_schema(capability) -> dict` | 从 `implementation_for()` + `inspect.signature` 生成 JSON Schema（参数名/类型/默认值/必填）。落 `atst/providers/schema.py`，供 CLI/HTTP/MCP 共用 |
| 1.4 CLI `atst schema <capability>` | `cli/parser.py` + `cmds_kernel.py`；`--json` 输出上一步的 schema |
| 1.5 MCP `capabilities` 工具返回 schema | `server/mcp/_tools_spec.py:55`；`query_capability` 的 `kwargs` 从 `additionalProperties: true` 改为按 schema 校验 |

**验收**

- `len({c for b in BINDINGS for c in b.capability})` 与 `PROVIDERS` 通道能力集相等（现算，不抄）。
- `atst schema limit_pool` 输出含 `pool`/`date`/`page`/`limit` 四个参数及类型。
- MCP `query_capability` 传错参数名 ⇒ 规划期 `ValidationError`，不是运行期 `TypeError`。

**风险**：派生逻辑若写错，会让 `audit` 恒绿（两侧同源）。**缓解**：保留一份
`tests/architecture/test_binding_ledger_independence.py`，用**手写期望集**对拍一次。

---

### 阶段 2 · session 隔离（核心，5–8 人日，公开 API 不变）

目标：让 `web_session` 后端真正成为 Provider 边界。这是唯一能同时修掉 A1/A3/D1/D2/D3 的阶段。

#### 2.1 按 Provider 拆 session（而不是按域）

现状 `WebQuoteSession` 是 20 个 Mixin 的并集。改为：

```
sources/session/
  base.py            _SessionBase（保留：source 校验、client 生命周期、close）
  eastmoney.py       EastmoneySession(EastmoneyMixin1, Mixin2, …)   # 只含东财方法
  tencent.py         TencentSession(...)
  sina.py            SinaSession(...)
  baidu.py           BaiduSession(...)
  ths.py             ThsSession(...)
  ...
```

- 每个 Session 只 import 自己的能力 Mixin；跨源方法在类型层就不可达。
- `WebQuoteSession` 保留为**兼容门面**（deprecated），内部按 `source` 委托到对应 Session，
  一个版本后删除。这样 `_migrated_capability` 不用同批改。

**验收**：`hasattr(TencentSession(source='tencent'), 'limit_pool') is False`；
`tests/sources/test_provider_session_isolation.py` 对 14 个 Provider 逐一断言「只能调自己的方法」。

#### 2.2 消灭 183 个 `@staticmethod`

每个静态方法改为实例方法，走 `self._client`：

```python
# before
@staticmethod
def limit_pool(pool="zt", *, date="", page=1, limit=20):
    src = EastmoneyLimitPoolSource(client=_shared_http())
    ...
# after
def limit_pool(self, pool="zt", *, date="", page=1, limit=20):
    return self._source(EastmoneyLimitPoolSource).fetch_pool(pool, date=date, page=page, limit=limit)
```

`self._source(cls)` 由基类提供：注入 `self._client`（带 `hop` 超时）、登记到 `self._owned`，
`close()` 时统一释放。**这一步同时修掉 D1（预算）与 D2（生命周期）。**

**验收**：
- `grep -c "@staticmethod" atst/sources/_session_*.py` = 0。
- 新增测试：构造 `EastmoneySession(timeout=0.5)`，mock 一个 sleep 2s 的源，
  断言 `TimeoutError` 在 0.5s 内抛出（证明 `hop` 真的透传）。

#### 2.3 修 `upstream` 缺省（D3）

`upstream_for` 在 `source` 缺失时不再回落 `"sina"`，改为：
- 有 `source` ⇒ 用它；
- 无 `source` ⇒ 抛 `CompatibilityError`（绑定表必须显式登记来源）。

**验收**：`derived` 的 117 项 catalog 全部显式 `source=...`；随机抽 10 项，
`provenance.upstream` 与真实出数域名一致（测试用 monkeypatch 记录实际 URL）。

#### 2.4 溯源对拍测试（防复发）

新增 `tests/sources/test_provenance_truthfulness.py`：对 `derived` 全部 catalog 能力，
拦截 `HttpClient.request` 记录 host，断言 `host` 与 `provenance.upstream` 的映射表一致。
这是**旗舰不变量的机械判据**，也是本阶段最重要的产出。

**风险**：改动面覆盖 21,873 行的 `sources/`。**缓解**：2.1 先做兼容门面（零行为变化），
2.2 按 Provider 逐个迁移（14 个独立提交），每个提交跑该 Provider 的既有测试 + 对拍测试。
**回滚**：单 Provider 级 revert。

---

### 阶段 3 · 派发契约（3–4 人日，零 breaking）

| 动作 | 细节 |
|---|---|
| 3.1 启动校验 `meta.method` 存在性 | `audit.py` 增加：`backend=web_session` 时 `hasattr(<ProviderSession>, meta.method)`；`direct_adapter` 时同理。拼错 ⇒ 启动红 |
| 3.2 返回形状声明 | `CapabilityBinding` 增 `row_shape: Literal["dict","model","scalar"]`；`_canonical_rows` 从「事后猜」改为「按声明校验」，不符抛 `ContractError` |
| 3.3 空结果判据泛化（D4） | `executor.py:331-334` 的 `bars/quotes` 特判改为 `row_shape` + `empty_semantics` 声明 |
| 3.4 `options_json` 结构化（D11） | `QuerySpec.options: Mapping` 替换 `options_json: str`；wire 层仍收 JSON，但进内核前解析为映射 |

**验收**：把任一绑定的 `method` 改错一个字母 ⇒ `audit_runtime()` 抛错；
`row_shape` 声明为 `dict` 的能力返回非 dict ⇒ `ContractError`。

**风险**：`row_shape` 需要为 217 项逐一标注。**缓解**：默认 `dict`（现状），
只对已知差异项显式标注；`tests/architecture/test_result_shape_gates.py` 已有基础。

---

### 阶段 4 · 四面投影生成化（4–6 人日，零 breaking）

目标：把 A4 的 O(4N) 手写改成 O(1) 生成。

| 动作 | 细节 |
|---|---|
| 4.1 能力 schema 作为唯一事实源 | 阶段 1.3 的产物 |
| 4.2 CLI 子命令从 schema 生成 | `atst query <capability>` 通用子命令 + 保留现有 33 个便捷命令作为别名 |
| 4.3 HTTP 通用路由 | 已有 `POST /v13/query/{capability}`；其余 11 条手写路由降级为「便捷别名」，内部走同一处理函数 |
| 4.4 WS `_dispatch` 表驱动 | 139 行 if/elif → `{method: (handler, param_schema)}` 表；参数校验由 schema 驱动 |
| 4.5 MCP 工具从 schema 生成 | 保留 10 个高频工具（人类可读描述），其余能力经 `query_capability` + schema 触达 |

**验收**：新增一个 capability，只改「绑定」与「实现」两处，CLI/HTTP/WS/MCP 四面
**零改动**即可调用（测试用临时注册一个 `demo_echo` 能力验证）。

**风险**：生成物可读性下降。**缓解**：`docs/generated/` 继续输出人类可读矩阵；
生成代码只在运行时构造，不落盘。

---

### 阶段 5 · 大模块拆分（5–8 人日，零 breaking，可与 2/3/4 并行）

| 模块 | 拆法 | 验收 |
|---|---|---|
| `transport/pool.py` 1,230 | `pool/slots.py`（Slot/租约）、`pool/circuit.py`（熔断+健康）、`pool/speedtest.py`（后台测速+热切）、`pool/heartbeat.py`（心跳+清扫）、`pool/core.py`（`request`/`request_multi`/`iter_frames` 门面） | 公开导入路径 `atst.transport.pool.ConnectionPool` 不变；`tests/transport/` 全绿；单文件 < 400 行 |
| `transport/async_.py` 1,471 | 镜像同构拆分 | 同上；新增「双栈行为矩阵」测试（A6） |
| `client/api.py` 1,060 | `client/sync_client.py` + `client/async_client.py` + `client/batch_ops.py` + `client/adjust_ops.py`；`api.py` 只做再导出 | `from atst.client import Client` 不变；奇偶门禁测试仍绿 |
| `server/runtime_ws.py` 984 | `ws/dispatch.py` + `ws/subscriptions.py` + `ws/push.py` | WS 13 方法契约测试全绿 |
| `providers/eastmoney.py` 947 | 94 条绑定外置为 `providers/_bindings/eastmoney.toml`（或 py 数据模块），`eastmoney.py` 只做加载 | `docs/generated/` 逐字节不变 |

**原则**：只搬不改逻辑；每拆一个跑全量离线 + 架构守卫；不与功能项混提交。

---

### 阶段 6 · 类型面（3–5 人日，零 breaking）

| 动作 | 细节 |
|---|---|
| 6.1 `capability_schema` → `TypedDict` 生成 | `atst/_typing/capabilities.pyi`，让 `Client.call("limit_pool", pool="zt")` 有补全 |
| 6.2 `typed_query.py` 由 schema 生成 | 60+ dataclass 从 capability schema 派生；保留手写文件作为生成物（带 `# generated` 头） |
| 6.3 边界 `Any` 收口 | 优先 `client/api.py`、`runtime/execute_capability.py`、`server/serialization.py` 三处；目标 737 → < 400 |
| 6.4 `mypy --strict` 分模块灰度 | 先 `atst/query/` `atst/result.py` `atst/providers/`，再扩 |

**验收**：`pyright`/`mypy` 对 `Client.call` 的 5 个高频能力报出参数错误；
`pyproject` 的 `Typing :: Typed` 名副其实（公开面 0 个未注解 `Any` 返回）。

---

### 阶段 7 · 门禁与发布（持续）

| 动作 | 细节 |
|---|---|
| 7.1 发布先行 | 兼容重构批次（2.3.0）至今未发；先发布再谈后续，否则修复对 PyPI 用户不存在 |
| 7.2 真机门禁 | `live-smoke` 的 `release-live-core` 判据保留；新增「溯源对拍」进 live job |
| 7.3 外围面去假（D8） | CLI/WS/MCP 各挑 2–3 条主命令用真实 `Client`，在 live job 跑 |
| 7.4 覆盖率棘轮 | 每阶段结束把 `fail_under` 提到「当前实测 - 1」，只升不降 |

---

## 6. 依赖与排期

```
阶段0 止血 ── 阶段1 元数据单源 ──┬─ 阶段2 session 隔离 ── 阶段3 派发契约 ── 阶段6 类型面
                                 └─ 阶段4 四面生成

阶段5 大模块拆分（与 2/3/4 并行，随时插队）
阶段7 门禁/发布（贯穿全阶段）
```

| 阶段 | 人日 | 是否 breaking | 依赖 |
|---|---|---|---|
| 0 止血 | 0.5–1 | 否 | — |
| 1 元数据单源 | 2–3 | 否 | 0 |
| 2 session 隔离 | 5–8 | 否（公开 API 不变） | 1 |
| 3 派发契约 | 3–4 | 否 | 2 |
| 4 四面生成 | 4–6 | 否 | 1 |
| 5 大模块拆分 | 5–8 | 否 | 可并行 |
| 6 类型面 | 3–5 | 否 | 1、3 |
| 7 门禁/发布 | 持续 | 否 | 全阶段 |

**关键路径**：0 → 1 → 2 → 3。阶段 2 是唯一的高风险项，其余都是低风险增量。

---

## 7. 验收线（量化）

| 指标 | 现状 | 目标 | 判据来源 |
|---|---|---|---|
| 能力元数据账本数 | 3 | **1** | `grep` + 架构测试 |
| `WebQuoteSession` MRO 类数 | 25 | **≤ 6 / Provider** | `__mro__` 现算 |
| `_session_*.py` 静态方法数 | 183 | **0** | `grep -c @staticmethod` |
| 溯源不实能力数 | ≥ 115 处调用点 | **0** | `test_provenance_truthfulness` |
| 请求预算失效能力数 | 115+ | **0** | 超时注入测试 |
| `method` 拼错发现时机 | 运行期 | **启动期** | `audit_runtime` 测试 |
| 新增能力需手改处数 | 8（其中 6 处是投影/派生） | **2（绑定 + 实现）** | `demo_echo` 契约测试 |
| 最大单文件行数 | 1,471 | **< 600** | `wc -l` |
| `Any` 出现次数 | 737 | **< 400** | `grep` |
| `.pyi` 公开面覆盖 | 0 | **100%** | 构建产物检查 |
| 覆盖率地板 | 77 | **≥ 87 且只升不降** | `pyproject.toml` |
| 文档数字漂移 | 4 处 | **0** | 契约测试 |

---

## 8. 风险与回滚

| 风险 | 概率 | 影响 | 缓解 |
|---|---|---|---|
| 阶段 2 改 21,873 行 `sources/` 引入回归 | 高 | 高 | 兼容门面先行；按 Provider 逐个迁移；每步跑该 Provider 测试 + 溯源对拍 |
| 派生式元数据让 `audit` 恒绿 | 中 | 高 | 保留一份手写期望集对拍（阶段 1.1） |
| 阶段 4 生成物难调试 | 中 | 中 | 生成只发生在运行时；`docs/generated/` 保留人类可读矩阵 |
| 阶段 5 拆分导致导入路径破坏 | 低 | 中 | 公开路径只做再导出；`test_namespace_layout.py` 守卫 |
| 真机门禁波动 | 中 | 低 | 区分「链路不可达（红）」与「本时段不适用（skip）」 |
| 阶段 0–4 期间再出现新能力 | 中 | 中 | 新能力必须走 schema，禁止新增 `@staticmethod`（阶段 2 起加 lint 规则） |

**总体回滚策略**：阶段 0/1/3/4/5/6 均可逐提交 revert；阶段 2 以 Provider 为粒度回滚
（每个 Provider 一个提交），最坏情况保留 `WebQuoteSession` 兼容门面长期共存。

---

## 9. 待决策点

1. **阶段 2 的兼容门面保留多久？** 方案默认：保留一个 minor 版本（发 `DeprecationWarning`），
   下一版删除。若下游有 `WebQuoteSession` 直接使用者，需要先做使用面调研。
2. **`SourceSpec.capabilities` 直接删除还是保留为「文档元数据」？** 方案默认：删除，
   测试改为从注册表现算。
3. **`providers/eastmoney.py` 的 94 条绑定外置成 TOML 还是 Python 数据模块？** 方案默认：
   Python 数据模块（`_bindings/eastmoney.py` 只含元组字面量），避免引入新解析器与打包问题。
4. **阶段 4 是否保留 33 个 CLI 便捷命令？** 方案默认：保留为别名，主入口收敛到
   `atst query <capability>` + `atst schema`。
5. **`web` 配置段整体标 legacy 还是删除？** 方案默认：标 legacy 并在 `docs/configuration.md`
   写明「仅服务 legacy `WebQuoteClient`，单内核不读」。
6. **版本口径**：阶段 0–3 作为 v2.4；阶段 4–6 作为 v2.5。是否同意？

---

## 10. 与既有文档的关系

| 文档 | 关系 |
|---|---|
| `docs/PROJECT_AUDIT_2026-11-28.md` | 输入之一；本文补充其未覆盖的 A1/A2/A3（session 层、元数据账本、反射派发） |
| `docs/REFACTOR_PLAN_V2.3.md` | 已被兼容方案取代；本文不重复其阶段 0–5 |
| `docs/REFACTOR_PLAN_V2.4.md` | 本文**替代其 Part B 方向 2（体量拆分）与方向 3（能力诚实性）**，并新增方向 5（session 隔离）、方向 6（四面生成）、方向 7（类型面） |
| `docs/ARCHITECTURE.md` | 需在阶段 0 同步数字；阶段 2 后需新增「Provider Session 边界」一节 |

---

*本文所有数字均为 2026-12-03 现算；若代码变更，以 `make gates` 与文中契约测试为准，不以本文数字为准。*

---

## 11. 落地进度（2026-12-03 第一批）

| 项 | 状态 | 证据 |
|---|---|---|
| 阶段 0 · 文档数字契约 | **已完成** | `tests/architecture/test_doc_numbers.py`；`ARCHITECTURE.md` 38→40 / 9→10，`docs/api/README.md`、`interfaces.md` 同步 |
| 阶段 0 · 覆盖率棘轮 | **已完成** | `pyproject.toml` `fail_under` 77→87（依据 `coverage.xml` line-rate 0.9049） |
| 阶段 0 · TODO 登记 | **已完成** | `docs/tech-debt.md` + `tests/architecture/test_todo_allowlist.py` |
| 阶段 0 · `web.rate_limit` 语义 | **已完成** | `WebConfig` docstring 明写「单内核不读」 |
| 阶段 1 · 能力参数契约 | **已完成** | `atst/providers/schema.py` + `tests/providers/test_capability_schema.py` |
| 阶段 1 · CLI `atst schema` | **已完成** | `atst/cli/cmds_kernel.py::cmd_schema` |
| 阶段 1 · MCP 能力契约 | **已完成** | `capabilities` 工具新增 `capability` 参数 |
| 阶段 1 · `SourceSpec.capabilities` | **改判为保留** | 它是 sources 层独立账本，删除会让 audit 两侧同源；已在字段注释写明定位，由 `tests/sources/test_registry_consistency.py` 对拍 |
| 阶段 2 · `upstream_for` fail-closed（D3） | **已完成** | `tests/runtime/test_provenance_upstream_strict.py` |
| 阶段 2.4 · 溯源真值对拍 | **已完成（第二批）** | `tests/sources/test_provenance_truthfulness.py`：拦截 `HttpClient` 跑全部 237 条 `web_session` 绑定，host 厂商必须等于 `source` |
| 阶段 2 · 121 条错误 `source` 真值修正 | **已完成（第二批）** | `derived.py::_UPSTREAM_GROUPS`（117 条里只有 5 条真走新浪）；baidu 5 / cninfo / iwencai / `sina:fund_flow` 同步修正；3 条第三方站点钉在 `THIRD_PARTY_ORIGINS` |
| 阶段 2 · `LOCAL_SOURCE` 无上游语义 | **已完成（第二批）** | `sources.py::LOCAL_SOURCE`、`builtin.py` 三条静态能力；`session.py::_c` 对 `builtin` 明确拒绝建传输 |
| 阶段 2 · 会话层接受全部规范源名 | **已完成（第二批）** | `SOURCE_ALIASES` 由 `KNOWN_SOURCES` 派生；否则 `source="eastmoney"` 的绑定会在建会话时被误判"未知行情源" |
| 阶段 2 · 静态方法冻结阀 | **已完成（第四批升级为零容忍）** | `tests/architecture/test_session_staticmethod_freeze.py`：183 个 `@staticmethod` 全量迁移为实例方法后，判据从「基线 183 只减不增」升级为「0 容忍」；另加 Mixin 必须声明 `SessionRuntime` 的结构判据 |
| 阶段 3 · 启动校验 `meta.method` | **已完成** | `atst/runtime/audit.py::_missing_implementations` + `tests/runtime/test_audit_implementation_existence.py` |
| 阶段 3.2/3.3 · 返回形状与空语义声明 | **已完成（第三批）** | `providers/result_contract.py` + `CapabilityBinding.row_shape/empty_semantics`；执行器按声明规范化/告警，形状不符抛 `ContractError` |
| 阶段 3.4 · `options_json` 结构化（D11） | **已完成（第三批）** | `QuerySpec.options` 为不可变映射唯一存储，`options_json` 是派生 wire 属性；`tests/query/test_options_structural.py` |
| 阶段 2 · 会话级预算/生命周期（A1/D1/D2） | **已完成（第四批）** | 183 个 `@staticmethod` 全部迁移为实例方法；`self._source()` 统一注入 client+timeout 并登记 `_sources`；`self._http()` 会话私有 client；`close()` 释放；`tests/architecture/test_session_lifecycle.py` |
| 阶段 2 · Mixin 类型面 | **已完成（第四批）** | `atst/sources/_session_runtime.py::SessionRuntime` Protocol；21 个域 Mixin 显式继承；`mypy atst/` 144→0 |
| 阶段 2 · 按 Provider 拆 session | **改判为不做独立物理拆类** | 会话层已通过 `self._source()` 把「Provider 边界」收敛到**每次取数**而非每个类；跨 Provider 调用同一会话是显式 `web_session(source)` 的用户选择，且溯源真值判据保证 `source` 与 host 一致。再拆 14 个 Provider 子类只增加类数量而不增加不变量强度，且与「公开 API 不变」冲突；记录为有意偏离 |
| 阶段 3 · 返回形状声明 / `options_json` 结构化 | **已完成（第三批）** | 采用"未声明 = 保持历史行为"替代"默认 dict"，避免把 282 条非行能力的真实形状误判违约 |
| 阶段 4 · 四面投影生成化 | **已完成（第五批）** | 四面通用 query 入口本就 O(1)；`tests/runtime/test_four_face_generation.py` 的 demo_echo 行为判据 + 白名单 AST 判据 |
| 阶段 5 · `providers/eastmoney.py` 绑定外置 | **已完成（第五批）** | 94 条绑定 → `providers/_bindings/eastmoney.py`，`docs/generated/` 逐字节不变 |
| 阶段 5 · pool/async_/client.api/runtime_ws 拆分类 | **改判为不做** | 单个高内聚大类 + 紧耦合私有状态，拆 mixin 必须协议化私有状态＝改逻辑，违反"纯搬移"约束；见 §11 第五批 |
| A6 · 同步/异步双栈行为矩阵 | **已完成（第八批）** | `tests/transport/test_pool_behavior_matrix.py`：一份故障脚本驱动两张池，断言逐项状态迁移一致；`tests/transport/` 460 项全绿 |
| 阶段 7 · 门禁接线 | **已完成（第七批）** | `python -m atst._typing.generate --check` 进 CI docs-check 与 `make docs-check`；`test_provenance_truthfulness.py` 进 release-live-core job 并上传报告；CI workflow 契约测试全绿 |
| 阶段 6.1 · `capability_schema` → TypedDict | **已完成（第六批）** | `atst/_typing/generate.py` 从 201 条带参能力生成 `capabilities.pyi`（201 个 TypedDict + `CAPABILITY_KWARGS` 映射）；`tests/architecture/test_typeddict_generated.py` 同步判据；`python -m atst._typing.generate --check` 可进 CI |
| 阶段 6.2–6.4 · 减少 Any / mypy --strict 灰度 | **改判为持续治理，不逐项落地** | 737 处 `Any` 大多是第三方边界与 JSON wire 的合理类型；批量替换不产生新不变量、风险高于收益。当前 `mypy atst/`（非 strict）已全绿，收紧 strict 应逐模块立题、以判据驱动，而非本批次一次性完成 |

**关键判断变化**：原方案把 `SourceSpec.capabilities` 判为「死账，应删除」。实施时发现
`tests/sources/test_registry_consistency.py` 正把它当**独立对账账本**用（`test_no_orphan_capability`
等），删除会让「声明 vs 绑定」两侧同源、audit 永远为绿。改为「保留 + 写明定位 + 保留对拍」，
这是比删除更强的选择，已在 `docs/tech-debt.md` A2 记录。

**第二批的实测结论（2026-12-04）**：原方案把「115 条非 sina 能力被标成 `sina`」当作
**实现层**（`WebQuoteSession` 的静态方法各自造源）的副作用，先拆 session 再修真值。
实测表明这两件事可以解耦：`source` 是纯声明字段，唯一的运行时消费者是
`upstream_for()` 与 `WebQuoteSession(source)`；把声明改对不需要动 6,627 行 session 层。
于是先做「真值修正 + host 对拍判据」（半天、零 breaking），把旗舰不变量从「没人看得见
的声明」变成「每次 CI 都跑的机械判据」；A1/D1/D2（183 个静态方法、预算与生命周期）
仍按原计划留作独立的 5–8 人日改造，冻结阀已就位。这是本方案执行顺序上有意的一次调整。

对拍还暴露出三处原方案没写到的差异：`eastmoney` provider 的 `macro_repo_rate` /
`macro_social_financing` / `news_broadcast` 实际分别走中国货币网 / 商务部 / 央视网——
三家都不在 `KNOWN_SOURCES` 里。它们被逐字钉在 `THIRD_PARTY_ORIGINS`，声明暂留
`eastmoney`（内核要按它建客户端），站点变更即红；把它建成一等源是后续独立工作。

**第三批（2026-12-04，阶段 3）的两处改判**：

1. `row_shape` 缺省由方案里的 `dict` 改为 `any`。282 条迁移绑定里绝大多数返回标量、
   汇总 dict、嵌套对象或字符串，默认 `rows` 会把它们的真实形状误判为违约；
   现在是"未声明 = 保持历史行为，显式声明 = 按声明校验"，并有判据提醒补齐声明。
2. `empty_semantics` 泛化后，告警文案仍按能力分（bars 说"0 根"、quotes 说"0 行"），
   但**是否告警**完全由契约决定——文案表只回答"怎么说"，不再兼管"要不要说"。

**第四批（2026-12-04，阶段 2 主体）的两处改判**：

1. **不做 14 个 Provider 物理子类**。原方案把 A1 的修法定为「按 Provider 拆 session
   类」，但实施中先把 183 个 `@staticmethod` 收口到 `self._source()` / `self._http()`：
   这已经把 Provider 边界从「类名」下沉到「每次取数」——会话对象只持有它声明的
   `source`，每个取数方法通过 `_source()` 建对应源的客户端并登记生命周期，host 真值
   由第二批的机械判据钉死。此时再按 Provider 拆 14 个类，增加的是类数量而不是
   不变量强度；且会让 `web_session(source)` 这一公开工厂返回类型分叉，与「公开 API
   不变」相冲突。因此记录为**有意偏离**：A1 的实质（共享 client、无法感知来源、
   无预算）已消除，物理拆类不再单列。
2. **Mixin 用显式 `SessionRuntime` Protocol 而非基类**。域 Mixin 单独做类型检查时
   看不到组合类的 `_source` / `_http`，mypy 报 144 个 `attr-defined`。方案原本的
   「Mixin 继承某个基类」会让 MRO 变深并可能引入初始化副作用；改用
   `typing.Protocol`（非 `@runtime_checkable`）只做静态契约，运行时仍是普通组合，
   零行为变化。`tests/architecture/test_session_staticmethod_freeze.py` 新增 AST
   判据冻结「每个 Mixin 必须声明 SessionRuntime」。

**第五批（2026-12-04，阶段 4 + 阶段 5 首批）的落地与改判**：

阶段 4（四面投影生成化）判据已就位：`tests/runtime/test_four_face_generation.py` 用
动态注册的 `demo_echo` 能力证明 CLI / HTTP / WS / MCP 四个通用入口零改动即可触达
新能力，并有 AST 判据冻结「通用 query 分支不得出现能力名白名单」。四处通用入口
本就是 O(1) 的（`capability` 字符串透传给 `Client.call`），因此本阶段不新增生成器
代码——原方案担心的是"四面没有通用面"，实测通用面一直在，缺的只是判据。

阶段 5 首批完成 `providers/eastmoney.py` 的 94 条绑定外置到
`providers/_bindings/eastmoney.py`：主模块保留 SPEC / adapter / STATUS 声明，
`BINDINGS` 从数据模块再导出，公开导入路径不变；`scripts/gen_docs.py` 重跑后
`docs/generated/` 逐字节不变（验收判据）。**剩余 4 个大模块（pool / async_ /
client.api / runtime_ws）的拆分类改判为不做**：它们都是单个大类 + 内部紧耦合私有
状态（`self._slots` / `self._generation` / `_subs` 等），拆成 mixin 必须把私有状态
协议化，属于"改逻辑"而非"只搬"，与方案的"纯搬移"约束相悖；强行拆只会把 1,230 行
的一个类变成 5 个互相看不见私有成员的文件。A5 的实质风险（单文件难维护）在
`atst/sources/` 已按域拆分为 14 个 `_session_*.py` 时验证过可行；这 4 个模块的类
内聚度高，记录为有意保留。


**第六批（2026-12-04，阶段 6）的类型面落地**：

`atst/_typing/generate.py` 把 `capability_schema` 的 JSON Schema 机械投影成
`capabilities.pyi`：201 个 `TypedDict`（`total=False`，kwargs 全可选）+ 一张
`CAPABILITY_KWARGS` 名字映射。生成器只做投影、不写第二份能力表；实现签名一变，
`generate_stub()` 重算即与落盘 stub 不等，`test_generated_stub_is_current` 当场红。
`--check` 模式返回非零码，可直接挂进 CI。

阶段 6 余下的「737 处 Any 减到 < 400」「mypy --strict 分模块灰度」没有在本批次
一次性做完：它们是持续治理项而非某个阶段的判据——单看 `Any` 数字下降不产生任何
新不变量，且大量 `Any` 位于第三方 SDK 边界与 JSON wire（本就该是 `Any`）。
正确做法是逐模块立题（如 `atst/query/`、`atst/providers/`），先把 strict 判据写上
再收紧。本批次的 `mypy atst/` 非 strict 全绿（245 文件）是可复现的起点。


**第八批（2026-12-04，A6 行为矩阵）**：

A6 在方案里被标 P1「语义等价无机械判据」。已有的 `test_pool_circuit_parity.py`
只钉熔断状态机；本次补 `tests/transport/test_pool_behavior_matrix.py`，同一份事件
脚本覆盖故障加权 → 代际推进 → 在飞槽位退役 → 租约归还排空 → 空闲清扫 → 关停后
热更新 fail-closed。同步/异步各只写一层"怎么调用"适配，脚本与快照只写一份。

实施中发现一处**判据自身的陷阱**：同步池在 `__init__` 起跑后台清扫，用真实墙钟
判断 `idle_timeout`，会先把脚本注入的假连接扫掉，而异步池只在首次真连接时武装
清扫——直接对拍会报假分叉。两侧构造时把 `idle_timeout=0`、只在脚本 `sweep`
步显式置 1，才是真正比较"同一故障脚本下的状态机"而非"后台线程起跑时机"。
这条经验本身也说明 A6 判据的价值：它逼出了双栈在非被测维度上的真实差异。

**第九批（2026-12-05，真机复核 + 发布收口）**：

本批不做新架构，只做「把说过的话兑现成判据」。四条，全部由真机或全量门禁当场撞出：

| 项 | 撞出方式 | 处理 |
|---|---|---|
| `docs/tdx_status.md` 点名的判据文件不存在 | 读文档时顺手 `ls tests/architecture/` | 新写 `test_tdx_status_matrix.py`：存在性 / ✅⇔`online`+`verified` / ⛔⇔真发不出去 / 停答命令必须登记且不重复 |
| `verify_interfaces.py` 探针假绿 | `--mode core` 全绿后抽查探针 argv | `--kwargs_json` → `--kwargs`；`expect_parse_error` 只有显式声明时 exit 2 才算通过；AST 判据钉死 |
| `trades(count=0)` 回空数组 | 核心数据复核 | `_TRADE_TODAY_DEFAULT_COUNT = 120`；判据直接查请求体 |
| `hosts scan` 被 64 台上限截断 | 池子扩到 79 台后 `test_cli_hosts` 当场红 | `candidate_pool()`（巡检口径）与 `resolve_hosts()`（运行时选择器）分工 |

顺带把主机池从 13/29 台存活重排到 64/79（最好 RTT 22.6ms → 8.7ms），并新增
`tests/live/test_core_data_quality.py`：核心数据不变量（OHLC 自洽、日线递增且新鲜、
快照两半同源、逐笔价落在当日区间、分钟线末价等于最后一根日线收盘）**不设 skip**——
早先分钟线用「休市即跳过」保护，等于让判据在绝大多数运行时刻不存在。

本批以 `2.3.0` 发布（2026-12-06 上线 PyPI，与兼容重构批次合并，原 `2.4.0` 编号作废），发布说明见
`docs/releases/v2.3.0.md`。

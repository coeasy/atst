# atst v2.3 重构方案（2026-11-28）

> 输入：`docs/PROJECT_AUDIT_2026-11-28.md`（从零审计）与真机证据
> `reports/live_reaudit_2026-11-28.json`。目标版本 **v2.3**，用户已确认允许 breaking。
> 原则：**主干不推翻重写**——真机已经证明 quotes/bars/batch/复权/路由可用；重构只清理
> 「declared-but-dead」「契约不严密」「证据不足」三类问题，并坐实端到端验证。

## 0. 目标 / 非目标

**目标**
1. 公开面不再宣称走不通的能力（发现面、Client、CLI 三处一致）。
2. 内核唯一：composed 子调用不得绕过 executor；内层 meta/告警/预算不得丢失。
3. 协议置信度反映证据：未验证语义不得伪装为权威（`ok=True` + 0.9）。
4. 核心链真机验证进入 PR 门禁，而不是只靠定时任务。
5. 移除已完成废弃周期的 legacy async 栈，给出迁移路径。

**非目标**
- 不重写 transport / 协议解析器 / Web 适配器的主干结构（本轮真机全绿）。
- 不为「缺样本」的协议族编造 golden；没有真机证据的能力只能降级/下线，不能假装支持。
- 不改变公开查询契约（路由 / 字段保留 / K 线时间语义 / symbol 归一化）——这些已真机验证。

## 1. 分阶段实施

> 阶段编号即建议提交顺序；阶段 0 可在 v2.2.x 补丁发布，阶段 1–4 属 v2.3。

### 阶段 0：零 breaking 的正确性修复（v2.2.1 候选）

| 审计项 | 动作 | 涉及文件 | 验收判据 |
|---|---|---|---|
| P0-1 FLOAT32 写回 | 按 `price_encoding` 选择打包格式（uint32 vs `<f`），补自定义 YYYYMMDD+FLOAT32 档案的往返测试；不支持的时间编码继续显式拒绝 | `atst/sink/local_day.py:245-268`、`tests/sink/test_local_day.py` | 回归测试往返逐位一致；FLOAT32 分支不再 `struct.error` |
| P0-5 静默换源 | `history(source='sina', adjust=...)` 显式报错或把 `provenance.upstream=eastmoney` 写清；优先「显式来源不改写」 | `atst/sources/_session_market.py:432`、`tests/sources/` | 显式 source 与出数源一致的契约测试；原行为变更进 CHANGELOG |
| P0-6 fundgz 下线 | 把 404/HTML 两种下线信号统一映射 E7030，补真实 404 罐头 | `atst/sources/adapters_fund.py:208-213`、`atst/sources/_base_core.py:269-277` | 404 罐头能拿到 `SourceDeprecated` 而不是可重试 E7000 |
| P2-14 MCP 计数 | 文档 9 → 10，或建立计数契约测试 | `docs/api/README.md:124`、`tests/compatibility/` | 文档数与 `_tools_spec.py` 现算一致 |
| P2-16 fixture 漂移 | 回放 fixture 固定到显式样本目录/哈希，不再取「最新」 | `tests/client/test_request_chain_health.py:52-56` | 新增采集不会改变回放判据输入 |

**风险/回滚**：均为局部修复，逐项可独立 revert；P0-5 属行为变更，需 CHANGELOG 明写。

### 阶段 1：公开面去伪（v2.3 breaking #1）

| 审计项 | 动作 | 迁移路径 |
|---|---|---|
| P0-2 goods / ex / mac 五方法 | 从 `Client` / `TdxClient` / CLI goods 命令中移除或统一改为 `raw` 显式实验入口；发现面不再标 `alive`/`live=True` | 需要这些协议的调用方改用 `TdxClient` raw 传输面 + 自有解析；文档给出示例 |
| P0-2 `security_list` / `security_list_all` | 从发现面剔除或标 `offline` 且 CLI 报清晰 E1010；CLI `blocks` 死链移除 | 代码表改用本地 vipdoc 目录或 Web 源； migration 文档列替代接口 |
| P1-2 legacy async 栈 | 物理删除 `AsyncTdxClient` / `AsyncConnectionPool`（DeprecationWarning 已发过整个 2.2 周期），更新 wheel 契约测试与 39 个引用文件 | 统一迁移到 `AsyncClient`；提供 1:1 对照表 |
| 6 个 offline 目录名 | 在发现面显式 `offline` 且不可 execute，不再出现在「可用能力」计数里 | 无替代时如实标注不可达 |

**验收**：发现面 `capability_statuses()` 与 `capabilities()` 对每个名字自洽（`status=alive ⇒ 至少一条可执行绑定`）；wheel 契约测试更新后全绿；`tests/compatibility/test_offline_capability_honesty.py` 增强为「alive 必须可执行」的双向判据。
**风险/回滚**：breaking 面，必须在 v2.3 一次性完成；回滚只能整版回退到 v2.2.x，因此需先发迁移指南与升级说明。

### 阶段 2：内核唯一与溯源闭环（v2.3）

| 审计项 | 动作 | 涉及文件 |
|---|---|---|
| P0-4 composed 旁路 | `event_source="tdx"` 的资本变动改走 `executor.execute_subquery(...)`，继承预算/健康记账/溯源；删除私有 client 直调 | `atst/runtime/composed.py:175-176`、`atst/runtime/executor.py:221-233` |
| P0-4 meta/告警丢失 | 子查询结果保留 `.meta` 与 warnings，外层 `Provenance.upstream` 逐层合并；内层 sink 不再吞告警 | `composed.py:94,130`、`execute_composed.py:238`、`execute_capability.py:45-58` |
| P1-7 auto 语义分叉 | minute/trades/security_count/snapshot 统一走 `_execute_auto`，或显式声明「非跨源能力」并删掉误导性的 auto 默认值 | `atst/client/api.py:53-63,651-734`、`runtime/orchestration.py:196` |

**验收**：新增契约测试钉住（a）composed 子调用经过 executor spy；（b）内层 warning 出现在外层 `QueryResult.meta.warnings`；（c）auto 能力失败时有 `provenance.fallback` 或明确「不可跨源」状态。
**风险/回滚**：改动执行路径，需用全量离线 + 网络双门禁回归；可按三个子项分别提交，单项 revert 可行。

### 阶段 3：协议证据与置信度收口（v2.3，可能需要跨版本收集样本）

1. **置信度分级**（P0-3）：`registry.py:269` 对 `verified=False` 的 L2 不再给 0.9；引入 `confidence≈0.5` 的 `unverified` 态，`ParseResult.ok` 语义随之调整（仍可用但不可当权威）。
2. **0x000F 回声不符**：现状「告警 + 返回脏数据」（`_std7709_bars.py:33-61,438-440`）改为 strict 拒绝；补真机 golden 后才允许提升 tier。
3. **0x052D 指数位**：采集指数日线 golden（当前 0 样本），锁定 index 位与量纲修正；采不到就把 `index=True` 标为不支持。
4. **五档盘口**（P1-8）：要么实现 bid/ask 解析并用真样本锁定，要么从能力声明中删除盘口字段——不再让 `bid=[]/ask=[]` 静默出现。
5. **7727 / GOODS / MAC 族**（P1-8）：必须与阶段 1 的去伪一起收口——没有真机样本就只保留 raw 传输与文档标注，不宣称解析可用。
6. **sniffer 落盘**：默认关闭保持（性能），但为 `atst capture` 增加「未知 L2/L3 自动留样」opt-in，便于下次审计积累证据。

**验收**：`golden_audit --gate` 的 verified/L1 比例提升且每条 L1 有 real 样本；新增「verified=False ⇒ confidence < 0.7」判据；`0x000F` 回声不符在 strict 下抛错。
**风险/回滚**：行为变化集中在协议层，影响面广；分项开关（配置/参数）可先灰度再默认切换。

### 阶段 4：验证体系升级（v2.3 发布门禁）

1. **真机链入 PR**（P1-9）：把 `tests/live/test_tdx_core_chain.py` 的主机可达断言作为独立 CI job（非 blocking 的定时 job 保留作趋势）；休市日跳过盘中专属断言，但 quotes/bars/count/snapshot 必须真发包。
2. **Golden 多样性**：从 83% 合成改为「关键命令至少 N 份 real」；L1 判据从 ≥1 real 提高到按命令分级；fixture 按哈希固定（阶段 0 已做）。
3. **外围面去假**（P1-10）：CLI / WS / MCP 各挑 2–3 条主命令改用真实 `Client` + 网络标记（不在离线 PR 闸跑，但在 live job 跑），替换纯 fake 覆盖。
4. **WS 运维**（P1-11）：--port 生效、绑定地址可配、可选 token 鉴权与 TLS（默认关闭以保持兼容）；补多连接隔离测试。
5. **`.day` 原子写**（P1-12）：临时文件 + `os.replace` + 记录数校验，崩溃不留半条；补断电模拟测试。

**验收**：新增 CI job 在真机可用时通过、主站全体不可达时红；live job 有 JUnit 产物；WS 新增安全选项有契约测试。

### 阶段 5：文档与卫生（与以上阶段并行收尾）

- `docs/api/README.md` MCP 工具数现算（阶段 0 已做）；derived/builtin 代理 sina 的溯源语义写进 `docs/providers/derived.md`。
- `docs/migration/v2_3.md`：逐条列 breaking 项、替代接口、错误码变化。
- CHANGELOG v2.3 与 `docs/releases/v2.3.0.md` 必须覆盖 phased 变更；发布链 checkout/notes-file 契约继续沿用现有门禁。

## 2. 依赖关系与排期建议

```
阶段0（补丁） ──┐
                ├── 阶段1（去伪/breaking） ── 阶段2（内核/溯源） ── 阶段4（验证升级） ── v2.3
阶段3（证据） ──┘                              └── 阶段5（文档，贯穿）
```

- 阶段 1 必须在阶段 2 之前：先把「本来走不通」的面从公开契约里摘掉，避免内核改动把死链带进新路径。
- 阶段 3 的样本收集可与阶段 1/2 并行；采不到样本时按「降级/下线」结案，不无限期挂起。
- 阶段 4 依赖阶段 0 的 fixture 固定，否则真机门禁的输入会随新采集漂移。

## 3. v2.3 发布验收线

1. 离线门禁 14 项全绿（当前代码已具备）；覆盖率地板不得下调。
2. 发现面 honesty 判据：`alive ⇒ 可执行`，无 E9010/offline 能力混入。
3. 真机探针在交易日与非交易日分别跑一次：主干链路全通，盘中能力在交易时段通。
4. composed 子调用、内层 warning、auto fallback 三项各有专门的契约测试。
5. verified=False 的命令不再输出 `ok=True + confidence=0.9`；0x000F strict 拒绝回声不符。
6. 迁移指南覆盖全部 breaking 项；CHANGELOG / release note / 版本三处一致。

## 4. 风险与回滚

- **breaking 集中发布**：阶段 1 的删除不可逐条 revert 后又保持 v2.3 完整性；建议单独打 `v2.3.0-rc` tag 跑全链，确认后再正式发。
- **协议行为切换**：阶段 3 用参数/配置灰度，默认先保持旧行为一个补丁周期，再用 v2.3.1 切默认。
- **真机门禁波动**：主机不可达属于外部事件，门禁应区分「链路不可达（红）」与「能力本时段不适用（skip）」，避免用 skip 掩盖断链。

## 5. 待你确认的决策点

1. goods/ex/mac / `security_list` 这些走不通的公开面：**彻底删除**还是**保留 raw 实验入口**？（方案默认：从 Client/发现面删除，raw 传输面保留。）
2. legacy async 栈：本版直接物理删除，还是保留一个版本只发 DeprecationWarning 后删？（方案默认：v2.3 直接删。）
3. WS 鉴权/TLS：是否需要默认开启？默认方案是「可选、默认关」以保持现有部署兼容。
4. 真机门禁强度：主站全体不可达时让 PR 变红（方案默认）还是只告警？
5. v2.3 是否因为 breaking 直接升 **v3.0**？（方案默认：沿用 v2.3，因为公开查询契约不变，删除的是已废弃/不可达面。）

> 以上决策不改变方案主体；确认后按阶段顺序落地，每阶段单独提交并跑全量门禁。

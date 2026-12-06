# atst v2.3 收口与 v2.4 重构方案（合并版，2026-11-29）

> **编号变更（2026-12-05）**：本方案里的「v2.4」批次从未打 tag、从未上传 PyPI，与同样
> 未发布的 v2.3 兼容重构批次一起**以 `2.3.0` 发布**（2026-12-06 上线 PyPI）。文件名保留是为了让历史文档里的引用
> 不断链；阅读时把下文所有 `v2.4` / `2.4.0` 理解为「v2.3.0 里的架构复审批次」。
> 发布说明见 `docs/releases/v2.3.0.md`。

> 定位：**两份合一**——Part A 收口 v2.3 兼容重构批次的剩余阻塞项并完成发布；
> Part B 在同一文档内展开 v2.4 新规划。不推翻已落地的兼容重构（阶段 0–6，
> 提交 `3498e25`…`154c15e`），只在其上继续。
>
> 输入：`docs/PROJECT_AUDIT_2026-11-28.md`（从零审计）、
> `docs/PROJECT_REVIEW_AND_COMPATIBLE_REFACTOR.md`（兼容方案 + 落地记录）、
> `docs/REFACTOR_PLAN_V2.3.md`（破坏性口径，已被兼容方案取代）、
> 以及 2026-11-29 本轮独立现算（见 §1）。
>
> 授权口径：沿用已确认的 breaking 授权——**允许破坏「本来就走不通的公开面」**
> （capability 语义、三面入参/响应形状可改；门禁阈值不降）。已落地兼容重构
> 保持兼容；剩余项收口时，删除假能力 / 如实降级优先于维持假象。

## 1. 基线现算事实（2026-11-29，本机）

| 项 | 现算值 | 备注 |
|---|---|---|
| 代码基线 | `main@154c15e`，工作树干净 | CHANGELOG 2.3.0 批次已全部落地 |
| 版本 | `atst/_version.py` = 2.2.0；PyPI 最新 2.2.0 | CHANGELOG 2.3.0 标注「未发布」——**兼容重构批次已落地但从未发布** |
| 代码体量 | 238 个 `.py`，73,493 行；测试 353 个 `test_*.py` | |
| 能力发现面 | `capabilities()` = **217** 项；`capability_statuses()` = **212** 项 | **两接口能力集不一致**（本轮新发现，见 §3-R2） |
| 能力状态 | alive=195 / needs_verify=12 / offline=5 | offline：auction、block_quotes、minute_history、security_list_all、volume_price |
| 命令账本 | 85 条：online=75 / offline=9 / degraded=1；`verified=True` 仅 9 | |
| 0x000F 回声 | 不符时仅 `record_warning`（`_std7709_bars.py:56`），**strict 下不拒绝** | 兼容方案阶段 1 工作项，实际未落地 |
| 最大模块 | `transport/async_.py` 1471 行、`transport/pool.py` 1222、`client/api.py` 1060、`tools/capture.py` 990、`server/runtime_ws.py` 984 | |

## 2. 功能 / 架构 / 实现细节（结论摘要）

完整盘点见 `docs/PROJECT_AUDIT_2026-11-28.md` §1–§2 与
`docs/PROJECT_REVIEW_AND_COMPATIBLE_REFACTOR.md` §2–§3，此处只给结论：

- **功能**：TDX 二进制协议（7709 族）为底座的多 Provider 行情/财务查询库——
  quotes / bars / batch / snapshot / minute / trades / finance / security_count /
  capital_changes / adjusted_bars 十项核心能力，14 个 Provider（TDX + 本地
  vipdoc + 10 Web 源 + derived/builtin），投影到 CLI（33 命令）、HTTP（12 路由）、
  WS（13 方法）、MCP（10 工具）四个服务面，输出 DataFrame/Parquet/CSV/DuckDB，
  支持 `.day/.lc1/.lc5` 本地读写与复权计算。
- **架构**：`QuerySpec.build → QueryPlanner.compile → UnifiedRuntime →
  DirectProviderExecutor（DIRECT_BINDINGS 精确派发）→ TDX 协议栈 / Web 源 /
  本地 vipdoc → QueryResult(data + ResultMeta + Provenance)`。分层清晰，
  provider-first、规划期校验、结果身份校验、fail-closed 等不变量真实在守。
- **实现细节**：V2.3 兼容重构已修复 FLOAT32 写回、`.day` 原子写、显式选源、
  fundgz 404、composed 子查询旁路（全走 `execute_subquery`）、`Provenance.steps`、
  auto 统一、L2 置信度分级（1.0/0.9/0.5）、双异步长期分层、WS 可选 token/TLS、
  发布门禁 `release-live-core`。**主干不推翻重写**的判断维持不变。

## 3. 不合理之处（剩余 + 本轮新发现）

> 已修复项不再列出。以下按严重度排序；N 前缀为本轮新发现。

### P0（正确性 / 契约欺骗）

- **R1 · 0x000F 回声不符仍返回数据**：strict 下不拒绝（§1 现算）。错位块头
  的资本变动/财务记录可能被复权链消费。兼容方案阶段 1 明确列了此项但未落地。
- **R2 · 发现面两接口能力集不一致（N1）**：`capabilities()` 217 项 vs
  `capability_statuses()` 212 项；quotes/bars/snapshot/security_count/
  security_list 五个核心方法缺席状态面。调用方用状态面判断能力时会漏掉
  最核心的五项；「发现面 honesty」判据存在盲区。
- **R3 · 走不通的能力仍占公开面**：`security_list`（0x044D 无稳定记录宽度）、
  goods/ex/mac 五方法（缺真机样本，E9010 拦截）、`security_list_all`、
  0x0530 五档盘口（尾部布局未锁定，空列表冒充「未解码」）、0x052D 指数位
  （golden 零样本）。12 项 needs_verify 长期悬置。

### P1（高风险 / 运维）

- **R4 · 兼容重构批次未发布**：修复（FLOAT32 崩溃、原子写、静默换源等）只在
  git 里，PyPI 用户拿到的 2.2.0 仍带全部缺陷。落地与发布之间隔了整个批次。
- **R5 · 文档数字漂移再现（N2）**：落地记录写 alive=199/offline=6（总 217），
  本轮现算 alive=195/offline=5（总 212）——生成型数字没有计数契约测试钉住，
  同类漂移（MCP 9→10）刚修过又出现。
- **R6 · 大模块维护风险**：`transport/async_.py` 1471 行、`pool.py` 1222 行、
  `client/api.py` 1060 行；双异步已定长期维护口径，但拆分（连接/租约/心跳/
  重连/订阅分派）尚未做。
- **R7 · Web 数据质量语义未闭环**：北交 OHLC/量额零值无法区分「真实零值」与
  「字段缺失」；腾讯 qfq amount 全 0 已有告警但语义判定未做。

### P2（卫生）

- **R8 · 回放 fixture 取「最新」样本目录**（`test_request_chain_health.py`），
  新增采集会静默换输入——兼容方案阶段 0 列了但落地记录未提及，需核实。

## 4. 核心功能 / 主体链路判定（当前口径）

| 判定 | 结论 |
|---|---|
| 核心功能是否全部实现 | **否**。十项核心能力真机可用（2026-11-28 探针 33/35 OK）；但 `security_list`、goods/ex/mac 五方法、五档盘口、指数位 bars 仍走不通或无证据，12 项 needs_verify 悬置 |
| 主体链路是否全部贯通 | **主干贯通、支链不全**。quotes/bars/batch/snapshot/minute/trades/finance/security_count/capital_changes/adjusted_bars 端到端真机出数；composed 旁路已修；剩余断链 = R3 所列 + F10（8 主站读取超时，未判定贯通） |

## 5. Part A：v2.3 收口（先做，目标：真正发布 2.3.0）

### A1 · 发布 v2.3.0（最高优先）

已落地批次必须尽快发布，否则修复对 PyPI 用户不存在：

1. `__version__` 2.2.0 → 2.3.0（tag 时同步，沿用现有「版本跟 PyPI 事实」政策）。
2. `docs/releases/v2.3.0.md`（发布硬门禁），内容取自 CHANGELOG 2.3.0 批次。
3. 走 `wheels.yml` 27 作业发布链（含 `release-live-core` 前置、字节级复现、
   15 格安装矩阵、OIDC）。
4. 发布后核对 PyPI 最新版 = 2.3.0，README/quickstart 版本口径随之更新。

**验收**：PyPI 可安装 2.3.0；`pip install atst==2.3.0` 冒烟出数。

### A2 · 发现面一致性修复（R2，零 breaking）

`capabilities()` 与 `capability_statuses()` 必须覆盖同一能力集；五个核心方法
进入状态面（状态如实：quotes/bars/snapshot/security_count=alive，
security_list=offline）。补计数契约测试：两接口集合相等 + 文档数字由同一
脚本生成（一并解决 R5）。

**验收**：`len(capabilities()) == len(capability_statuses())` 且集合相等；
计数契约测试进 PR 门禁。

### A3 · 0x000F strict 收口（R1）

回声不符在 strict 下抛完整性错误；非 strict 保持告警 + 证据状态传到
`QueryResult.meta`。补真实错位 golden 在 strict 下无脏数据逃逸的判据。

### A4 · 剩余阻塞项按「采样 → 实现 / 如实降级」收口（R3）

逐项独立提交，禁止 synthetic 冒充真机：

| 项 | 路径 | 采不到样本时的结案 |
|---|---|---|
| security_list（0x044D） | 多主站多市场多页采集，与 security_count + 本地 vipdoc + Web 源对拍 | 保持 offline + 清晰 E1010，公开记录阻塞证据 |
| goods/ex/mac 五方法 | capture/sniffer 留真实请求响应，锁帧/字段/量纲后实现 parser，撤 `_guard_unverified_family` 闸 | 保持 needs_verify + 闸，不宣称可用 |
| 0x0530 五档 | 实现解析 + 真样本锁定；上游确实不返回则显式表达「未提供」 | 从字段声明中移除，不留空列表歧义 |
| 0x052D 指数位 | 采集指数日线 golden，锁 index 位与量纲 | `index=True` 标不支持 |

**验收**：每项要么有 real golden + live 证据后升 alive，要么如实降级并记录；
`verify_interfaces.py --strict-alive` 全绿。

## 6. Part B：v2.4 规划（四方向）

### 方向 1 · P0 数据正确性

1. 0x000F/0x0010 多市场真实布局核验（A3 延伸）。
2. 北交零值语义（R7）：原始报文对照，区分真实零值/字段缺失，缺失返回明确
   缺失或失败，不伪造完整数据。
3. F10 链路判定：8 主站读取超时需复测（交易日/不同时段），确认是外部下线
   还是实现缺陷；外部下线则如实标 offline。
4. 复权窗口外事件语义：现金红利近似因子处理已有告警，评估是否升 strict。

### 方向 2 · 体量与形状

1. 大模块内部拆分（公开导入路径不变，架构测试防回潮）：
   - `transport/async_.py`（1471）→ 连接状态 / 请求复用 / 心跳重连；
   - `transport/pool.py`（1222）→ 租约 / 心跳 / 主机热切；
   - `client/api.py`（1060）→ 按能力域分组。
2. 每步拆分跑全量离线门禁 + 架构测试；不与功能项混在同一提交。
3. 评估 `tools/capture.py`（990）与 `providers/eastmoney.py`（947）是否
   同批处理（低优先，按维护痛点决定，不为拆而拆）。

### 方向 3 · 能力诚实性

1. A2 的两接口一致性 + 计数契约（基础）。
2. 12 项 needs_verify 逐项给出终态：升 alive（需 real 证据）或降级
   offline/degraded，不无限期悬置；每项一个「采样 → 裁决」提交。
3. `alive ⇒ 可执行绑定 + 无 always-fail 闸 + 至少一条 live 证据` 判据
   扩展到 MCP/HTTP/WS 三面投影（当前只在 Client 面）。

### 方向 4 · 发布与分发

1. A1 完成 2.3.0 发布（前提）。
2. 发布节奏制度化：落地批次 ≤ 1 个版本周期内必须发布，避免「修复在 git 里
   睡觉」再现；CHANGELOG「未发布」批次超过阈值时 CI 提醒。
3. `release-live-core` 判据维持：alive 能力不接受 NETWORK/OFFLINE 当成功。
4. 架构复审批次若含 breaking（仅限走不通面），先发 `v2.3.0-rc` tag 跑全链再正式发——本批已并入 2.3.0，原 `v2.4.0` 编号作废。

## 6.5 落地记录（2026-11-29 第二轮，本轮已实施）

> 本轮目标「主体流程联通、无断链、无孤儿逻辑、无死循环、前后端贯通」。
> 全量离线测试（`-m "not network"`）通过；ruff / mypy 全绿。

| 项 | 状态 | 证据 |
|---|---|---|
| A2 发现面一致性（R2） | **已修复** | `capability_statuses()` 覆盖 217 项与 `capabilities()` 集合相等；新增契约测试 `test_the_status_surface_covers_the_public_capability_list` |
| A3 0x000F/0x0010 strict（R1） | **已修复** | `capital_changes` / `finance_info` 新增 `strict` 开关，回声不符抛 `IntegrityViolation`（fatal 不降级）；真实错位 golden 双判据（告警路径 + strict 拒绝路径） |
| R8 fixture 漂移 | **已修复** | 回放输入钉死到显式样本目录 `_PINNED_SAMPLES` |
| **R9 池锁内磁盘 I/O 全池死锁（新发现，P0）** | **已修复** | 后台测速线程曾在 `self._lock` 内调 `RankingStore().update()`（同步临时文件 + fsync + rename）；落盘被拖住时所有请求线程卡死等锁。真机复现：`test_whole_batch_failure_is_visible_in_errors` 无限挂起，faulthandler 栈显示两请求线程 + 测速线程全部等池锁。修复：排名持久化移出池锁。**该缺陷同时解释了此前全量测试 15 小时挂死零输出的现象** |
| 孤儿逻辑扫描 | **无有害孤儿** | AST 全仓扫描：`*Normalizer` 经装饰器注册、`*Query` 是公开 typed-query 面 dataclass |
| 死循环扫描 | **无死循环** | 全部 `while True` 有终止条件（步数上限/容量守卫/分页边界/终止原因） |
| 前后端贯通 | **贯通** | CLI/HTTP/WS/MCP 四面 + 十项核心能力链路测试全过（`test_request_chain_health` 28 项） |

剩余未做（需真机采样或发布授权，见 §5 A1/A4 与 §6）：A1 发布 2.3.0、A4 阻塞项采样收口、方向 1–4。

## 7. 排期与依赖

```
A1 发布 2.3.0 ──┐
A2 发现面一致 ──┼─ 可并行，均零 breaking
A3 0x000F strict ┘
        │
A4 阻塞项采样收口（采样可提前并行；每项独立提交）
        │
        ▼
v2.4：方向1 数据正确性 ── 方向3 能力诚实性（依赖 A2/A4）
      方向2 体量拆分（独立，随时可插队）
      方向4 发布制度（依赖 A1）
```

建议提交顺序：A1 → A2 → A3 → A4 逐项 → v2.4 各方向小步提交；
每步跑 `make gates` 全量门禁，覆盖率地板不下调。

## 8. 总体验收线

1. PyPI 最新 = 2.3.0（随后 v2.4 按同线发布）。
2. `capabilities()` 与 `capability_statuses()` 集合相等，计数契约测试在册。
3. 0x000F 回声不符 strict 下抛错，错位 golden 无脏数据逃逸。
4. needs_verify 12 项 + offline 5 项每项有终态（alive 有 real 证据 / 降级有记录），
   `--strict-alive` 全绿。
5. 离线门禁 14 项全绿，覆盖率 ≥ 88%；live 核心矩阵在 release commit 上通过。
6. 大模块拆分后公开导入路径不变，架构测试无回潮。

## 9. 风险与控制

| 风险 | 控制 |
|---|---|
| 0x044D/goods 族上游永久关闭，无法兑现实现 | 如实 offline + 公开阻塞证据；不静默换源伪装成功 |
| 发布链首次跑 2.3.0 出意外 | 先 `v2.3.0-rc` tag 全链演练；`docs/releases/v2.3.0.md` 是硬门禁 |
| strict 化 0x000F 影响既有消费方 | 行为变化进 CHANGELOG；非 strict 默认保持告警路径 |
| 大模块拆分引入回归 | 小步提交、公开导入不变、每步全量门禁 + 架构测试 |
| 采样受主站/时段波动 | 多主站多时段采集；live 报告区分外部波动与回归（已有 failure_classes） |

## 10. 待确认决策点

1. **A4 结案默认**：采不到样本的能力，默认「保持入口 + needs_verify/offline +
   阻塞记录」（本方案默认，与兼容口径一致）；是否改为直接删除公开面
   （breaking 授权允许）？
2. **v2.3.0 发布时机**：立即发（本方案默认，修复尽快可达）；还是等 A2/A3
   修完合并进 2.3.0 一起发？
3. **大模块拆分优先级**：方向 2 是进 v2.4 主线，还是作为填充任务按需做？
4. **F10 复测窗口**：需要你在交易日重跑一次 `f10_catalog` 探针确认链路状态，
   结果决定是修实现还是标 offline。

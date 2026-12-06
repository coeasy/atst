# 技术债务登记（2026-12）

> 口径：只登记**会影响行为或契约**的债务。风格偏好、重构愿望不进这张表。
> 每项必须有「证据位置 + 退出条件」，否则不叫债务，叫抱怨。
>
> 本文由 2026-12 架构复审建立，与 `docs/ARCHITECTURE_REVIEW_AND_REFACTOR_2026-12.md`
> 的 A/D 编号一一对应。

## 1. 代码内 TODO 的边界

全仓 `TODO` / `FIXME` 标记只剩**模板生成物**里的 6 处，且都落在
`atst/tools/codegen.py`、`atst/protocol/generic.py`、`atst/protocol/prober.py`、
`atst/transport/sniff.py` —— 它们提示的是「YAML 规范里字段布局待人工补全」，
不是未完成的实现。另有 `atst/tools/check_originality.py` 的正则字面量命中，
它是扫描器本身、不是债务。允许清单由 `tests/architecture/test_todo_allowlist.py`
钉住：新增一处清单外的 TODO 即红。

> `XXX` 出现在 URL 占位（`RPT_XXX` / `hkXXXXX`）里，不是债务标记，不参与判据。

## 2. 真实债务

| 编号 | 债务 | 证据 | 退出条件 | 状态 |
|---|---|---|---|---|
| A1 | Provider 隔离在 session 层失守：183 个 `@staticmethod` 各自造源 | `atst/sources/_session_*.py`；复审 §3 A1 | `grep -c @staticmethod atst/sources/_session_*.py` = 0（已达成）；Provider 边界下沉到 `_source()` 每次取数，物理拆类经实测判定为无增量不变量（见复审 §11 第四批） | 已完成（有意偏离物理拆类） |
| A2 | 能力元数据双写（BINDINGS 与 `_c(...)`），`SourceSpec.capabilities` 为独立异词汇账本 | `atst/providers/*.py`、`atst/sources/sources.py:170` | 通道能力由 BINDINGS 派生；`SourceSpec.capabilities` 保留为**独立对账账本**（删除会让 audit 两侧同源），由 `test_no_orphan_capability` 等机械对拍 | 已完成（保留独立账本 + 对拍判据；见复审 §11 关键判断变化） |
| A3 | 字符串反射派发无结构契约 | `atst/runtime/execute_capability.py:74-80` | 启动期校验 `meta.method` 存在性 + 返回形状声明（均已做） | 已完成 |
| A4 | 四面手工投影 O(4N) | `cli/parser.py`、`runtime_http.py`、`runtime_ws.py`、`_tools_spec.py` | 新增能力无需改四面通用入口 | 已完成（判据化；四面通用 query 本就 O(1)，`tests/runtime/test_four_face_generation.py` 的 demo_echo + AST 白名单判据；便捷命令保留显式别名） |
| A5 | 大模块职责过载 | `transport/pool.py` 1,230 行等 | 低风险数据外置先做；高内聚大类保留 | 部分（eastmoney 94 条绑定外置完成；pool/async_/client.api/runtime_ws 改判不拆，见复审 §11 第五批） |
| A6 | 同步/异步双栈语义等价无机械判据 | `transport/pool.py` vs `transport/async_.py` | 同一组故障注入，两侧断言相同状态迁移 | 已完成（第八批；`tests/transport/test_pool_behavior_matrix.py`：共享脚本覆盖故障加权/代际发布/租约退役/空闲清扫/关停，脚本不空转判据；原有 `test_pool_circuit_parity.py` 继续钉熔断机） |
| A7 | 类型面名不符实：0 个 `.pyi`、737 处 `Any` | `pyproject` 的 `Typing :: Typed` | `Client.call` 的 `TypedDict` 补全已做（201 条）；`Any` 收敛属持续治理，逐模块立题 | 部分（第六批生成 `.pyi`） |
| D1 | 静态方法绕过请求预算 | `_session_*.py` 不接收 `timeout` | `_source()` 注入 timeout；`tests/architecture/test_session_lifecycle.py` | 已完成（第四批） |
| D2 | 进程级共享 client 不可关闭 | `_session_market.py:73-94` | `_http()` 会话私有 client；`close()` 释放所有 `_sources`；测试注入缝由 `_injected_http()` 兼容 | 已完成（第四批） |
| D3 | 溯源 `upstream` 缺省回落 `sina`；**且 121 条绑定登记了错的源** | `execute_capability.py::upstream_for`、`atst/providers/derived.py` | 缺 `source` 抛 `CompatibilityError`；每条 `web_session` 绑定的 `source` 与实际出站 host 厂商对拍 | 已完成（第一批 fail-closed + 第二批真值修正与对拍） |
| D4 | 空结果判据按能力特判 | `executor.py:331-334` | `empty_semantics` 由 `ResultContract` 声明，专用告警文案表只决定"怎么说" | 已完成 |
| D8 | 外围面靠 Fake | `tests/unit/test_cli_runtime_handlers.py` 等 | CLI/WS/MCP 各有真实 Client 的 live 用例 | 部分（`tests/live/test_service_faces_live.py` 已在 release-live-core job） |
| D9 | `web.rate_limit` 死旋钮 | `config/schema.py:203` 零消费 | 不宣称生效（标 legacy 或删除） | 已完成（阶段 0；`WebConfig` docstring 明写「单内核不读」，真正在内核消费的是 `[rate_limit]` 段；复审 §11 阶段 0 行） |
| D11 | `QuerySpec.options_json` 字符串化 | `query/spec.py:244` | 结构化 `options: Mapping` 为唯一存储，JSON 串是派生 wire 属性 | 已完成 |
| D12 | 文档点名的判据文件**不存在**：`docs/tdx_status.md` 两处写「判据是 `tests/architecture/test_tdx_status_matrix.py`」，该文件从未创建 | `docs/tdx_status.md` §一、§一之二 | 文件存在，且矩阵表逐格对拍账本（存在性 / ✅⇔`online`+`verified` / ⛔⇔真发不出去 / 停答命令必须登记） | 已完成（2026-12-05） |
| D13 | 发布门禁探针**假绿**：`query:bars` 探针的 `--kwargs_json` 是不存在的 flag，argparse exit 2 被宽松判据当成 `OK` | `scripts/verify_interfaces.py` | flag 改 `--kwargs`；`expect_parse_error` 只有显式声明时 exit 2 才算通过；`tests/compatibility/test_interface_matrix_contract.py` 用 AST 钉死 | 已完成（2026-12-05） |
| D14 | `trades(count<=0)` 把 0 原样写进 0x0FC5 请求体，服务端照字面回 0 行，与「`count=0` → Provider 缺省」的契约相反 | `atst/client/_templates_standard.py` | `_TRADE_TODAY_DEFAULT_COUNT = 120` 兜底；`tests/client/test_trade_today_default_count.py` 直接查请求体 | 已完成（2026-12-05） |

## 3. 本轮已落地的契约

| 项 | 位置 | 判据 |
|---|---|---|
| 能力参数契约（JSON Schema） | `atst/providers/schema.py` | `tests/providers/test_capability_schema.py` |
| CLI `atst schema <capability>` | `atst/cli/cmds_kernel.py::cmd_schema` | 同上 + 手工冒烟 |
| MCP `capabilities` 带 `capability` 返回 schema | `atst/server/mcp/_tools_impl.py::_h_capabilities` | 手工冒烟 |
| 启动期校验 `meta.method` 存在性 | `atst/runtime/audit.py::_missing_implementations` | `tests/runtime/test_audit_implementation_existence.py` |
| 溯源缺来源 fail-closed | `atst/runtime/execute_capability.py::upstream_for` | `tests/runtime/test_provenance_upstream_strict.py` |
| 溯源**真值**对拍：host ↔ `source` 厂商 | `tests/sources/test_provenance_truthfulness.py`；`derived.py::_UPSTREAM_GROUPS`；`session.py::SOURCE_ALIASES` 规范源名 | 237 条 `web_session` 绑定全量实测：121 条错登记已修正（derived 117 / baidu 5→5 / cninfo / iwencai / sina:fund_flow / eastmoney 3 条第三方站点钉死） |
| `LOCAL_SOURCE` 无上游语义 | `sources.py::LOCAL_SOURCE`、`providers/builtin.py::_LOCAL` | 三条纯静态能力不许出站；改名不同步则 `source ∉ SOURCE_ALIASES` 判据即红 |
| 文档数字契约 | `tests/architecture/test_doc_numbers.py` | 改代码不改文档即红 |
| 会话级预算/生命周期 | `session.py::_source/_http/close`、`_session_runtime.py::SessionRuntime` | `tests/architecture/test_session_lifecycle.py`、`test_session_staticmethod_freeze.py`；`mypy atst/` 144→0 |
| 双栈行为矩阵（A6） | `tests/transport/test_pool_behavior_matrix.py` | 同一份故障脚本驱动同步/异步池，逐项比对熔断计数、代际号、租约/退役槽位、清扫结果、关停语义；`test_the_matrix_actually_walks_lease_retirement_and_sweep` 防止判据空转 |
| 结果形状/空语义声明 | `atst/providers/result_contract.py`、`CapabilityBinding.row_shape/empty_semantics` | `tests/runtime/test_result_contract.py`、`tests/runtime/test_canonical_rows.py` |
| `options` 结构化存储 | `atst/query/spec.py` | `tests/query/test_options_structural.py`、`tests/architecture/test_official_runtime_no_fallback.py::test_query_spec_options_are_structural` |
| 覆盖率地板 77 → 87 | `pyproject.toml [tool.coverage.report]` | 既有产物 `coverage.xml` line-rate 0.9049 |

## 4. 覆盖率地板政策

- 地板只升不降；每次提升必须引用一次**可复现的测量产物**（`coverage.xml` 的
  `line-rate`，或 CI 的 exact-head 报告）。
- 本次由 77 提到 87，依据是仓库内 `coverage.xml` 的 `line-rate="0.9049"`；
  留 3 个点余量给新增模块（`providers/schema.py`）的首轮覆盖。
- 下次提升点：阶段 4 四面投影生成化落地后重新测量，再 +1；
  阶段 2 的 session 隔离已落地（A1/D1/D2），需要一次新的 `coverage.xml` 实测再定地板。

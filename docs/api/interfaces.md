# 项目接口文档

> 本文件汇总 atst 的全部公开接口面（Public API Surface），按层次组织。
> 每个接口标注了导入路径、签名摘要与使用示例。

## 目录

- [1. 协议层客户端（TdxClient 族）](#1-协议层客户端tdxclient-族)
- [2. 统一内核层（Client + UnifiedRuntime）](#2-统一内核层client--unifiedruntime)
- [3. 服务面（Integration）](#3-服务面integration)
- [4. 数据落地（Output）](#4-数据落地output)
- [5. 流式订阅（Streaming）](#5-流式订阅streaming)
- [6. 域模型（Domain）](#6-域模型domain)
- [7. 工具链（Tools）](#7-工具链tools)
- [8. 可观测性与反馈（Observability / Feedback）](#8-可观测性与反馈observability--feedback)

---

## 1. 协议层客户端（TdxClient 族）

### TdxClient（同步）

```python
from atst.client import TdxClient
```

> 下表「已下线」不是编辑判断，而是命令账本（`atst/protocol/commands.py`）与
> `core._UNVERIFIED_STRUCTURED_BLOCK` 的现值：这些方法在客户端**主动不发**那条帧。
> 由 `tests/architecture/test_offline_capability_honesty.py` 逐行核对，改状态请改账本。

| 方法 | 签名 | 说明 |
|------|------|------|
| `bars` | `(symbol, *, period="day", count=320, start=0, market=None, index=None, as_format="dict", strict=False)` | K 线/分钟线；`count` > 800 时内部自动按 800 一页翻页。**返回按 `datetime` 升序**（`rows[0]` 最早、`rows[-1]` 最新，四张面一致）；`count` 是**上限**，标的上市时间不足时实际返回更少（短页即止，不补空行）；`index=` 缺省**按代码段自动推断**（与门面 `Client.bars` 同一份段表），因为指数 K 线每条记录尾部多 4 字节涨跌家数，这个位走反了整条记录流就错位——日期变成 `5243-00-00`、成交量变成 1e40，而第 1 条日期往往还对得上 |
| `quotes` | `(symbols, *, as_format="dict", strict=False)` | 实时行情快照（`0x0530` 逐只请求再汇总）；`strict=True` 时解析器自校验漂移的标的进失败袋（`IntegrityViolation`），不返回可疑行情 |
| `quotes_concurrent` | `(symbols, *, workers=8, as_format="dict")` | 并发批量行情 |
| `security_count` | `(market=0)` | 证券数量 |
| `finance_info` | `(symbol)` | 财务信息（结构与条数可用，**逐字段语义不保证**，F-37）。返回 143B 记录的类型化头（`float_shares`/`province`/`industry`/`updated_date`/`ipo_date`）+ 尾部 30 个 float32 的字段序映射（`FINANCE_INFO_FIELDS`）。请求体顺序 2026-10-21 修正，响应记录头与请求逐一相符 |
| `capital_changes` | `(symbol)` | 除权除息 / 股本变迁（`0x000F`）：口径与 `finance_info` 同格——条数可用、字段语义不保证，越域行会带 `field_out_of_domain` 告警。请求体顺序 2026-10-21 修正，块头回声不符即告警 |
| `minute_today` | `(symbol)` | 当日分时（`0x0537`）：**L1 精确解析**，2026-10-22 双市场 golden 锁定。请求体 `<H market><6s code><I 0>`（市场在前）；响应 leb128 差分，价格「基准+增量」（记录 0 绝对、其余相对记录 0），均价 `/10000`、价格 `/100`、成交量单位为手。**与 pytdx 的分歧**：pytdx 把 0x0537 当累加模型解，实测仅 2/240 条与 L1 的 0x052D 一分钟 K 线收盘价相符，本仓库模型 239/240 |
| `security_list` | `(market=0, start=0)` | 证券列表：**已下线**（0x044D 账本 offline，发包前抛 `CommandOffline`） |
| `export_security_list` | `(market=0, *, max_pages=100)` | 全市场代码表：**已下线**（随 `security_list`，抛 `CommandOffline`） |
| `minute_history` | `(symbol, date)` | 历史分时：**已下线**（0x0FB4 账本 offline，抛 `CommandOffline`） |
| `trade_today` | `(symbol, start=0, count=0)` | 当日逐笔成交（`0x0FC5`）：**L1 精确解析**，2026-10-22 双市场 golden 锁定。请求体 `<H market><6s code><H start><H count>`（市场在前，`start` 是自最新一笔向前回溯的偏移）；响应 leb128 差分，**价格逐笔累加**（与 0x0537 的「基准+增量」相反），`buyorsell` 取值域 0/1/2/5/8 原样透传。tick 标签是真实时钟分钟、K 线 bar 标签是区间末分钟（错一分钟），逐笔成交量按分钟汇总与一分钟 K 线 237/240 完全相符，3 条例外是集合竞价折叠且算术可验 |
| `block_quotes` | `(block_type=0, start=0)` | 板块行情：**已下线**（0x07E5 账本 offline，抛 `CommandOffline`） |
| `file_download` | `(symbol, filename, *, offset=0, length=0, max_packets=500, strict=False)` | 文件下载 |
| `auction_snapshot` | `(symbol)` | 集合竞价：**已下线**（0x056A 账本 offline，抛 `CommandOffline`） |
| `volume_price_dist` | `(symbol)` | 量价分布：**已下线**（0x051A 账本 offline，抛 `CommandOffline`） |
| `quotes_snapshot` | `(symbols)` | 批量行情快照（0x054C 账本 offline 但被放行，逐片**回退** 0x0530 ⇒ 可用） |
| `snapshot` | `(symbol, *, as_format="dict")` | 单只完整快照 |
| `request` | `(cmd, body, *, ctx=None, as_format="dict")` | 任意命令 → 解析行（L3 时只会看到空列表） |
| `request_result` | `(cmd, body, *, ctx=None) -> ParseResult` | 任意命令 → **完整**解析结果（`tier`/`confidence`/`raw`/`warnings` 都在这里，见 [食谱 06](../cookbook/06_custom_command.md)） |
| `open` | `(*, bestip=False, **speedtest_kwargs) -> Self` | 建连；`bestip=True` 先测速热更新主站池再返回。与 `close()` 组成 `with TdxClient() as client:` |
| `close` | `()` | 释放连接池（`with` 语句自动调用） |
| `bestip` | `(*, timeout=1.0, samples=1, max_workers=16, save_ranking=True, keep_failures=True)` | 运行时测速并热更新主站池 |

构造签名同样在这一格：`TdxClient(hosts=None, *, family="quotation", timeout=5.0, max_retries=3,
pool=None, **pool_kwargs)`。`pool_kwargs` 直通 `ConnectionPool`，所以并发旋钮是
`slots_per_host`；**没有 `pool_size` 这个参数**，写了在构造期就 `TypeError`。

### AsyncTdxClient（异步）

```python
from atst.client import AsyncTdxClient
```

与 TdxClient 签名镜像，所有方法为 `async def`。

心跳与空闲回收在异步面**不是"构造即起跑"**：`AsyncConnectionPool` 只在第一次真正握住一条
socket 时（`_get_conn_locked`）武装那条线程，`AsyncTdxClient.open()` 与 `async with pool`
都不武装它；同步池则在构造器里就武装。两边因此"从什么时候开始回收空闲槽位"差这一刻。
全包武装点唯一由 `tests/transport/test_async_sweeper_arm.py` 现扫核对。

### 多协议族客户端

| 类 | 导入路径 | 协议族 | 说明 |
|----|----------|--------|------|
| `GoodsClient` | `atst.client.sync` | GOODS (7727) | 商品/期货/期权/外汇 |
| `ExMarketClient` | `atst.client.sync` | EXTENDED (7727) | 港股/美股/期货/外汇 |
| `MacClient` | `atst.client.sync` | MAC | MAC 专属 |
| `F10Client` | `atst.client.sync` | F10 | F10 资料 |

### 命令账本查询面

```python
from atst.protocol.commands import (
    COMMANDS,
    CMD,
    by_family,
    by_status,
    cmd,
    get_command,
    unknown_command_ids,
)
```

账本（`atst/protocol/commands.py`）是「协议全覆盖」的登记表：85 行、5 协议族
（`quotation 39 / ex_quotation 17 / mac_quotation 16 / goods 11 / f10 2`）。它对外只有
这几个函数——**名单、规模数字、以及「每个名字都有用例真的在调」**这三件事由
`tests/architecture/test_ledger_public_surface.py` 与本表双向核对。

| 函数 | 签名 | 返回 | 口径 |
|------|------|------|------|
| `cmd` | `(name)` | `int` | 命令名 → 命令号。85 行的名字全局唯一，所以不需要族上下文；未登记名抛 `KeyError`，消息里带账本规模 |
| `get_command` | `(cmd, family=Family.STANDARD)` | `Command \| None` | `(族, 号)` → 账本行；未登记号返回 `None`，照旧交 L2 通用解析 + L3 原始透传，不丢包 |
| `by_family` | `(family)` | `Iterator[Command]` | 一族全部行，按命令号升序；未知族名得到空序列，不报错 |
| `by_status` | `(status, family=None)` | `list[Command]` | 按实测状态列全部行：`online` 75 / `offline` 9 / `degraded` 1。发包前的 fail-fast 读的是**单行的** `status`（`atst/client/core.py` 的 `_guard_offline` 走 `get_command`），本函数是"按状态列全部行"那一侧 |
| `unknown_command_ids` | `(family=Family.STANDARD)` | `list[Command]` | 语义未经 golden 校正（`verified=False`）的行：默认族 30 条、全账本 76 条。**返回行而不是裸命令号**，「unknown」也不等于「命令不存在」 |

账本查询面没有 `stats()` 与 `get_command_by_name()`：前者是按族聚合的计数字典，`atst/` 内
零读取点、唯一读者是它自己的测试；后者对 85 行做线性名字扫描，全包零调用、零测试。
名字 → 整行的需求由 `get_command(cmd(name), family)` 覆盖，用例逐行验证它给的是同一个对象。

### 工厂

```python
from atst.client import get_client

client = get_client("stock")  # TdxClient（缺省 kind，可不传）
client = get_client("goods")  # GoodsClient
client = get_client("ex")     # ExMarketClient
client = get_client("mac")    # MacClient
client = get_client("f10")    # F10Client
```

`get_client` 只认这 5 个 kind——判据是运行期读 `_CLIENT_REGISTRY`，不是抄一份名单：未知
kind 显式抛 `ValueError`（消息里带合法值全集），既不做大小写/空白归一，也不静默回落到
`TdxClient`，所以把 `"std"` 或 `"async"` 写进调用点会当场炸而不是拿到一个能用的对象。
**异步面不在这张表里**：异步传输客户端 `AsyncTdxClient` 由 `atst.client` 直接导出，
`atst.AsyncClient` 则是 `Client` 那套语义/运行时契约的异步门面（它内部持有一份 `Client`），
两者都不经本工厂构造。其余 kwargs 原样透传给对应类的 `__init__`。

### 交易面（TradeClient，只有库面且仅模拟）

`labs.trade` 是 0x1000 交易协议的独立面：帧编解码、密码混淆、查询类别词表和一台模拟券商
都在库里，但**只有库面**——CLI 的 33 支子命令、HTTP 的 12 路由、WS 的 13 方法、MCP 的 10 工具
都不挂它。这不是漏接线，是红线：本库不接真实券商，`SocketTransport.connect()` 一律抛
`TradingUnavailable` `[E4030]`。

```python
from labs.trade import TradeClient

with TradeClient() as c:                # 缺省 transport 是 SimTransport
    c.login("100001", "123456")         # DEFAULT_ACCOUNTS 里的演示账密
    c.buy("600519", 1000, quantity=100)  # 价格单位是「分」
    c.query_stocks()                    # 持仓
    c.query_shareholders()              # 股东代码（登录账号 + 账户名）
    c.query_deals()                     # 当日成交——只可能来自显式注入
```

七个查询出口里六个是 `query(category)` 的具名包装，与 `QUERY_CATEGORY_*` 常量一一对应：
`query_cash`、`query_stocks`、`query_orders`、`query_deals`、`query_cancelable`、
`query_shareholders`。`tests/labs/trade/test_client.py` 既逐条断言各自的返回形状，也逐条断言
"包装 == 按类别直查"。

**成交不在本库的范围内**：撮合发生在交易所，所以模拟券商不会自动把委托变成成交，只下过单时
`query_deals()` 恒为 `[]`（空表在这里是"确实没有成交"，不是查不到）。要看到成交必须显式注入
`c.transport.simulator.fill_order(order_id=1, qty=100, at="09:30:00")`，注入后成交、可撤单与
资金/持仓账本同步变化。类别号没写进模拟器账本（融资融券、新股申购等）时抛 `TradeError` 而不是
返回空表——"这类查不了"与"这类今天没有记录"在调用方看来必须是两个答案。

---

## 2. 统一内核层（Client + UnifiedRuntime）

### Client（唯一业务入口，同步）

```python
from atst import Client, AsyncClient
```

| 方法 | 签名摘要 | 说明 |
|------|----------|------|
| `bars` | `(symbol, *, provider=None, policy=None, period="day", count=320, start=0, adjustment="", adjust="", currentness="historical", strict=False, start_date="", end_date="", index=None)` | K 线；`adjust=` 是 `adjustment=` 的别名（canonical 非空时胜出）；复权仅 Web 源支持，tdx 会 E1010 fail-closed；`strict=True` 时结果携带任何数据瑕疵即抛 `TruncatedDataError`；`start_date`/`end_date` 是闭区间日期（见本节「日期区间」）；`period=` 收哪些写法见本文 §6「K 线周期拼写」一表；`index=` 是 `0x052D` 指数位，**缺省按代码段自动推断**（见本节「指数 K 线」）；**返回按 `datetime` 升序**（`rows[0]` 最早、`rows[-1]` 最新）；**默认 Provider 是 `tdx`**（`PROVIDERS.default_provider`，股票/指数/ETF/可转债通用；港美标的需显式 `provider="tencent"/"eastmoney"` 或 `provider="auto"`，北交所在 tdx 侧不可用）；回来 **0 根**时结果带 `bars_empty_result` 告警（tdx 的空桩走 `bars_empty_first_page`，带服务端声明数） |
| `quotes` | `(symbols, *, provider=None, policy=None, currentness="live", strict=False)` | 实时行情。`strict=True`（仅 tdx 路径生效）时解析器自校验（哨兵失配 / 成交额越界）发现字段漂移的标的直接判失败（`IntegrityViolation`），不返回"帧合法、值可疑"的行情——实测不存在代码 `sh999999` 的主站响应，回声匹配、载荷齐全，量能却荒谬 |
| `quotes_batch` | `(symbols, *, provider=None, currentness="live") -> BatchResult` | 逐 symbol 三态审计 |
| `snapshot` | `(symbol, *, provider="tdx", currentness="live")` | 盘口快照 |
| `minute` | `(symbol, *, provider="tdx", currentness="live")` | 当日分时。tdx 源（`0x0537`）**L1 精确解析**，2026-10-22 双市场 golden 锁定；另有 Web Provider：`tencent` / `eastmoney` / `baidu` |
| `trades` | `(symbol, *, provider="tdx", start=0, count=0, currentness="live")` | 逐笔成交。tdx 源（`0x0FC5`）**L1 精确解析**，2026-10-22 双市场 golden 锁定；Web 出路 `tencent` / `baidu` 按页取，写 `start` / `count` 会当场 `ValidationError` 而不是被丢掉 |
| `security_count` | `(*, market=0, provider="tdx", currentness="business")` | 证券数量 |
| `security_list` | `(*, market=0, start=0, provider="tdx", currentness="business")` | 证券列表分页：**已下线**，总是抛 `CommandOffline` |
| `adjusted_bars` | `(symbol, *, adjust="qfq", method="", period="day", count=320, start=0, provider="tdx", event_source="eastmoney", **kwargs)` | 复权 K 线一等公民方法：内部委托 `call("adjusted_bars")`，`method` 非空时胜过 `adjust`；完整口径见本节「复权 K 线（`adjusted_bars`）」 |
| `capital_changes` | `(symbol, **kwargs)` | 除权除息 / 股本变迁（`0x000F`）一等公民方法，委托 `call("capital_changes")` |
| `stream` | `(symbols, *, provider="tdx", interval=1.0, diff_only=False, max_queue=1024, on_quote=None, on_error=None) -> StatefulQuoteStream` | 流式订阅 |
| `execute` | `(spec: QuerySpec) -> QueryResult` | 通用面：任何 capability 同一入口 |
| `call` | `(capability, *args, provider=None, channel=None, currentness="business", **kwargs)` | 便捷通用入口 |
| `execute_with_policy` | `(spec, *, policy: FallbackPolicy) -> OrchestratedResult` | 显式跨源编排 |
| `typed` | `(query: CapabilityQuery, **kwargs) -> TypedQueryResult` | 冻结 dataclass 契约 → 强类型记录 |
| `capabilities` | `() -> tuple[str, ...]` | 能力发现面：**只有名字、没有可用性**，217 项的构成与发不出去的那几个见下节「能力发现面：只有名字，没有可用性」 |
| `capability_statuses` | `() -> dict[str, str]` | 全部迁移能力的 `{name: status}` 真值表（`alive`/`degraded`/`offline`/`needs_verify`）；与只覆盖内核集的 `core_capability_statuses` 互补，状态取自 `providers/ 声明聚合 + runtime/capability_contract.py` 的单一事实源 |
| `core_capability_statuses` | `() -> dict[str, dict[str, Any]]` | **本实例内核**的能力可用性真值表：逐内核方法区分「任意 Provider 可用」与「默认路径可用」（未注入执行器时默认路径为不可用），据此判断某能力今天是否真的发得出去 |
| `provider_health_status` | `() -> dict[str, dict[str, Any]]` | `provider="auto"` 的**降级名单**：`{provider: {code, age_s}}`，只列仍处 `[routing] auto_health_ttl` 窗口内的失败标记（读取时即复位过期项，与 `auto` 排序同一份）。与 `/v13/runtime/health` 的 `provider_health` 字段同源 |
| `close` | `()` | 收尾**本实例自建**的内核（`runtime=` 传进来的那份不碰）。默认内核跨调用不持有连接，所以它关的是"借来的东西"这一格所有权，不是连接池——见下节 |

`AsyncClient` 是同名异步镜像（`async with AsyncClient() as client: ...`）；
传 `policy=` 时 `bars/quotes` 返回 `OrchestratedResult` 而非 `QueryResult`。

**`provider="auto"`：显式自动选源**（判据 `tests/runtime/test_auto_provider.py`）。它是一个
**策略名**，不是 Provider——别名解析不适用于它。两种显式形态才生效：请求自己写
`provider="auto"`，或 `core.default_provider="auto"` 且本次没钉死 Provider。候选顺序每次
请求现算：能力面 operational 的 Provider → `[routing] auto_providers` 偏好 → 健康反馈沉底
（期内失败过的排到队尾，`auto_health_ttl` 秒后自动复位）。跨源出数**不静默**：结果带
`requested_provider="auto"` + `fallback` 的 Provenance，并附一条 `auto_provider_fallback`
瑕疵；全部候选失败抛 `AllSourcesExhausted`。钉死 Provider 的请求永远不经过这条路径——
provider-first 不变量不受影响。

```python
client.quotes("sh600519", provider="auto")      # 本次自动选源
client.quotes("sh600519", provider="tencent")   # 钉死：不经过自动选源
```

**`close()` 到底释放什么**（判据 `tests/runtime/test_close_chain_ownership.py`）：构造一个
`Client()` 之后进程的线程数增量为 0，它手里的执行器只有 `timeout` / `hosts` / `vipdoc_root` /
`config` / `_bindings` 五个值，内置执行器甚至没有 `close()` 这个方法——每次取数都是现场构造
家族客户端、`finally` 释放。因此
`close()` 真正兑现的是两件事：**注入执行器**（自带池或外设的那份）的收尾口子，以及
「谁造谁关」这条协议在 HTTP/WS/MCP 三张服务面上的统一落点。两件它**不**做的事：
不关你传进来的 `runtime`，也**不停止由本客户端 `stream()` 出来并已 `start()` 的流**——那条
worker 线程归持有流的人管，`stream.stop()` 才是它的收尾（实测：`close()` 之后线程照跑，
`stop()` 毫秒级返回；它是 daemon 线程，不会挂住进程退出，但订阅会在你看不见的地方继续跑）。

`currentness` 的缺省只有上表这一处：`Client.<方法>` 的签名与 `UnifiedRuntime.<方法>` 的缺省
逐字相等，`call`/`_call_core` 不再另立一份"谁能转、谁不能转"的名单（判据见
`tests/architecture/test_face_exposure_projection.py` 的
`test_core_dispatch_is_derived_not_recopied`）。四张服务面的泛型入口（`POST /v13/query/{capability}`、
WS `query`、MCP `query_capability`、CLI `query`）缺省都是 `business`，它的含义是"调用方没表态"，
此时内核看到的是这条能力自己的缺省口径（`bars`→`historical`、`security_*`→`business`、
其余→`live`）；要指定口径就直接点名它——显式写 `business` 与不写，在核心集上是同一个值。

`provider` / `channel` / `currentness` 是 `call` 自己的**关键字形参**（路由字段），不是能力入参。
四张泛型入口都把它们从各自的顶层位置取出后显式递交，因此它们**不允许**再出现在 `kwargs` 里：
同一个键两处都出现时 Python 会在调用表达式求值处抛裸 `TypeError`，四张面统一在这一步之前判死
（E1010 / HTTP 422 / JSON-RPC -32602），错误 `context.reserved_fields` 点出冲突的键名。要在泛型
入口上指定路由，写顶层字段（HTTP body 的 `provider`/`channel`/`currentness`、WS `params` 与 MCP
`arguments` 的同名键、CLI 的 `--provider`/`--channel`/`--currentness`）。

### 日期区间（`start_date` / `end_date`）

`bars` 的 `start_date` / `end_date` 是**闭区间**（`YYYY-MM-DD`），四张面同名同义：

```python
from atst import Client

with Client() as c:
    rows = c.bars("600519", count=400, start_date="2026-01-01", end_date="2026-03-31").data
```

协议侧只有"从最新往回数 `count` 根"这一种游标，没有服务端日期区间参数，所以区间是在取回的那一页
上裁的。请求了 `start_date` 而这一页最早的一根**仍晚于它**，说明区间更早的那一段根本没被取回来——此
时结果是一段被截断的区间，而不是"这些日期没有行情"。这两种说法对调用方是两回事，因此会记一条
`bars_range_uncovered` 告警（见 `docs/errors.md`）；`strict=True` 时它是一次失败。

四个面都能传：`Client.bars(..., start_date=, end_date=)`、CLI
`atst bars sh600519 --start-date 2026-01-01 --end-date 2026-03-31`、HTTP
`GET /v13/bars/600519?start_date=2026-01-01&end_date=2026-03-31`、WS `bars` 与 MCP `get_bars`
的同名字段。

### 指数 K 线（`index=` 与两条易错口径）

指数与股票共用命令 `0x052D`，但**记录布局不同**：指数每条记录尾部多 4 字节
（上涨家数 + 下跌家数）。这个差异由 `index=` 这个上下文位开关，`Client.bars` 缺省
**按代码段自动推断**（`sh000001` / `sz399001` / `sh000300` 判指数，判据是
`atst.universe.classify_with_index` 的段表——与 `atst universe` 同一份事实源），
正常使用不需要传它；只有"段表把某只代码判错了"时才显式覆盖：

```python
with Client() as c:
    rows = c.bars("sh000001", count=5).data          # 自动推断，带 up_count/down_count
    rows = c.bars("sh000001", count=5, index=False)  # 显式关掉（见下方警告）
```

推断发生在**三层**，不是只有一层：门面 `Client.bars`、执行器（`bars` /
`adjusted_bars` / `daily_enriched` 共用一个 K 线通路）、以及连接层
`TdxClient.bars` / `AsyncTdxClient.bars`。直连连接层（绕过门面自己拿 `TdxClient`）
同样自动推断——这一层曾经把缺省写死成 `False`，于是 `TdxClient.bars("sh000001")`
直连调用必然错位，而门面那条路是好的，两类调用各有一半故障。

**这个位不开会怎样**：解码器不消费那 4 字节，于是**下一条**记录的 `datetime` 从尾巴上
开始读——整条记录流从此错位。实测 `Client().bars("sh000001")` 取 3 根时返回
`10112-28-10` / `2026-10-08` / `428119-93-66`，成交量出现 1e40 量级。错位是混沌的
（LEB128 变长，偶尔会自己对齐回来），所以"3 根里 1 根是对的"比整页全错更难发现。
错位的行会被出口处的值域尺子逮住并发 `field_out_of_domain` 告警（见 `docs/errors.md`），
`strict=True` 时直接失败。

**成交量的单位也不同**（2026-10-13 实测，三家 cross-check）：

| 周期族 | 指数原始成交量 | 股票原始成交量 |
| --- | --- | --- |
| 日线及以上（`day`/`week`/`month`/`season`/`year`） | 按「手」 | `day` 按「股」、其余按「手」 |
| 分钟线（`1min`…`120min`） | **名义值**（恒等于成交额/100） | 按「股」 |

解析器已把日线族的指数成交量折算成「股」——修正后 `sh000001` 的 `amount/volume`
落在 15~17 元（沪市成交量加权均价的合理量级），修正前是 1549 元。分钟线那一格换不出
真实成交股数（乘 100 只会得到成交额本身），于是原样返回并发
`index_minute_volume_nominal` 告警；**指数要量请用日线**，或换 Web 源
（新浪/腾讯的指数成交量是「股」，但腾讯的指数 `amount` 恒为 0）。

**公司行为报表不覆盖指数**：东财 datacenter 报表按 6 位代码过滤、不带市场前缀，
`sh000001`（上证指数）与 `sz000001`（平安银行）因此撞码。指数没有分红、配股、估值、
股东户数、两融，这些能力对指数符号返回**空集**而不是撞码那只股票的数据。

### 复权 K 线（`adjusted_bars`）

`adjusted_bars` 是**组合能力**（`derived` Provider / `composed` 后端）：原始 K 线走选定的行情 Provider，
除权除息事件单独取，两份在 `atst/domain/adjust.py` 的 `AdjustEngine` 里合成因子。它是 217 项公开
能力中的一项，既可走一等公民方法，也可走通用入口：

```python
from atst import Client

with Client() as c:
    # 一等公民方法（adjust / method 是同一复权方式的两种拼法，method 优先）
    qfq = c.adjusted_bars("sh600519", adjust="qfq", count=320).data
    hfq = c.adjusted_bars("sh600519", adjust="hfq", count=320).data
    # 同一能力的通用入口写法
    same = c.call("adjusted_bars", "sh600519", method="qfq", count=320).data
```

| 面 | 调用形状 |
|----|----------|
| Python | `Client.adjusted_bars(symbol, adjust="qfq", …)` 或 `Client.call("adjusted_bars", symbol, method="qfq", …)` |
| CLI | `atst adjusted-bars sh600519 --method qfq --count 100` |
| HTTP | `POST /v13/query/adjusted_bars`，body `{"args":["600519"],"kwargs":{"method":"qfq","count":100}}` |
| WS | `{"method":"query","params":{"capability":"adjusted_bars","args":["600519"],"kwargs":{…}}}` |
| MCP | `query_capability`，`arguments={"capability":"adjusted_bars","args":["600519"],"kwargs":{…}}` |

入参：`method`（`qfq` 前复权 / `hfq` 后复权 / `fixed` 定点，须配 `anchor_date` / `none` 不复权）、
`period`（`day` / `week` / `month`——复权按日期定位因子，分钟级没有对应事件）、`count` / `start`
（游标）、`provider`（原始 K 线来源，缺省 `tdx`；**没有** `vipdoc_root` 时走 Provider 在线取数）、
`event_source`（缺省 `eastmoney`）、`events`（自带事件集，见下）。

**库里有两条互不等价的复权路径**，选错会得到不同结果：

| 路径 | 入口 | 因子从哪来 | 原始 K 线从哪来 | 关键约束 |
|---|---|---|---|---|
| 自算复权（推荐） | `Client.adjusted_bars()` / `call("adjusted_bars")` | `domain/adjust.py` 按事件本地算 | `provider=` 指定（可 `tdx` / 本地 vipdoc / Web） | 有 `event_source` / `events` 旋钮；支持 `hfq` / `fixed`；day/week/month |
| Web 服务端复权 | `Client.bars(..., adjust="qfq")` | 服务端按 `fqt` 参数算（eastmoney / tencent） | 只能是对应 Web 源 | `provider="tdx"` 会 **E1010 fail-closed**，不会静默给未复权数据；Sina 源显式拒绝 |

二者都合法，但不能混着比大小：自算路径的 `hfq` 因子会把历史价格放大到万元量级（贵州茅台实测
`7.39106838`），Web 服务端 `qfq` 则是把历史价格压到当前口径。复用同一口径请固定同一条路径。

**`events=` 的三种取值不是一回事**：不给（`None`）按 `event_source` 去取；给一张**空表** `[]` 就是
"不调整"，内核**不会**替你去拉一份回来；给非空表则用它、完全跳过在线取数。表里的行可以是
`CapitalChange` 模型、也可以是它的 dict 形状（列名同 `to_capital_changes`），两条路都过布局闸。

**事件源为什么默认东财**：TDX `0x000F`（除权除息）的请求体字节序在 2026-10-21 修过（旧实现代码在
前、服务端按市场在前解读，整条记录头错位）；修正后的 9 字节请求体与记录布局由
`tests/protocol/test_finance_capital_changes_layout.py` 用真机实测字节钉住，但命令账本仍标
`verified=False`（字段口径的正式收口待治理裁决），仓库里也没有该命令的 golden 样本。因此它仍不是
缺省事件源：`event_source="tdx"` 是显式 opt-in，且要过 `atst.domain.finance.reject_implausible_changes`
那道闸（对干净数据放行、对越域值 E1010 拒收）。东财 `dividend_history` 的列名（`BONUS_RATIO`
送股 / `IT_RATIO` 转增 / `PRETAX_BONUS_RMB` 每 10 股派息）已对拍。

**前收盘价**：复权因子的现金红利项需要前收盘价（`(P−D)/(1+S+R)` 那一支）。`AdjustEngine` 从复权序列
里**前一根 bar 的收盘**推出它，所以跨除权日的结果会计入派息；单根孤立 bar（没有前一根）退化为
`1+S+R`（后复权放大方向）并记一条 `adjust_prev_close_missing` 告警。

**窗口延伸（`hfq` / `fixed` 专有）**：后复权因子是 `∏ 1/k_d`，`d` 遍历**全部**事件日，包括窗口之前
的那些，而每个 `k_d` 都要事件日的前收盘价。窗口盖不住最早事件时，早期因子只能走降级口径，于是
**同一根 bar 在 `count=5` 与 `count=2000` 下复权结果不同**（不可复现的静默错）。因此 `hfq` / `fixed`
会把取数窗口**按倍数向后延伸**（×4，硬顶 20000 根），直到盖住最早事件或触到历史尽头；返回给调用方
的仍然只有它要的那 `count` 根。延伸取数失败时退回原窗口并记 `adjust_window_extend_failed`。
`qfq` **不延伸**——它归一到最后一根，窗口前的常数因子在归一化时约掉。`daily_enriched` 的 `hfq`
走同一条延伸逻辑（宽表是批量产物，同一根 bar 在不同批次的值必须一致）。

### 宽表日线（`daily_enriched`）

`daily_enriched` 是**组合能力**（`composed`）：日 K 线（可复权）+ 东财估值序列，按**交易日等值连接**
拼成一行一交易日的宽表。拼装是纯函数（`atst/domain/enrich.py`），不碰网络，因此口径可以被单测直接钉住。

```python
from atst import Client

with Client() as c:
    rows = c.call("daily_enriched", "600519", count=120, adjust="hfq").data
    # rows[0] is a dict  (24 columns)
```

| 面 | 调用形状 |
|----|----------|
| Python | `Client.call("daily_enriched", symbol, count=120, adjust="hfq")`（该能力无一等公民方法，只走通用入口） |
| CLI | `atst daily-enriched sh600519 --adjust hfq --count 120` |
| HTTP | `POST /v13/query/daily_enriched`，body `{"args":["600519"],"kwargs":{"adjust":"hfq","count":120}}` |
| WS | `{"method":"query","params":{"capability":"daily_enriched","args":["600519"],"kwargs":{…}}}` |
| MCP | `query_capability`，`arguments={"capability":"daily_enriched","args":["600519"],"kwargs":{…}}` |

**24 列**（顺序即列契约，见 `ENRICHED_FIELDS`）：`date` `open` `high` `low` `close` `pre_close`
`pct_chg` `amplitude` `volume` `amount` `turnover` `vol_ratio` `pe_ttm` `pb` `ps_ttm` `pcf_ocf_ttm`
`total_share` `float_share` `total_mv` `float_mv` `name` `is_st` `is_st_source` `vol_ratio_basis`。

入参：`count`（**单次上限 500**，见下）、`start`（游标）、`adjust`（`none` 缺省 / `qfq` / `hfq`——宽表是
"一段区间"的产物，没有单一锚点，故不开放 `fixed`）、`provider`（原始日 K 线来源，缺省 `tdx`；
`vipdoc_root` 配了就优先读本地文件）、`event_source`（除权除息事件来源，缺省 `eastmoney`，
与 `adjusted_bars` 同款双旋钮——`provider` 管**未复权 K 线**从哪来，`event_source` 管**事件**从哪来）。

**三条容易写错、写错也不报错的口径**（都写在 `atst/domain/enrich.py` 的模块 docstring 里，别处不得
另立一份）：

| 字段 | 口径 | 为什么必须标注 |
|------|------|----------------|
| `turnover` | `raw_volume / float_share × 100`。分子是**复权前**的成交量（股），分母是 `FREE_SHARES_A`（股） | 复权后的 `volume` 与历史流通股本不是同一尺度——`AdjustEngine` 把复权前的量留在 `bar.extra["raw_volume"]`，宽表读的是它 |
| `vol_ratio` | `raw_volume_t / mean(raw_volume_{t-5..t-1})`，**日频近似** | 真实量比是盘中概念（需要分钟数据），所以每行 `vol_ratio_basis` 恒为 `daily_approx`，不冒充盘中量比 |
| `is_st` | 简称**前缀**是否 `ST` / `*ST` / `SST` / `S*ST` | A 股没有免费的 `is_st` 历史基准日源，所以 `is_st_source` 恒为 `name_heuristic`；**拿不到简称时 `is_st` 是 `null` 而不是 `false`**（"不知道" ≠ "不是 ST"） |

`pre_close` 取窗口**前一根** K 线（不是当日 `open`、也不是循环里的前一根）；`pct_chg` / `amplitude`
以它为基准算百分数，`pre_close` 缺失或 ≤0 时两者都是 `null`（不拿 0 硬算）。估值按 `TRADE_DATE`
**等值连接**，不做 as-of 前向填充——前向填充就是把昨天的估值当今天用。

**无成交日一律 `null`，不报 `0`**：当日 0 成交时 `turnover` 与 `vol_ratio` 都是 `null`。零成交意味着
这两个指标**没有定义**，报 `0.0` 会被读成"只有正常水平的 0%"；量比的分母窗口里出现停牌日同样作废。
实测上游 TDX `bars` 在盘中未开盘时会回一根 `volume=0` 的**当日占位 bar**（`close` 沿用昨收），宽表会
如实把它带出来——所以早盘跑宽表看到末行全 `null` 是上游形状，不是缺数。同理，**没有简称**时
`is_st` 是 `null`、`is_st_source` 是 `unknown`。

**`count` 为什么卡在 500**：估值序列（东财 `RPT_VALUEANALYSIS_DET`）单页上限就是 500 个交易日。
超限**当场拒绝**（E1010）而不是静默截断——静默截断会让更早的行估值列全 `null`，调用方分不清
"这只票那时没有估值"和"我没取到"。更长区间请用 `start` 分段。

**`adjust="hfq"` 会向后延伸取数窗口**：后复权因子从史上第一个事件起累乘，窗口盖不住早期事件时
那批事件拿不到前收盘价，因子会随 `count` 变化（同一根 bar 短窗口/长窗口两个值）。延伸用倍数增长，
直到盖住最早事件或触到历史尽头；返回给调用方的仍只有它要的 `count` 行。延伸失败会记
`adjust_window_extend_failed` 告警（`adjusted_bars` 同一套语义）。

### 配股（`rights_issue`）

`rights_issue` 是东财数据中心 `RPT_IPO_ALLOTMENT` 的直读能力：`ex_dividend_date`（除权日）、
`rights_ratio_per_10`（每 10 股配股数）、`rights_price`（每股配股价）等。

它必须单独存在，因为 `dividend_history`（`RPT_SHAREBONUS_DET`）虽名为"分红送**配**"，实测**一条配股
都没有**。配股不进事件集，除权参考价 `(P−D+Pr·R)/(1+S+R)` 里的 `Pr·R` 就恒为 0，配股标的的复权因子
系统性偏小。`adjusted_bars` / `daily_enriched` 的默认事件源因此是**两路合成**：
`dividend_history` + `rights_issue`，按除权日**合成一天一条**（拆开会丢 `S·R` 交叉项）。

```python
c.call("rights_issue", "601398").data   # 工行 2010：0.45（10 配 0.45 股）/ 2.99 元 / 2010-11-24
```

绝大多数标的从未配股，服务端会回 `code=9201`（"返回数据为空"）——那是**正常回答**而不是故障，
该源显式接受空集（`allow_empty=True`）。

### 所属板块（`board_attribution`）

`board_attribution` 读东财 datacenter 静态报表 `RPT_F10_CORETHEME_BOARDTYPE`（F10 核心题材
「所属板块」），全量 31681 行 = 全市场个股 × 所属板块（行业 / 概念 / 地域 / 指数族）。
它补的是**「个股 → 归属过哪些板块」**这个方向，且比 push2 的 `stock_boards` 更稳——
后者走行情快照接口，受 push2 IP 级软限流影响；本能力是静态报表，没有那个面。

三个过滤维度**互斥**，按 `symbol` → `board_code` → `board_name` 取第一道（查询期不校验
「至少给一个」，请自己别传空）：

| 入参 | 语义 | 实测 |
|---|---|---|
| `symbol` | 个股 → 它归属的**全部**板块，按 `BOARD_RANK` 升序（rank 1 = 主营板块） | `sh600519` → 28 个 |
| `board_code` | 板块 → 成分。收 BK 码（`BK0896`）与 F10 数字码（`896`）两种形状 | `BK0896` → 41 只 |
| `board_name` | 板块中文名，人用入口 | `白酒` → 41 只 |

```python
c.call("board_attribution", symbol="sh600519").data      # 28 个板块，rank 1 = 食品饮料
c.call("board_attribution", board_code="BK0896").data    # 白酒板块 41 只成分
```

**这是当前快照，不是历史截面。** 报表里没有任何时间维度字段——`sortColumns=UPDATE_DATE` /
`TRADE_DATE` 实测都回 `code=9501 排序列不存在`，`SELECTED_BOARD_REASON`（入选原因）里那些
「2024年12月27日回复称…」是互动易 / 年报的**证据披露日**，不是加入板块日。东财 push2 的
`fs=b:BKxxxx`（`em_board_members`）同样忽略 `date` / `beg` / `end` 参数，同花顺概念成分的
ajax 要登录 cookie，i问财无 cookie 直接 403。**公开互联网没有历史板块成分接口**——要历史
只能每日落盘当前快照后本地反推（与 `is_st` / `name` 历史快照同一模式）。

指数按空集处理：这些报表按 6 位 `SECURITY_CODE` 过滤，`sh000001`（上证指数）会撞上
`sz000001`（平安银行），入口走 `report_code_for` 守卫，一次 HTTP 都不发。

字段即报表原始列名，不重命名、不补缺列：`SECUCODE` / `SECURITY_CODE` /
`SECURITY_NAME_ABBR` / `BOARD_CODE` / `BOARD_NAME` / `BOARD_RANK` / `IS_PRECISE` /
`NEW_BOARD_CODE`（BK 码，可回查 `em_board_members` 拉该板块当前成分）/
`DERIVE_BOARD_CODE`（BI 码）/ `BOARD_TYPE` / `BOARD_LEVEL` / `BOARD_YIELD` /
`SELECTED_BOARD_REASON`。后三格对多数行为空。

### 2026-10-14 补齐的一批 datacenter 报表能力

这一组都是东财 datacenter **静态报表**的具名入口（走 `corporate` 源，不吃 push2 的
IP 级软限流）。报表名全部真机实拉验证过——不是按命名惯例猜的。共用的入参语义：
`symbol` 按个股过滤（指数走 `report_code_for` 守卫返回空集）、`size` / `page`
分页（服务端单页上限 500）、`all_pages=True` 翻页拉全量（`max_pages` 耗尽仍满页时
发 `web_eastmoney_page_limit` 告警而不是静默截断）。

**事件与股本**

| 能力 | 报表 | 入参 | 口径与坑 |
|---|---|---|---|
| `suspension` | `RPT_CUSTOM_SUSPEND_DATA_INTERFACE` | **`date` 必填**（`YYYY-MM-DD`）、`market` | 维度是**交易日**不是个股——空 filter 服务端直接回 `9501 filter字段不能为空`；查某只股票的停牌史请拉多日后本地筛。实测 `2026-10-13`→17 条、`2024-04-26`→927 条 |
| `goodwill` | `RPT_GOODWILL_STOCKDETAILS` | `symbol` | **稀疏报表**：多数公司没商誉，空集是正常回答（600519 实测 0 行，002739 实测 3 行） |
| `goodwill_market` | `RPT_GOODWILL_MARKETSTATISTICS` | — | 市场级，按板块 × 报告期汇总，直接给商誉/净资产占比 |
| `seo` | `RPT_SEO_DETAIL` | `symbol` | 增发/再融资。与 `rights_issue`（配股）合起来才是完整股本扩张事件集。**没有可用日期排序列**（`NOTICE_DATE` / `ISSUE_START_DATE` / `UPDATE_DATE` 实测均回 `9501`），用服务端默认顺序 |
| `equity_structure` | `RPT_F10_EH_EQUITY` | `symbol` | 有限售/无限售/总股本及占比。算真实换手率要的**流通股本**在这张表里 |
| `holder_num_detail` | `RPT_HOLDERNUM_DET` | `symbol` | 股东户数**明细**（按报告期）。`holder_num` 只给最新一期，看趋势走这张 |

**资金与席位**

| 能力 | 报表 | 入参 | 口径与坑 |
|---|---|---|---|
| `org_seat_trades` | `RPT_ORGANIZATION_TRADE_DETAILS` | `symbol` | 龙虎榜里的「机构专用」席位，判断是机构在买还是游资在炒 |
| `connect_deals` | `RPT_MUTUAL_DEAL_HISTORY` | `mutual_type` | **南北双向都在这一张表**。实测编号语义：`001` 沪股通(北向)/`002` 沪市港股通(南向)/`003` 深股通(北向)/`004` 深市港股通(南向)/`005` 北向合计/`006` 南向合计。不传会混入反向数据 |
| `southbound_ranks` | `RPT_MUTUAL_STOCK_HOLDRANKS` | `symbol`（**港股**） | **这是港股通（南向）**，不是北向：实测全量样本 `SECUCODE` 后缀 100% 是 `.HK`、`MUTUAL_TYPE` 只有 002/004。A 股代码查它恒空。看北向（外资持 A 股）用 `northbound_hold` |
| `margin_daily` | `RPTA_WEB_MARGIN_DAILYTRADE` | — | 市场级两融每日汇总（融资/融券/两融余额），与 `margin`（个股明细）互补 |
| `block_trade_stats` | `RPT_BLOCKTRADE_STA` | `symbol` | 已按个股 × 日聚合的大宗统计（含折溢价率），与 `block_trades`（逐笔明细）互补 |

**宏观补齐**（全部市场级、按 `REPORT_DATE` 降序）

| 能力 | 报表 | 实测期数 |
|---|---|---|
| `macro_money_supply` | `RPT_ECONOMY_CURRENCY_SUPPLY` | 225（M0/M1/M2 含同比环比） |
| `macro_loan` | `RPT_ECONOMY_RMB_LOAN` | 225 |
| `macro_retail` | `RPT_ECONOMY_TOTAL_RETAIL` | 209 |
| `macro_asset_invest` | `RPT_ECONOMY_ASSET_INVEST` | 161 |
| `macro_industrial` | `RPT_ECONOMY_INDUS_GROW` | 205 |
| `macro_reserve_ratio` | `RPT_ECONOMY_DEPOSIT_RESERVE` | 58（大型/中小机构档） |
| `macro_forex_reserve` | `RPT_ECONOMY_GOLD_CURRENCY` | 225（外汇 + 黄金储备） |

### 能力发现面：只有名字，没有可用性

```python
from atst import Client

Client.capabilities()   # 217 项 capability 名，按字典序排好
```

发现面有三处出口，交付的都是**纯名字**：

| 出口 | 形状 | 状态字段 |
|------|------|----------|
| `Client.capabilities()` / `AsyncClient.capabilities()` | `tuple[str, ...]`，217 项 | 无 |
| `GET /v13/capabilities` | `{"capabilities": [...], "providers": {provider: {channel: [...]}}}` | 无 |
| WS `runtime.capabilities` | 同上，两份名单 | 无 |

名单的构成是一个可复算的恒等式：217 = 7 个内核直绑能力 ∪ 212 个 catalog 迁移能力，并且与
`PROVIDERS` 注册表（14 Provider × 60 channel）里出现过的能力名集合逐字相等。三处出口在形状上
就没有放 `available`/`offline` 的位置——条目类型清一色是 `str`（发现面只报名字，健康度
走独立面）。于是**「名字在名单里」只承诺"这条能力有实现、参数契约可校验"，不承诺
"调用会拿到数据"**。

能力健康度因此走**独立面** `Client.capability_statuses()`（`AsyncClient` 同名静态方法）：
返回 `{capability: status}`，取值 `alive` / `degraded` / `offline` / `needs_verify`。
它的单一事实源是 `providers/ 声明聚合 + runtime/capability_contract.py`：显式叠加（tdx 账本死名字标 `offline`、缺口补全能力标
`needs_verify`）∪ 注册表 `ChannelSpec.unavailable_capabilities` 派生的 `offline`（一个能力只有
**每个**归属 channel 都下线才判死）。`offline` 名字仍留在发现面（形状不变），但调用方
据 `capability_statuses()` 即可避开它们——这正是"名字 ≠ 可用性"那条口径的机器可读版本。

检索与描述走独立辅助 `atst.providers.discovery`，它**不是第四个发现面**：不发布新的名字集合，
也不改上面三处出口的 `tuple[str, ...]` 形状。`search_capabilities("龙虎榜")` 支持中文别名与
Provider 过滤，仍然只回名字；`describe_capability("longhu")` 才给出
status / Provider / Channel / default_provider / 中文别名：

```bash
atst capabilities --search 龙虎榜          # {"capabilities": ["longhu", ...]}
atst capabilities --describe longhu        # {"capability": {...}}
atst capabilities --status offline         # 只回离线能力名
atst schema longhu                         # 该能力的参数契约（JSON Schema，供 Agent 组装 --kwargs）
```

tdx 这条链上有 6 个名字一调就必然失败，全部踩在被账本判 `offline` 的命令上。下表由
`tests/architecture/test_offline_capability_honesty.py` 现推——名字集合、命令号、tdx 侧实现、
出路 Provider 四个字段全部来自「命令账本 + `client/core.py` 的 `_UNVERIFIED_STRUCTURED_BLOCK` +
`providers/ 声明聚合 + runtime/capability_contract.py` 绑定表 + `_t_*` 调用图」，在这里手抄一份过期数字过不了门禁。

| 发现名 | tdx 侧实现 | 命令号 | 为什么发不出去 / 一调即抛 | tdx 之外的出路 |
|--------|-----------|--------|---------------------------|----------------|
| `auction` | `auction_snapshot` | `0x056A` | 账本 offline（多主站实测无响应），抛 `CommandOffline` | 无——只有 tdx 声明它 |
| `block_quotes` | `block_quotes` | `0x07E5` | 账本 offline（多主站实测无响应），抛 `CommandOffline` | 无——只有 tdx 声明它 |
| `minute_history` | `minute_history` | `0x0FB4` | 账本 offline（多主站实测无响应），抛 `CommandOffline` | 无——只有 tdx 声明它 |
| `security_list` | `security_list` | `0x044D` | 账本 offline（多主站实测无响应），抛 `CommandOffline` | 无——只有 tdx 声明它 |
| `security_list_all` | `export_security_list` | `0x044D` | 自己不写命令号，经 `security_list` 的分页调用由传递闭包判出；账本 offline（多主站实测无响应），抛 `CommandOffline` | 无——只有 tdx 声明它 |
| `volume_price` | `volume_price_dist` | `0x051A` | 账本 offline（多主站实测无响应），抛 `CommandOffline` | 无——只有 tdx 声明它 |

> `minute` / `trades` 曾经在这张表里（`0x0537` / `0x0FC5` 的 request/parser 还是 inferred，
> 结构化 API 在发包前拦下）。2026-10-22 双市场 golden 锁定后两条命令升 L1、拦截集合清空，
> 这两个名字因此从「必然失败」里除名——但 tdx 之外的出路（`baidu` / `eastmoney` / `tencent`）
> 仍然在，Provider 面的选择没有变窄。

这张表只覆盖 tdx 命令账本管得到的 25 个名字（7 个内核直绑 + 18 个 tdx 客户端族 catalog 绑定）；
其余 192 个名字走 web 会话 / web adapter / channel adapter / composed 四类后端，不经过命令账本，
也就无从在这里判生死——它们的可用性由各自的 Provider 契约与 `tests/` 冒烟负责。一处显式登记的
解析盲区是 `f10`：`f10_client` 的分派按 capability 分岔（`runtime/executor.py` 里 `f10` 走
`client.download`、其余走 `client.catalog`），绑定表的 `method` 只是标签，所以这一格对不上实现；
门禁因此同时要求 F10 族账本里一条 offline/拦截命令都没有——哪天 F10 命令下线，这条断言当场红，
盲区不许变成漏报。

### UnifiedRuntime（唯一执行内核）

```python
from atst import UnifiedRuntime
from atst.runtime import KernelExecutor   # 执行面 Protocol（测试接缝）

runtime = UnifiedRuntime(
    default_provider="tdx", timeout=5.0, hosts=None, vipdoc_root=None,
    executor=None,      # 注入 KernelExecutor 实现即接管全部执行体
)
```

执行路径固定为一条：`QuerySpec → QueryPlanner.compile → QueryPlan →
executor.execute → QueryResult`。内核零缓存、不自动换源；`QueryResult.meta`
（`provider / channel / capability / fingerprint / provenance / warnings`）即审计凭据。
`warnings` 是本次结果携带的数据瑕疵清单（`WarningCode` + 一句人话，发射口只有
`atst/diagnostics.py` 一个）：空元组是"干净"这一判断的证据，三张服务面把它逐条写进
`meta.warnings`；`strict=True` 时内核改为在返回前抛 `TruncatedDataError`。

`quotes` 的失败形状与同族便捷方法共用一条判据：**全部**标的都失败即抛（断网时就是
`AllHostsUnreachable`，与 `bars` 同形），**部分**标的失败则照常返回已集到的行，并携带
一条 `quotes_partial_failure` 告警——于是 `strict=True` 能拒收一份不完整的答案。
"这只代码没有行情"与"根本连不上"在 wire 上不是同一个形状。

### QuerySpec / QueryPlan

```python
from atst import QuerySpec, QueryPlan

spec = QuerySpec.build(
    "bars", symbols="sh600519", period="day", count=80,
    provider=None, currentness="historical", deadline_ms=5000, options={},
)
```

`QuerySpec` 字段：`capability, symbols, provider, channel, period, count, start,
adjustment, currentness, deadline_ms, schema_version, options_json`。
`QueryPlan` 字段：`spec, provider, channel, fingerprint, budget`——`fingerprint` 是
`QueryFingerprint`（一次请求的稳定语义身份：`value` 为摘要、`canonical` 为参与摘要的那份
规范化载荷；内核把每个结果绑回产出它的那份 plan，并在序列化里原样发出它，但**请求路径上没有任何
地方读它去跳过一次 Provider 调用**——本库无缓存，它不是缓存键），`budget`
（`ExecutionBudget`）是 `deadline_ms` 的唯一载体，逐跳约束传输层超时；plan 上不再
另存 deadline、批量上限或 channel 布尔位，那些字段曾经无人读取。参数在规划期按
Provider 实现的**真实签名**校验，不合法即 `ValidationError` 且不发请求。

`deadline_ms` 不是硬取消：它约束的是**每一跳建立时**的超时上界（取配置值与剩余预算的
小者，预算见底则在建连之前抛 `ReadTimeout`），一跳已经发出请求后只能等它自己的 socket
超时回来，而 `[core] max_retries` 的重试在传输池内不再重读预算。所以总墙钟的上界是
"deadline + 最后一跳的容忍"，不是 deadline 本身。预算的作用域是**一次 `execute()`**：
`stream` 的每一拍轮询是一次独立请求，各拿各的预算，不共用一条总墙钟。

### FallbackPolicy / ProviderOrchestrator

```python
from atst import FallbackPolicy
from atst.runtime.orchestration import OrchestratedResult, ProviderAttempt

policy = FallbackPolicy(providers=("tdx", "tencent"))   # 或 FallbackPolicy.build("tdx", "tencent")
out = client.quotes("sh600519", policy=policy)
out.result      # QueryResult —— 第一个成功源的载荷
out.attempts    # tuple[ProviderAttempt(provider, status, code), ...]
```

跨源只在显式策略下发生；默认路径永不触发。

### BatchItem / BatchResult

```python
from atst import BatchItem, BatchResult
```

批量入口只有一个：`client.quotes_batch(symbols, ...)`（内核逐 symbol 直连同一
Provider，串行下发、无隐藏换源）。`BatchResult.items` 为 `{symbol: BatchItem}`，
`BatchItem.status ∈ {ok, missing, failed, not_attempted}`；另有 `errors`
（`ErrorEnvelope` 映射）、`requested`、`partial`、`status_counts`、`success`、
`failed`、`missing`。

三样都由内核那条循环**当场喂满**：`errors[symbol]` 取自逐只失败的原异常
（`to_error_envelope`），`requested` 是本次去重后的符号元组（含失败与缺失的那些），
`partial` 因此能表达"要了 3 只、只成 2 只"。

> 请求侧没有 `BatchSpec` 这一层信封（无别名）：批量展开事实只存在于内核那条循环里，
> 批量接口的形状由调用参数决定。

### CapabilityQuery 与 Domain Records

```python
from atst.typed_query import FundHoldingsQuery          # 60+ 冻结契约，10 领域基类
from atst.domain.records import FinancialRecord, FundRecord, BondRecord, NewsRecord
```

`client.typed(FundHoldingsQuery(code="000001"))` → `TypedQueryResult(data, capability)`。
Domain Record 族共 9 类：`Financial/Fund/Bond/News/Research/Option/MarketData/Search/Macro`。

### 溯源守卫与启动对账

```python
from atst.runtime.provenance import validate_runtime_provenance   # (identity, result) -> None
from atst.runtime.audit import audit_runtime                      # () -> RuntimeAuditReport
from atst import Provenance, ProvenanceKind                       # 结果溯源载荷
```

`validate_runtime_provenance` 在结果 provenance 与请求身份不一致时抛错（换源即抛）；
`audit_runtime()` 启动时对账 registry / catalog / `DIRECT_BINDINGS` 三方事实。

`ProvenanceKind` 只有一个成员 `DIRECT`：运行期不做结果缓存，也不回放、不合成，因此不存在
第二种出处可标。这不是注释而是门禁——`test_every_declared_provenance_kind_has_a_producer`
拿枚举成员名当分母、拿 `atst/` 里的具名构造点当分子做双向差集，加一个没有生产点的成员
当场变红。公开构造入口也只有 `Provenance.direct(plan)` 一个：它写死 `kind=DIRECT`、
`requested_provider=plan.provider`、`fallback=False`，而 `cache_tier` 停在 `None`
（8 个字段里唯一无生产者的一位，wire 上照原样输出，正因为调用方断言它恒为 `None`）。
`fallback=True` 是另一件事：它只可能由显式 `FallbackPolicy` 走到
`ProviderOrchestrator`（§ 上文）之后 `replace` 出来，与出处种类无关。

### Web 源登记（`atst.sources.sources.KNOWN_SOURCES`，34 个）

```python
from atst.sources.sources import KNOWN_SOURCES, SourceSpec   # 源名 → SourceSpec
```

这一张表是内核之外那张 **HTTP 适配器命名面**的唯一读者可见登记。三个地方吃的源名以它为准：
`docs/configuration.md` 的 `[web] enabled_sources` 与 `[web] rate_limit` 都要求键属于
`KNOWN_SOURCES`（文档过去只写了这句约束、从没列出合法取值），`WebQuoteSession` 的方法按
`summary` 那一列对应到源名，`atst.sources.normalize` 按 `SourceSpec` 的三个 scale 字段换算单位。

「接口告诫」一列是 `SourceSpec.notes` 原文，逐格对齐，不做二次抄写：单位坑（哪些源要 ×100、
哪些量是手/万元）、鉴权要求（Referer / cookie）、以及**已下线的端点**。下表与运行期登记表由
`tests/architecture/test_web_source_table.py` 双向对账（源名集合相等 + 摘要/能力/告诫三列逐格
相等），任何一格改代码不改文档即变红；生成方法见该文件。

| 源名 | 摘要 | 能力 | 接口告诫（`SourceSpec.notes`） |
|---|---|---|---|
| `sina` | 新浪财经实时行情（hq.sinajs.cn） | `quote` / `rank` / `all_market` | 必须带 Referer: https://finance.sina.com.cn；无 Referer 返回 403 |
| `tencent` | 腾讯财经实时行情（qt.gtimg.cn） | `quote` / `kline` / `minute_kline` / `minute` / `all_market` | 成交量单位为手、成交额单位为万元，必须归一化 |
| `eastmoney` | 东方财富行情（push2.eastmoney.com） | `quote` / `kline` / `rank` / `stock_boards` | 价格字段 f2/f3/f4 均为 ×100 整数；高频易触发 IP 封禁 |
| `jsl` | 集思录（可转债 / 分级基金 / ETF） | `bond` / `etf` | 部分接口需登录 cookie；限速严格 |
| `hk` | 港股实时行情（qt.gtimg.cn/q=hkXXXXX） | `quote` | 港股通标的；成交量单位为股；价格/成交额以港元(HKD)计，extra.currency 标记原生币种，库不做汇率换算 |
| `hk_sina` | 新浪港股实时行情（hq.sinajs.cn hk 前缀） | `quote` | SinaHkSource 为 SinaSource 子类，复用新浪港股 hq_str 解析；其 source_name 返回 'hk'（归一化走 HK 的 identity），量为股、额为元(HKD)，extra.currency='HKD'。需带 Referer 同 SINA。 |
| `us` | 美股实时行情（qt.gtimg.cn/q=usXXXXX） | `quote` | 美股（NYSE/NASDAQ）；成交量单位为股；价格/成交额以美元(USD)计，extra.currency 标记原生币种，库不做汇率换算 |
| `kline` | 日 K 线（腾讯 ifzq.gtimg.cn / 东财 push2his） | `kline` | 日 K 线历史数据 |
| `boc` | 中国银行外汇牌价 | `fx` | 汇率数据，非行情 |
| `news` | 新浪个股新闻（vCB_AllNewsStock.php） | `news` | 个股新闻列表（标题/链接/时间）；A 股覆盖最全，港股/美股可能为空；新浪新闻 JSON 接口已失效，改采稳定 HTML 资讯页 |
| `minute_kline` | 分钟 K 线（腾讯 ifzq.gtimg.cn mkline） | `kline` / `minute_kline` | 1/5/15/30/60 分钟 K 线，**仅 A 股**（港股/美股 mkline 返回空，直连会抛错）。港股/美股分钟 K 线走东财 push2his（EastmoneyHistoryKlineSource），WebQuoteSession.klines/minute_klines 已按市场自动路由。 |
| `minute` | 当日分时（腾讯 web.ifzq.gtimg.cn minute/query） | `minute` | 当日 1 分钟分时（价格/均价/成交量）。接口累计量为「手」，解析层 MinuteSource 已 ×100 到股；量口径统一由解析层内联处理，normalizer 为 identity（不二次缩放）。 |
| `suggest` | 证券代码联想搜索（新浪 smartbox） | `suggest` | 输入拼音/汉字/代码片段 → 候选证券列表 |
| `ticks` | 逐笔成交明细（腾讯 stock.gtimg.cn detail） | `tick` | 每页条数以 atst.sources.ticks.TICKS_PER_PAGE 为单一事实源（勿在此复写具体数字）；p 为页码（0 起）。量单位手、额单位元 |
| `trends` | 当日分时成交（东财 push2his trends2） | `tick` / `minute` | 1 分钟粒度，含均价；iscr=0 不复权、ndays=1 当日 |
| `global` | 外盘期货 / 外汇（腾讯 qt.gtimg.cn hf_ 前缀） | `quote` / `global` | 纽约原油/黄金、伦铜、布伦特原油等；字段为定长 14 列 |
| `market_stat` | 大盘统计（腾讯 qt.gtimg.cn s_ 前缀） | `quote` / `stat` | s_sh000001 形式；返回点数、涨跌额、涨跌幅、成交量(手)、成交额(万元) |
| `rank` | 通用排行（东财 push2 clist） | `rank` | fs 决定市场（m:0+t:6 深A 等），fid 决定排序字段；高频易断连 |
| `fund_flow` | 资金流（东财 ulist.np 实时 / fflow/kline 历史） | `fund_flow` | 主力=超大单+大单；占比字段 f184/f69/f75/f81/f87 为 ×100 整数 |
| `limit_pool` | 涨停 / 跌停 / 炸板池（东财 push2ex） | `limit_pool` | date 为 YYYYMMDD；非交易日返回空池。本源输出为 dict 列表，解析层已按 1/1000 直接换算，不调用 normalize_quote |
| `northbound` | 沪深港通资金（东财 kamt） | `fund_flow` / `northbound` | 金额单位为万元；status=3 表示已收盘 |
| `corporate` | 基本面与公司行为（东财 datacenter-web 报表族） | `corporate` / `ipo` | F10/公告/研报/股东/大宗/解禁/业绩/IPO 申购日历/所属板块/停复牌/商誉/增发/股本结构/股东户数明细/机构席位/沪深港通成交/港股通持股/两融每日/宏观（货币供应量·贷款·社零·固投·工业增加值·存准·外储）；报表名错误返回 code=9501 |
| `longhu` | 龙虎榜每日个股榜（东财 datacenter-web RPT_DMSK_TS_STOCKNEW） | `longhu` | 主力净流入=超大单净+大单净(元)；TRADE_DATE 过滤须用完整'YYYY-MM-DD 00:00:00' 字面值，否则 9201 空数据；机构席位/营业部买卖子报表名已失效(9501)，本源仅取每日上榜个股汇总 |
| `sina_fund_flow` | 新浪资金流历史（个股 ssl_qsfx_zjlrqs / 板块 ssl_bkzj_zjlrqs） | `fund_flow` / `history` | 净额(元)/换手率(%)等均为原生单位，normalizer 为 identity；必须带 page/num/sort 三参数，缺省会返回全历史(约 1MB)；板块代码用 SinaIndustryBoardSource 的 new_xxx 体系（旧 hangye_ZLxx 体系已停更，最新数据停留在 2020 年） |
| `wencai` | i问财自然语言选股（www.iwencai.com load-data） | `wencai` | 自然语言选股（如“连板3板以上”）；hexin-v cookie 由调用方注入（参数 cookie= 或环境变量 ATST_WENCAI_COOKIE），atst 不依赖任何第三方 cookie 中继服务；缺 cookie 时在 fetch 阶段抛 WebSourceError（构造不拦截，便于罐头测试）；返回 title+rows zip 后的 list[dict] |
| `stock_changes` | 盘中异动池（东财 push2ex getAllStockChanges） | `stock_changes` | 20 类异动枚举（火箭发射/大笔买入/60日新高…，2026-09 实测验证）；输出为 dict 列表（time/code/name/change_type/metrics），metrics 为异动指标数值列表（含义随类型不同，不强行归一）；非交易时段返回空 allstock 为合法状态 |
| `hot_rank` | 股吧个股人气榜（东财 emappdata stockrank，POST JSON） | `hot_rank` | 人气排名榜（rk 当前名次 + rc 较上期变动）；榜单仅含排名与代码，不含行情字段，如需行情请以返回 symbol 回查 quotes；globalId 由本库生成（uuid4），appId 沿用页面公开参数 |
| `baidu` | 百度财经（finance.pae.baidu.com selfselect） | `kline` / `minute` / `tick` / `quote` / `valuation_history` | 仅 A 股（stockType=ab）。坑：K 线 kline.volume 实为成交额(元)、kline.amount 实为成交量(手)，解析层须交换映射（volume=amount×100, amount=volume）；分时 amount 为含'万'字符串，优先用 oriAmount(元)。股市通历史图表可取总市值、PE(TTM/静态)、PB、市现率；值保留源端单位，不含股息率/流通股本历史。非官方接口，随时可能改版/下线；不提供 fund_flow（2026-05 起下线）。 |
| `fund` | 东财基金（天天基金：历史净值 / 实时估值 / 基金列表） | `fund_nav_history` / `fund_estimate` / `fund_list` | 数据型源（list[dict]/dict），不参与行情降级链；历史净值需 Referer http://fundf10.eastmoney.com/（适配器内置）；基金列表为全量 js 数组（约 2.7 万条，数 MB）。**实时估值已下线**：fundgz jsonp 接口 2026 年实测返回 404 页面，fetch_estimate 显式抛 SourceDeprecated。 |
| `margin` | 东财融资融券个股明细（datacenter-web RPTA_WEB_RZRQ_GGMX） | `margin` | 数据型源（list[dict]），不参与行情降级链；仅两融标的（非标的个股空列表）；DATE 倒序单页/翻页均可；金额单位元（RZYE 融资余额/RZMRE 融资买入/RZJME 融资净买/RQYE 融券余额/RZRQYE 两融余额），RZYEZB 为融资余额占流通市值比(%)。 |
| `index_cons` | 东财指数成分股（datacenter-web RPT_INDEX_TS_COMPONENT） | `index_constituents` | 数据型源（list[dict]），不参与行情降级链；TYPE 为指数族过滤（2026-09 与中证官网 XLS 交叉验证 5 族 jaccard=1.0）；单页上限 500，中证1000/中证2000 等大指数自动分页拉全量；weight 仅部分指数族提供（沪深300/上证50/中证500/科创50 有值）。 |
| `cninfo` | 巨潮资讯网法定披露公告（www.cninfo.com.cn） | `announcements` | POST 表单到 /new/hisAnnouncement/query；column 决定板块（szse 深主板+创业板 / sse 沪市 / hke 港交所）。webapi.cninfo.com.cn 那套（p_info3015 等）需 token，未采用。 |
| `ths` | 同花顺涨停池 / 板块归属 / 人气榜（10jqka） | `limit_pool` `theme_attribution` `concept_members` `hot_rank` | data.10jqka.com.cn/dataapi/limit_up/{limit_up_pool,block_top}（涨停池/板块归属）；dq.10jqka.com.cn/fuyao/hot_list_data（人气榜）。需 Referer。 |
| `wallstreet` | 华尔街见闻快讯（api-one.wallstcn.com） | `breaking_news` | GET /apiv1/content/lives?channel=global-channel；仅该频道稳定返回，macro-channel 实测为空，故只挂 breaking_news 一个能力。 |

---

### V6 L3 新增源的调用口径（cninfo / ths / wallstreet）

2026-10-02 真机验证后新增的 7 个能力。它们与 `quotes`/`bars` 这类核心能力的关键差别
是：**返回的是 `dict` 列表，不是 `Quote`/`Bar` 对象**——公告、快讯、板块归属没有
「开盘价/成交量」可言，硬套行情模型只会把语义挤没。调用前先看这一节，别按行情的
形状去接。

| 能力 | 默认 Provider | 入参 | 返回 | 标的是否必填 |
| --- | --- | --- | --- | --- |
| `announcements` | `derived` | `symbol?`, `limit`, `start_date`, `end_date` | 公告列表（含 PDF 直链） | 可选（不给取深市全市场） |
| `hk_announcements` | `cninfo` | `symbol?`, `limit`, `start_date`, `end_date` | 港交所公告列表 | 可选 |
| `limit_pool` | `derived` | `symbol?`, `date`, `limit` | 涨停池个股 | 可选（给了只留该股） |
| `theme_attribution` | `ths` | `symbol?`, `date`, `limit` | 涨停板块聚合（含成分股） | 可选（给板块代码只留该板块） |
| `concept_members` | `ths` | `symbol?`, `date`, `limit` | 板块成分股（摊平）（板块代码→该板块成分股；股票代码→该股所属板块；不给→全市场截断） | 可选 |
| `hot_rank` | `derived` | `symbol?`, `limit` | 人气榜（热度值/排名） | 可选 |
| `breaking_news` | `wallstreet` | `limit`, `channel` | 全球快讯 | **不接受**（见下） |

四条容易踩的口径：

1. **`breaking_news` 不接受标的。** 快讯没有「某只股票的快讯」这一说，上游也没有按
   标的分流的频道。传 `symbol` 会在契约层被拒（`E1010`），而不是被静默忽略——静默忽略
   会让调用方以为自己筛过了。
2. **`limit_pool` / `hot_rank` / `theme_attribution` / `concept_members` 的 `symbol`
   是本地筛，不是服务端过滤。** 上游没有按标的过滤的参数，实现是先取回全量再按代码比对。
   语义正确，但**不要**指望它省流量；想省就自己缓存结果。`symbol` 以位置参数首参
   （`c.call("concept_members", "885431", ...)`）或 `symbol=` 关键字
   （`c.call("concept_members", symbol="885431", ...)`）传入，CLI/HTTP/WS/Python 四面同义——
   统一经内核 `options["args"/"kwargs"]` 落到适配器，不以语义载荷另走一套。
3. **`announcements` 带标的时，巨潮要求 `stock=代码,orgId`。** 适配器会先打一次代码联想
   拿 `orgId`（进程内记住这个映射，只记这一项元数据）；查不到就直接报错，而不是发一个
   「注定返回 0 条」的请求——那会把「查不到这家公司」伪装成「这家公司没有公告」。
4. **`concept_members` 的 `symbol` 分三种语义（ths 板块归属源独有）。** 传**板块代码**
   （如 `885431`）→ 返回该板块的成分股（按 `block_code` 过滤）；传**股票代码**（如 `600519`）
   → 返回该股所属的所有板块（按 `code` 过滤）；**不传** → 全市场板块成分股，并按 `limit`
   截断（上游 `block_top` 忽略 `limit`，本地兜底）。此前传板块代码会返回空列表属断链，
   已在 v1.1.0 修复，回归测试见 `tests/sources/test_v6_new_sources.py`。

```python
from atst import Client

c = Client()

# 公告：带标的 / 全市场 / 港交所
c.call("announcements", "600519", provider="cninfo", limit=5)
c.call("announcements", provider="cninfo", limit=5)
c.call("hk_announcements", limit=5)

# 涨停池：全市场，或只问一只股今天涨停了吗
c.call("limit_pool", provider="ths", limit=10)
c.call("limit_pool", "600131", provider="ths")

# 板块归属与成分股
c.call("theme_attribution", provider="ths", limit=5)
c.call("concept_members", "885431", provider="ths", limit=20)

# 人气榜与快讯
c.call("hot_rank", provider="ths", limit=10)
c.call("breaking_news", limit=5)
```

CLI 与 HTTP 面走同一个能力名，无需另记命令：

```bash
atst query breaking_news              # 通用能力执行口
atst capabilities | grep breaking     # 确认它在发现面里
```

```
GET /v13/query/breaking_news
GET /v13/capabilities
```

---

## 3. 服务面（Integration）

四个服务面的数据命令全部委托同一个 `Client`（含 `stream`：CLI 不自己构造流）。CLI 另有
6 个直连传输层命令（`probe`/`goods`/`f10`/`blocks`/`list`/`quotes-snapshot`，落点口径见 §3 CLI 表），
不经内核——它们是协议诊断面，不是第二套能力执行路径（口径见 `atst/cli/runtime_commands.py`
的模块 docstring，守卫是 `test_service_faces_never_import_the_web_layer` 与
`test_service_faces_never_build_a_stream_themselves`）。

"不经内核"不等于"不看配置"：这 6 支命令的连接参数出自
`atst.cli._common._transport_kwargs`，而它调的就是内核那一条
`atst.transport.pool.pool_settings_from_config`，所以 `[hosts] servers` / `[hosts]
slots_per_host` / `[core] timeout` / `[core] max_retries` / `[core]
heartbeat_interval` / `[rate_limit]` / `[security] use_tls` 在直连命令与主链路上是同一套
读数；显式 `--host` / `--timeout` 只赢它自己那一格。六支直连命令一律用
`get_client(...)` 构造、再把客户端整体交进 `atst.cli._common.family_client` 那道保护区：
客户端交进去时池与心跳线程已经起跑，块体无论正常返回还是抛错都 `close()` 一次。保护区只
管释放、不管构造，为的是让 `with family_client(get_client("goods", …)) as c` 之后的 `c`
仍是 `GoodsClient`——把 kind 传进保护区里再查注册表，返回类型就塌成 `Any`，工厂那五道
`@overload` 在 CLI 面等于白设。两格判据分别是
`tests/architecture/test_cli_connection_contract.py` 与
`tests/architecture/test_client_family_transport.py` 的第 5 件事（射程是整个 `atst/`，
不只执行器）。

三张 wire 面（HTTP REST、WebSocket JSON-RPC、MCP stdio）对**未声明的请求字段**口径一致：
一律当场拒绝，不存在「收下但无人读」的第三种下场。
白名单就是各面自己那份声明，不是第二份抄件——HTTP 查询串 = 路由签名本身，HTTP body 与 WS `params`
= `atst/server/wire_fields.py` 里的两份名单，MCP `arguments` = 该工具的 `inputSchema`
（9 张 schema 都写着 `additionalProperties: false`，且这条声明被真实执行）。拒绝的落点是 HTTP
`422`（`E1010` / `ValidationError`）与 JSON-RPC `-32602`；人读的那句话与机读侧的
`context.unknown_fields` 都点名被拒的那个键。判据见 `tests/runtime/test_wire_declared_fields.py`
（名单与分派读取点求差 + 三面逐路由 / 逐方法 / 逐工具真打一遍）。

> **破坏性变更口径**：此前多余的查询串参数与 body / `params` / `arguments` 键会被静默忽略并照常
> 返回 200 或 result，现在开始被拒。客户端追加的缓存穿透参数（`_=1700000000` 一类）同样会被拒——
> 路由签名没声明它，它也就不改变任何行为。

### 整数入参的六张面口径

`count` / `start` 这类整数请求字段过去在每张面上各治各的：WS 自己 `int()`（打错一个字符，
服务端回 `-32603 / E9000`「内部错误」；`1.5` 被静默截成 `1` 并真的按截断值发出请求），MCP 用一个
钳位函数**换值**（`"abc"`→320、`0`→1、`99999999`→2000，于是 `inputSchema` 自己声明的
`minimum`/`maximum` 成了假告示），库面最深的两道域闸抛的是 `ParseError`（对外 `E3040 / 502 /
retryable=True`，把调用方写错的数字登记成上游故障并建议换主机重试），只有 HTTP 一直是对的。
现在六个入口对同一件事只有一种回答：

* **形状不合或越界 = 调用方的错**：`ValidationError` ⇒ 错误码 `E1010`、HTTP `422`、JSON-RPC
  `-32602`（MCP 同）、`retryable=False`。既不替换成别的数，也不报成内部错误。
* 真整数原样通过；纯数字串按整数解析（查询串与 JSON 都天然承载字符串）；`bool` / `float` /
  列表 / 非数字串一律拒——注意 `count=1.5` 现在是**拒**，不是截断。
* 唯一实现是 `atst/server/wire_fields.py::as_request_int`；两张机器面不再自己转换
  （判据用 AST 扫源码钉住这一点）。库面那侧是 `atst/client/core.py::_require_int`，
  绑定处 `QuerySpec.normalized` 前另有真整数闸，其字段名单从 `dataclass` 的 `int` 注解现扫。

各面的**边界仍然不同**，这是有意的，而且每一张都真的按自己的声明执行（下表与代码现值
同源，逐格量自 `route.dependant` 与 `inputSchema`）：

| 面 | 整数的边界来自 | 缺席 / `null` | 坏形状、越界的回答 |
|---|---|---|---|
| 库面 `Client.bars(...)` | `0xFFFF` 单值 + `start + count ≤ 0x10000`（16-bit 分页地址空间，协议事实） | 各形参自己的 Python 缺省 | `E1010`（不可重试） |
| CLI `--count/--start` | `argparse type=int`，非整数在门口 `rc=2` | 旗标缺省（如 `--count 320`） | `E1010` + 退出码 2 |
| HTTP 查询串 | FastAPI `Query(ge/le)`：`/v13/bars/{symbol}` 的 `count` 是 1..10000（缺省 320）、`start ≥ 0`；`/v13/trades/{symbol}` 的 `start`/`count` 只设 `≥ 0`；`/v13/security/list` 的 `start ≥ 0` | 查询串里没有 `null` 这个 token：`?count=` 空串与非数字串同样拒 | `422 / E1010`，且在 handler 之前 |
| WS JSON-RPC `params` | 线层只治形状（`_int_param` 不设区间），区间交给上面的内核域闸 | 缺席与显式 `null` 都用声明缺省（`bars.count` 320、`start` 0、`trades.count` 0） | `-32602 / E1010` |
| MCP `arguments` | **该工具自己的 `inputSchema`**：`get_bars.count` 1..2000（缺省 320）、`get_bars.start` 0..10000、`get_trades.start` 0..10000、`get_trades.count` 0..2000、`get_security_list.start` 0..10000 | 同 WS：`default` 即声明值 | `-32602 / E1010` |

MCP 的 `count` 上限（2000）比 HTTP（10000）小，是给 LLM 上下文预算留的；两个数都是各自
声明的真边界，不是同一份抄件。**协议事实仍是协议错误**：离线指令、未核验市场、脏字节、
`split_symbol` 的 BJ 边界保留 `E2xxx`/`E3xxx`——那条分界线写在
`atst/client/core.py::_require_int` 的 docstring 里。判据见
`tests/architecture/test_wire_numeric_domain.py`（8 项：AST 禁自己转换、MCP 按 schema 边界拒并含
"改 schema 数字断言跟着翻"的正控、HTTP 越界在 handler 前 422、内核整数格全表、分页上限四面同口径）。

### HTTP REST 网关（12 路由）

```python
from atst.server.runtime_http import create_runtime_app
app = create_runtime_app()          # FastAPI 实例，交由 uvicorn 承载
```

| 路由 | 方法 |
|------|------|
| `/v13/quotes` | GET |
| `/v13/bars/{symbol}` | GET |
| `/v13/snapshot/{symbol}` | GET |
| `/v13/minute/{symbol}` | GET |
| `/v13/trades/{symbol}` | GET |
| `/v13/security/count` | GET |
| `/v13/security/list` | GET |
| `/v13/query/{capability}` | POST（任意 capability 的通用入口）|
| `/v13/capabilities` | GET |
| `/v13/universe` | GET（标的类别表，非 capability：见 §「按类别取标的清单」）|
| `/v13/universe/{kind}` | GET（某一类或 `all` 的全部标的；`dry_run=true` 只报代价）|
| `/v13/runtime/health` | GET |

标题里的"12 路由"只数上表这 12 支业务端点；`create_runtime_app()` 返回的 FastAPI 实例还会自带
`/openapi.json`、`/docs`、`/docs/oauth2-redirect`、`/redoc` 四支文档页与三份异常处理器，它们不发
行情、也不受上面的未声明字段口径管辖。

**三份服务面的 `Client` 所有权是同一口径**：

| 面 | 造出 `Client` 的一方 | 收尾的地方 |
|----|--------------------|-----------|
| HTTP `create_runtime_app(client=None)` | 不传时工厂按 `owns_client` 自己造一份 | `_lifespan` 把 `yield` 包进 `try`，在 `finally` 里按 `owns_client` 调 `api.close()`——写在 `yield` 之后不算收尾，生命周期体一抛错那两行就永远走不到（判据 `tests/runtime/test_runtime_http_client_release.py`）|
| WS `serve_runtime_ws(handler=None)` | 不传时函数按 `owns_handler` 自己造，登记在 `server.atst_handler` | 宿主的 `finally` 调 `RuntimeJsonRpcHandler.close()`；`__main__` 入口即如此 |
| MCP `MCPServer(client=None)` | 不传时构造器自己造（`_owns_client`）| `stop()` 幂等：`_stopped` 事件 + 关掉后置回 `_owns_client`，`shutdown` 与 `serve` 收尾抢着停也只关一次 |

三处都遵守同一句话：**传进来的那份归调用方，本库不关**；只有自己造的那份才由自己收尾。
这条收尾在默认内核上目前**不释放任何 socket 或线程**（§2「`close()` 到底释放什么」量过：
`Client` 跨调用不持有连接，内置执行器连 `close()` 都没有），它兑现的是所有权协议与注入执行器
的口子。

`/v13/capabilities` 交付两份纯名字列表，没有状态字段：口径与那些发不出去的名字见
§2「能力发现面：只有名字，没有可用性」。

### WebSocket JSON-RPC（13 方法）

```python
from atst.server.runtime_ws_server import serve_runtime_ws
```

方法：`quotes`、`bars`、`snapshot`、`minute`、`trades`、`security.count`、`security.list`、
`query`、`runtime.capabilities`、`runtime.health`、`subscribe`、`unsubscribe`、`list`。

`runtime.health` 与 HTTP `/v13/runtime/health` 同一读数：status 与 api 两面同值之外，
`default_provider`、`direct_bindings`（执行绑定数）、`migrated_capabilities`、`core_unavailable`、
`provider_health` 五个字段名与取值完全一致——运维判断「这条部署面铺开了多少直连绑定」
不需要换口径。

`provider_health` 是 `provider="auto"` 的**降级名单**：`{provider: {code, age_s}}`，只列
仍处 `[routing] auto_health_ttl` 窗口内的失败标记（其中 code 是那次失败的错误码，age_s 是
距今秒数）。名单与 `provider="auto"` 排序时用的是同一份——过期项在读取时即复位，所以它不会
报出一批"其实已经不算数"的 Provider。健康反馈关闭（`auto_health_ttl=0`）时恒为空 `{}`：那时
没有任何 Provider 会被降级，报一份名单等于凭空造出一个不存在的机制。钉死 Provider 的请求不受
这个名单影响，它只是 `provider="auto"` 的排序输入。

监听地址与路径由 `RuntimeWsConfig` 决定，默认 127.0.0.1:8765 上的 `/v13/ws`；连到别的路径
会被以 1008 状态码关闭（reason 为 "unsupported path"）。`serve_runtime_ws` 是协程，返回 websockets
库的 server 对象；要一条命令拉起来就用它的包入口 `python -m atst.server.runtime_ws_server`。它仍然没有 atst 子命令
（§3 CLI 表那一格里没有它）。

**并发与所有权**（两条都是宿主必须知道的）：

* 处理方法跑在**工作线程**上。`handle_message` 是同步函数（里面是真实 socket 取数 +
  `json.dumps()`），服务现在通过 `asyncio.to_thread` 调它，所以一个慢请求不会占住事件循环、
  拖死同一进程里其他连接；同一连接上的请求仍按到达顺序逐条应答。宿主自己实现连接循环时
  要付同样的代价，直接把 `handle_message` 在协程里调用就是退回那个形状。
* 谁负责收尾由**是否传入 handler** 决定。**传入**的那份归调用方，`serve_runtime_ws` 不碰它的
  生命周期；**不传**时函数自己造一份，并把它登记在返回对象的 `server.atst_handler` 上。那条
  `Client` 由 `RuntimeJsonRpcHandler.close()` 收尾，宿主停机时不调它就把这条所有权链断在
  自己手里（`python -m atst.server.runtime_ws_server` 这个入口就是在 finally
  收尾块里做了这件事的）。它今天释放的是所有权而非连接池，见 §2「`close()` 到底释放什么」。

`runtime.capabilities` 与 HTTP 同一份两份纯名字列表，同样**只有名字、没有可用性**
（§2「能力发现面：只有名字，没有可用性」）。`query` 是泛型查询入口
（`{"method":"query","params":{"capability":..., "args":[...], "kwargs":{...}}}`），与 HTTP
`POST /v13/query/{capability}` 同义。`subscribe` / `unsubscribe` / `list` 不是 capability 投影，
而是实时订阅控制面，见下一节「WebSocket 实时订阅」。

### WebSocket 实时订阅（subscribe / unsubscribe / list + push）

WS 面除了 req/res 还有实时推送：本连接可以订阅一条
进程内实时流，由服务端主动推送 `snapshot` / `tick` / `error` 帧，不用轮询。订阅表**每条连接私有**
（`serve_runtime_ws` 为每条连接造一份 handler），两条连接不会串台；连接断开时本连接拥有的流被
`stop_all_subscriptions` 收掉，不泄漏。

控制方法（白名单字段见 `atst.server.wire_fields.WS_PARAMS_FIELDS`）：

* `subscribe`：`{"symbols":[...], "provider":"tdx", "interval":1, "diff_only":false, "max_queue":1024}`。
  回 `{"subscription_id":"subN","status":"subscribed"}`；随后连接收到 `push` 帧：
  `{"method":"push","params":{"type":"snapshot","code":...,"data":{...}}}`。未声明字段当场 `-32602`。
* `unsubscribe`：`{"id":"subN"}` → `{"status":"unsubscribed","id":"subN","found":true}`；停掉对应流。
* `list`：`{}` → `{"subscriptions":[{"id":"subN","state":"running","symbols":["600519"],"provider":"tdx"}]}`，
  只读本连接的订阅。每条订阅带**标的列表与出处 Provider**——客户端不依赖建立订阅时的请求
  历史就能对账、按标的定位 `sub_id` 退订（`provider` 是订阅时选中的 Provider，
  与推送帧 `meta.provider` 同一口径）。

推送帧的 `params.type` 取值：`snapshot`（首帧/每次轮询快照）、`tick`（增量，需 `diff_only:true`）、
`error`（`params.error` 为规范化错误信封）。订阅/查询共用同一套错误信封挂在 `error.data`，
客户端读法与其它三面一致。`snapshot`/`tick` 帧带 `meta`：`provider`（出处 Provider）、
`observed_at_ns`（观测时间戳，可用时）与 `warnings`（本次推送收集到的数据完整性告警，如有）——
与请求-响应路径的 `meta` 同一形状，流式与一次性查询不因入口不同而丢信息。

```python
import asyncio, json
from websockets.asyncio.client import connect
from atst.server.runtime_ws_server import RuntimeWsConfig, serve_runtime_ws

async def main() -> None:
    server = await serve_runtime_ws(config=RuntimeWsConfig(port=8765))
    try:
        async with connect("ws://127.0.0.1:8765/v13/ws") as ws:
            await ws.send(json.dumps({"jsonrpc":"2.0","id":1,"method":"subscribe",
                "params":{"symbols":["600519"],"provider":"tdx","interval":1}}))
            ack = json.loads(await ws.recv())
            assert ack["result"]["status"] == "subscribed"
            # 推送帧没有 id，是通知而非请求/响应。
            frame = json.loads(await ws.recv())
            assert frame["method"] == "push" and frame["params"]["type"] == "snapshot"
    finally:
        server.close()
        await server.wait_closed()

asyncio.run(main())
```

### MCP stdio（10 工具）

```python
from atst.server.mcp import create_mcp_server, TOOLS
```

工具：`query_capability`（通用入口）+ `get_bars`、`get_quote`、`get_quotes`、
`get_snapshot`、`get_minute_today`、`get_trades`、`get_security_count`、
`get_security_list`。

拉起方式是包入口：

```bash
python -m atst.server.mcp
```

MCP 客户端的配置就按这一条拼：`{"command": "python", "args": ["-m", "atst.server.mcp"]}`。
这张面**不需要任何 extra**——`atst/server/mcp/` 只 import 标准库（见 README「Optional
Extras」那一节里被删掉的 `mcp` 假 extra）。它在 stdin/stdout 上说 JSON-RPC：`initialize` →
初始化通知 → `tools/list` → `tools/call`，未声明的入参回 `-32602`，不认识的方法名回 `-32601`。
这四格加两条反向口径在装好的包上逐条量过（7 项全过）：
9 项工具全在 `tools/list` 里、`get_quote` 真回数据、塞进未声明的 `nope` 得 `-32602`、调不存在的
工具名得的是 `isError=True` 的 **result**（MCP 把工具级失败放在 result 里，不塌成 JSON-RPC 错误）、
`bogus/method` 得 `-32601`，而**不带 id 的通知不配得到任何回应**——这条最容易写反：把初始化通知当
请求发（带 id）就会真的收到 `-32601`，那不是缺陷。

### 按类别取标的清单（`atst.universe` / CLI / HTTP）

"全市场有哪些标的"是**工具方法**，不是 capability：capability 表走
`Client → QuerySpec → QueryPlan → runtime` 那条行情读取链路，登记一条要动整套能力口径
（195 个能力的分母、provider 侧显式声明、`CapabilityAuditError` 对账），而"有哪些标的"
不发行情请求也不走那条链路，所以它只做编排，见 `atst/universe/` 的模块 docstring。

**三个源按序降级**（`source=auto` 的默认路径），先拿到哪个用哪个：

| 源 | 怎么拿 | 量级 | 覆盖 |
|----|--------|------|------|
| `table` | 读 `<root>/universe.csv`（同步脚本产出的代码表） | 毫秒 | 表里有什么就有什么 |
| `sina` | `SinaSource.fetch_all` 走新浪行情中心节点（`hs_a` / `hs_b`） | 秒级 | `stock` / `bse` / `bshare`，**带名称** |
| `tdx` | 枚举代码段 + 每只 `bars(count=1)` 探 | 分钟级 | 全部七类（ETF/LOF/可转债/指数只有它）|

显式指定 `source` 时**不降级**：那一源给不出来就抛（HTTP 面翻成 `E1010`），
因为"悄悄换了源"会让这次数据到底哪来的变得无法解释。

**七类标的**（类别决定落盘目录、决定 `0x052D` 走不走指数位）：

| 类别 | 代码段 / 节点 | 目录 | 指数位 |
|------|--------------|------|--------|
| `stock` | `sh600/601/603/605/688/689`、`sz000/001/002/003/300/301/302`；节点 `hs_a` | `data/day/stock/` | 否 |
| `bse` | `bj920`；**只能从 `hs_a` 里按前缀拆**（tdx 协议层拒 `bj*`）| `data/day/bse/` | 否 |
| `etf` | 沪 510-589、深 158/159 | `data/day/etf/` | 否 |
| `lof` | 沪 501/502、深 160-165 | `data/day/lof/` | 否 |
| `bond` | 沪 110/111/113/118、深 121/123/127/131 | `data/day/bond/` | 否 |
| `index` | `sh000`、`sz399` | `data/day/index/` | **是** |
| `bshare` | `sh900`、`sz200`；节点 `hs_b` | `data/day/bshare/` | 否 |

缺口是如实登记的，不是猜的：东财 clist 的 `fs` 映射（`b:MK0021` 一类）尚未真机校准，
所以它**没有**被写进源表，而是记在 `atst.universe.TBD_SOURCES` 里等校准后再登记。

```python
from atst.universe import list_universe, universe_report

list_universe("stock")                    # 全部 A 股（含北交所，按 classify 拆开）
list_universe("etf")                      # 全部 ETF（走 tdx 探测）
list_universe("all")                      # 七类全量
list_universe("stock", source="sina")     # 显式指定源；拿不到会抛，不会悄悄换源

for row in universe_report(("etf", "bond"), probe=False):
    print(row["kind"], row["source"], row["count"], row.get("estimate"))
```

```bash
atst universe --list-class     # 七类 + 节点参考表（不联网）
atst universe etf --dry-run    # 只报各源代价，不真拉 tdx
atst universe etf --show 5     # 打印前 5 条
atst universe stock --json     # 机器可读
```

```bash
curl 'http://127.0.0.1:8000/v13/universe'                 # 类别表（静态，不读盘）
curl 'http://127.0.0.1:8000/v13/universe/etf'             # 本地代码表里的全部 ETF
curl 'http://127.0.0.1:8000/v13/universe/all?limit=50'    # 七类各取前 50 条
```

HTTP 面这条路由**只读本地代码表**（`root` 默认 `data/`），不提供 `source` 旋钮：
新浪那一级是外呼、tdx 那一级是分钟级批作业，把任一级塞进请求路径都会占住网关。
要刷新清单就跑批任务 `--fetch-list`，网关只负责把已落好的表发出去（表不存在时回
`200` + `count: 0` + `hint`，"还没跑过同步"是部署常态而非请求错误）。

同步脚本侧是同一条链路的落盘入口：`--fetch-list` 把清单写进 `<root>/universe.csv`
（七类、秒级），`--scan` 是它的相反面（自己枚举段逐只探，分钟级，**不含北交所**），
`--doctor` 则不联网体检"清单 vs `data/day/` 的缺口 / 空文件 / 落伍 / 断点漂移"。
详见 `docs/cookbook/08_daily_history_sync.md`。

### CLI（33 子命令 / 40 个叶子命令）

```bash
atst --help
```

下表是 CLI 的**接口面本身**，不是一句"见 `--help`"：命令名、位置参数、旗标集合与落点全部
由 `tests/architecture/test_cli_reference_table.py` 从 `argparse` 现值与处理器源码重新派生，
逐格核对。改一个旗标、加一支命令、或把一支命令从内核挪到直连传输层而不改这张表，门禁就红。

**落点**只有八种，含义是"这条命令的数据从哪儿来"：

| 落点 | 含义 |
|------|------|
| 内核·typed | `Client` 的类型化方法或 `client.call`，stdout 打 `serialize_result` 信封（带 `provenance`/`currentness`） |
| 内核·rows | 同一内核，经 `atst/cli/runtime_commands.py::_ClientRows` 把信封拆成裸行；`--json` 决定行数组还是人读表格 |
| 直连传输层 | 不经内核，经 `atst.cli._common.family_client` → `get_client(...)`——协议诊断面，不是第二套能力执行路径 |
| 服务面宿主 | 拉起 HTTP 应用本身 |
| 传输·诊断 | 主站解析与测速（`atst.transport.*` / `atst.tools.host_audit`） |
| 反馈 | `atst.feedback`，不发行情请求 |
| 本地清单 | 读本地代码表，或走 `atst.universe`（新浪节点 / tdx 段表）拿某一类的全部标的；不发行情请求 |
| 元信息 | 只打印随包发布的静态信息（包版本、`Client.capabilities()` 那份能力名清单），不构造 `Client`、不发请求也不建连接 |

| 命令 | 位置参数 | 旗标 | 落点 |
|------|----------|------|------|
| `adjusted-bars` | `symbol` | `--method` `--period` `--count` `--start` `--provider` `--event-source` `--anchor-date` `--timeout` `--json` | 内核·rows |
| `all-market` | — | `--node` `--source` `--page-size` `--max-pages` `--timeout` `--json` | 内核·rows |
| `baidu` | `symbol` | `--kind` `--period` `--count` `--end-time` `--limit` `--timeout` `--json` | 内核·rows |
| `bars` | `symbol` | `--provider` `--fallback` `--host` `--period` `--count` `--start` `--adjustment` `--start-date` `--end-date` `--currentness` `--strict` | 内核·typed |
| `blocks` | `block_type` | `--count` `--timeout` `--json` | 直连传输层 |
| `capabilities` | — | — | 元信息 |
| `changes` | — | `--types` `--page` `--size` `--json` | 内核·rows |
| `daily-enriched` | `symbol` | `--count` `--start` `--adjust` `--provider` `--event-source` `--timeout` `--json` | 内核·rows |
| `f10` | `symbol` | `--file` `--timeout` `--json` | 直连传输层 |
| `feedback stats` | — | `--json` | 反馈 |
| `feedback submit` | — | `--message` `--endpoint` `--store-dir` | 反馈 |
| `fund estimate` | `code` | `--timeout` `--json` | 内核·rows |
| `fund list` | — | `--timeout` `--json` | 内核·rows |
| `fund nav` | `code` | `--page-size` `--page-index` `--timeout` `--json` | 内核·rows |
| `goods` | `symbol` | `--kind` `--period` `--count` `--timeout` `--json` | 直连传输层 |
| `hosts audit` | — | `--family` `--timeout` `--samples` `--workers` `--report` `--markdown` `--ranking-file` `--no-save-ranking` `--strict` `--quiet` | 传输·诊断 |
| `hosts discover` | — | `--source` `--path` `--url` `--family` `--timeout` `--samples` `--workers` `--ranking-file` `--dry-run` `--no-verify` `--report` `--json` `--quiet` | 传输·诊断 |
| `hosts list` | — | `--ranking-file` | 传输·诊断 |
| `hosts scan` | — | `--timeout` `--workers` `--samples` `--ranking-file` | 传输·诊断 |
| `hot` | — | `--page` `--size` `--json` | 内核·rows |
| `index constituents` | `code` | `--timeout` `--json` | 内核·rows |
| `list` | `market` | `--start` `--count` `--timeout` `--json` | 直连传输层 |
| `margin` | `symbol` | `--days` `--timeout` `--json` | 内核·rows |
| `minute` | `symbol` | `--provider` `--host` | 内核·typed |
| `minute-klines` | `symbol` | `--period` `--count` `--timeout` `--json` | 内核·rows |
| `probe` | `cmd` | `--market` `--code` `--rate-limit` `--archive-dir` `--allow-trading-hours` `--timeout` `--json` | 直连传输层 |
| `query` | `capability` | `--provider` `--channel` `--currentness` `--args` `--kwargs` | 内核·typed |
| `quotes` | `symbols` | `--provider` `--fallback` `--host` `--strict` | 内核·typed |
| `quotes-snapshot` | `symbols` | `--timeout` `--json` | 直连传输层 |
| `sector-flow` | — | `--board` `--sort` `--limit` `--timeout` `--json` | 内核·rows |
| `security-count` | — | `--provider` `--host` `--market` | 内核·typed |
| `security-list` | — | `--provider` `--host` `--market` `--start` | 内核·typed |
| `serve` | — | `--port` `--bind` | 服务面宿主 |
| `server-test` | — | `--timeout` | 传输·诊断 |
| `snapshot` | `symbol` | `--provider` `--host` | 内核·typed |
| `stream` | `symbols` | `--provider` `--host` `--interval` `--diff-only` `--max-queue` `--timeout` `--seconds` | 内核·typed |
| `trades` | `symbol` | `--provider` `--host` `--start` `--count` | 内核·typed |
| `version` | — | — | 元信息 |
| `universe` | `kind` | `--source` `--root` `--limit` `--workers` `--show` `--list-class` `--dry-run` `--json` | 本地清单 |

四条组命令（`feedback` / `fund` / `hosts` / `index`）必须给出叶子命令才能执行，所以上表的
38 行 = 29 支单命令 + 9 支叶子命令。`--json` 只出现在 rows 与直连传输层那两支落点上：
内核·typed 那九支**只发 JSON 信封，没有 `--json` 可关**。

下面那 39 行是上表 38 支叶子命令各一条可直接照抄的示例（`f10` 有目录与正文两条）：示例里的每一个
参数都会被真实 parser 解析（`test_every_documented_cli_example_parses`），
`test_every_leaf_command_has_an_example` 再要求 38 支叶子一支不缺。

```bash
atst version                                              # 包版本
atst capabilities                                         # 内核能力名清单（只有名字，无可用性）
atst query stock_changes --args '[[8201]]' --kwargs '{"size": 5}'   # 任意能力的通用入口
atst quotes sh600519 sz000001                            # 实时行情
atst quotes sh600519 --strict                            # 严格模式：自校验漂移的标的直接失败（仅 tdx）
atst bars sh600519 --period day --count 80               # 日 K 线
atst snapshot sh600519                                    # 规范快照
atst minute sh600519 --provider tencent                     # 今日分时（tdx 面已下线，见下表）
atst trades sh600519 --provider tencent                     # 逐笔成交（同上；--count 在 Web 源不服务）
atst security-count --market 0                             # 某市场的代码总数
atst security-list --market 0 --start 0                   # 分页代码表
atst stream sh600519 --interval 3 --diff-only --seconds 30    # 流式订阅
atst hosts audit --family quotation --timeout 3           # 主站巡检（5 族）
atst hosts discover --no-verify                            # 本机 connect.cfg 里发现多少候选（不联网）
atst hosts discover --source gotdx --dry-run               # 开源清单发现 + 实测，不写排名
atst hosts discover                                        # 本机候选实测通过后写排名（quotation 族）
atst hosts list                                            # 当前生效的行情主站池（含观测年龄/来源/过期提示）
atst hosts scan                                            # 全候选池（内置池 ∪ 排名 extras）并发测速并写排名
atst hosts scan --ranking-file /tmp/r.json                 # 用独立排名文件做一次"干净"的重新发现
atst server-test                                           # 主站连通性测速
atst serve --bind 127.0.0.1 --port 8000                   # HTTP 网关（上面那 12 路由）
atst feedback submit --message "这里写问题描述"            # 反馈上报
atst feedback stats --json                                 # 本地反馈统计
atst probe 0x052D --market 0 --code sh600000              # 未知命令主动探测
atst changes --types 8201,8193 --size 10                   # 盘中异动池
atst hot --page 1 --size 10                                # 股吧人气榜
atst margin sh600519 --days 10                             # 融资融券明细
atst sector-flow --board industry --sort main_net --limit 10    # 板块资金流
atst adjusted-bars sh600519 --method qfq --count 100       # 复权 K 线
atst daily-enriched sh600519 --adjust hfq --count 120      # 宽表日线（24 列：K 线 + 派生 + 估值 + 来源标注）
atst all-market --node hs_a --source sina --max-pages 1    # 全市场行情摘要
atst minute-klines sh600519 --period 5min --count 48       # 分钟 K 线
atst baidu sh600519 --kind kline --period day --count 40   # 百度财经源
atst fund nav 000001 --page-size 20                        # 基金历史净值
atst fund estimate 000001                                  # 基金盘中估值
atst fund list --json                                      # 基金代码列表
atst index constituents 000300                             # 指数成分股
atst blocks 1 --count 50                                   # 板块行情：不服务（0x07E5 多主站无响应，客户端 fail-fast）
atst goods AU2412 --kind quote                             # 商品行情：不服务（符号语法只认 5–6 位数字代码）
atst f10 sh600519                                          # F10 栏目目录
atst f10 sh600519 --file 公司概况                          # F10 正文下载并解析
atst list 0 --count 100                                    # 代码表（直连传输层）
atst universe etf --show 5                                 # 某类标的清单（本地清单）
atst quotes-snapshot sh600519 sz000001 --json              # 批量快照（直连传输层）
```

### 入口验证边界

CLI、HTTP、WebSocket JSON-RPC、MCP 与 Python Client 共享同一查询执行内核。离线测试可以证明
参数校验、Provider/Channel 绑定、错误包装和序列化链路；能力登记或离线通过不能证明公共行情站
此刻在线、数据已更新或所有字段都有值。线上验证应记录执行日期、Provider、Channel、数据日期、
样本数和字段单位，并对上游故障与代码契约失败分别归因。历史单次 smoke 读数不作为当前可用性承诺。

## 4. 数据落地（Output）

```python
from atst.output import write
```

| Sink | URI 格式 | 依赖 |
|------|----------|------|
| DataFrame | 显式 `fmt="dataframe"`（或 `to_dataframe(items)`）| pandas |
| Parquet | `path/file.parquet`（`.parquet`/`.pq` 后缀）| pyarrow |
| DuckDB | `duckdb:<db 路径>@<表名>`，省略路径即内存库 | duckdb |
| CSV | `path/file.csv`（`.csv` 后缀）| 无 |

### 读回：`from_parquet` 与 `from_csv`

落盘是这条链路的**前半段**。`scripts/sync_daily_history.py` 把全市场日线写成
`data/day/<类别>/<代码>.parquet` 之后，要读回来做研究/回测就得知道 pyarrow 怎么用、
日期列叫什么；`from_parquet` 把这半段补上，与 `to_parquet` 是同一条契约的两面。

```python
from atst.output import from_parquet

rows = from_parquet("data/day/stock/sh600519.parquet")             # list[dict]
dates = from_parquet("data/day/stock/sh600519.parquet", columns=["date"])
```

| 情况 | 行为 |
|------|------|
| 文件存在且有数据 | `list[dict]`，键即列名；`columns=` 只投影需要的列 |
| 文件存在但 0 行 | `[]` |
| 路径不存在 | 抛 `FileNotFoundError`（打错路径不该看起来像"库里没数据"） |
| 未装 pyarrow | 抛 `DependencyMissingError`（与写出侧同一条契约，不静默降级） |

`to_csv` 的对称面是 `from_csv`（零依赖，标准库 csv）：导出给 Excel / 人工过目、
加工之后读回程序，同一条契约的两面。

```python
from atst.output import to_csv, from_csv

to_csv(rows, "watchlist.csv")                       # utf-8-sig，Excel 双击直开
back = from_csv("watchlist.csv")                    # list[dict[str, str]]，带不带 BOM 都认
codes = from_csv("watchlist.csv", columns=["code"]) # 只取存在的列；缺列不出现（不填 None）
```

CSV **没有类型**：所有值读回来都是 `str`（与 `csv.DictReader` 语义一致，不做
隐式数值推断——`"0012"` 变 `12` 是数据破坏不是便利），要数值就显式转。日期列
不会被解析成时间对象，这点与 `from_parquet`（经 DataFrame 写，`datetime` 列读回
是时间对象）不同——按 `YYYY-MM-DD` 比日期的调用方在 CSV 这边反而省事。

`to_parquet` 经 DataFrame 写的，`datetime` / `date` 这类列名会被解析成时间类型，
读回来是 `datetime.datetime` 而不是原字符串——按 `YYYY-MM-DD` 比日期的调用方要自己
归一一次（脚本侧 `_last_date_on_disk` 就是这么做的）。CSV 读回已由 `from_csv` 补上，
DuckDB 那侧用它自己的查询接口，因此读回面是 Parquet 与 CSV 两支。

### 本地文件读取面（vipdoc 落地文件）

网络协议之外，`atst` 还直接读通达信客户端的落地文件。这一族挂在包的顶层出口上，下表第一列
**不是手抄名单**：它是 `atst._LAZY`（顶层惰性导入表）里落在 `atst.reader` 的那些名字，判据
`test_reader_surface_table_matches_the_lazy_map` 把它与代码锁死，`test_every_root_export_is_named`
再反向保证顶层 45 个名字没有一个在用户文档里查不到。

| 顶层名 | 读什么 | 典型入口 |
|---|---|---|
| `DayBarReader` | `.day` 日线，32 字节/条 | `read(path, output=...)` |
| `MinBarReader` | `.lc1` / `.lc5` 分钟线，32 字节/条，`interval=` 决定换算 | `read(path, output=...)` |
| `BlockReader` | `block_*.dat` 板块文件（概念/指数/风格），`flat` 与嵌套两种模式 | `read(path, output=...)`，分组结构在构造处给 `group=True` |
| `FinanceReader` | `gpcw*.dat` 财务数据，float32 扁平序列，每记录字段数随版本而异 | `read_indicators(path)` |
| `DataProfile` | 一份数据规格档案：影响数值正确性的差异在此显式声明 | 由 `detect_profile` / `get_profile` 产出 |

`read_day_file`、`read_min_file`、`resolve_vipdoc_path`、`Period`、`Market` 等名字只在
`atst.reader` 模块面上，不经顶层导出（顶层这一族就上面 5 个）。档案词表本身的门禁见
`tests/architecture/test_profile_vocabulary_gates.py`。

---

## 5. 流式订阅（Streaming）

### Client.stream（唯一入口）

```python
from atst import Client

with Client() as client:
    stream = client.stream(
        "sh600519",
        provider="tdx",
        interval=1.0,
        on_quote=lambda code, quote: print(code, quote["price"]),
    )
    stream.start()
    time.sleep(5)
    stream.stop()
```

`client.stream` 先用 `atst.stream_contract.StreamPlanner` 编译出一张精确计划：当前只有
`quotes` 能力与 `tdx` Provider 存在 Direct 流式绑定，偏离即抛 `ValidationError`（CLI 的
`atst stream sh600519` 走同一条路、同一个判据）。参数见 §2 的 `stream` 行。

CLI 那一支的订阅窗口是 `--seconds`，**默认 10 秒**：起流后跑满这个时长就自停（要中途停按
Ctrl+C，`stop()` 一定执行）。给 0 或负数在 CLI 门口就判死（`E1010` / 退出码 2）——窗口
长度本身必须给数据一个机会。

`interval` 只挡下界（`validate_subscription` 判 `<= 0`），**没有上界**，所以异步流的
`stop()` 不能靠"等这一次睡眠走完"收口：`AsyncQuoteStream` 的四处睡眠腿都按
`_STOP_POLL_SECONDS`（0.05 秒）轮询停机位，`stop()` 的上界因此是"在飞的那一次取数 + 0.05 秒"，
与 `interval` 无关（判据 `tests/streaming/test_async_stop_wake.py`，同步孪生核对同一张睡眠腿表）。

### StatefulQuoteStream / AsyncStatefulQuoteStream（生命周期对象）

```python
from atst.streaming import AsyncStatefulQuoteStream, StatefulQuoteStream
```

`Client.stream` / `AsyncClient.stream` 返回的对象，轮询走调用方的 `UnifiedRuntime`；
`state` 与 `failure_reason` 给出显式生命周期状态（`StreamState`）。

两张面都支持上下文写法，进出各对应一次 `start()` / `stop()`：同步
`with client.stream(...) as s:`，异步 `async with aclient.stream(...) as s:`——同一套
起止停在两张面上给同一个答案（判据 `tests/streaming/test_stream_context_parity.py`，
含块体抛错时照样收尾那一格）。块体抛错不会跳过收尾。

### QuoteStream / AsyncQuoteStream（轮询基类）

```python
from atst.streaming import AsyncQuoteStream, QuoteStream
```

上面两者的轮询基类，属包内组合件：服务面与业务代码不应直接构造它们，否则会绕开
`StreamPlanner` 的 fail-closed 判定并各自 new 出 runtime（守卫见
`test_service_faces_never_build_a_stream_themselves`）。

### StreamEngine（内核）

```python
from atst.streaming.engine import StreamEngine
```

组件：`ReconnectPolicy` + `BackpressureQueue` + `DeltaMerger` + `GapFiller` + `StreamEngine`。

### PushChannel

```python
from atst.streaming.push import PushChannel
```

0x0547 原始推送通道（可选高级 API）。

---

## 6. 域模型（Domain）

### Domain Records

```python
from atst.domain.records import (
    FinancialRecord, FundRecord, BondRecord, NewsRecord, ResearchRecord,
    OptionRecord, MarketDataRecord, SearchRecord, MacroRecord,
)
```

### 数据模型

```python
from atst.domain.models import Bar, Quote, Level, to_dataframe
from atst.domain.symbol import normalize_symbol, split_symbol
from atst.domain.adjust import AdjustEngine, to_adjusted, compute_factors
from atst.domain.calendar import is_trading_day
```

`Quote` 的三格在 7709 实时面上没有来源，别按『可能有值』写代码：`datetime` 恒为 `None`、
`bid` / `ask` 恒为空列表，而 `price`/`volume`/`amount` 都是真数。0x0530 的响应里五档尾段
长度随标的而变、精确布局尚未由真机 golden 锁定，解析器按『不臆造未锁定布局』的契约把整段
原样收进 `extra['tail_leb128']`（未识别的 `u4` 进 `extra['_u4']`），因此这三格是**主动留空**
而不是丢字段。要时间戳请取发起请求的时刻（响应不含它）；要盘口深度，这条链上目前没有
任何接口给得了。实测口径与判据见 `docs/tdx_status.md` §一之二。

### 交易日历（TradingCalendar）

内置表只有三个年度：`CALENDAR_2024` / `CALENDAR_2025` / `CALENDAR_2026`（合起来就是
`BUILTIN_CALENDARS`，键即年份）。`get_calendar()` 给全年的共享单例，
`TradingCalendar(years=[2025])` 给自选年度的私有实例。

```python
from atst.domain.calendar import get_calendar

cal = get_calendar()
cal.is_trading_day("2026-10-01")                       # False
cal.next_trading_day("2026-10-01")                     # datetime.date(2026, 10, 9)
cal.count_trading_days("2026-09-28", "2026-10-09")    # 4（含两端）
cal.trading_days_between("2026-09-28", "2026-10-09")  # 同一区间的日期列表
```

`count_trading_days` 与 `trading_days_between` 是同一件事的两种出口（一个给计数、一个给日期），
`start > end` 一律抛 `CalendarError` 而不是返回 0 或空表。三条读表口径：

- **没有在线校准**。日历数据是仓库内置的静态表，本库不提供任何联网取数的入口，
  `TradingCalendar` 也没有 `update_from_web()`。改数据只有 `set_holidays(year, days)` 与
  `add_holiday("YYYY-MM-DD")` 两条路，二者只改内存里的那个实例，进程重启即回落到内置表。
- **估算年份必须读得出来**。2024/2025 是实采表，2026 是估算表（`ESTIMATED_YEARS` 现值即
  `{2026}`）。用 `is_estimated(d)` 判、用 `warnings_for(d)` 取那句校准提示；`set_holidays`
  覆盖过的年份即视为权威、`warnings_for` 随之返回空表。把日历当硬事实写进结算逻辑之前，
  这两格必须先看过——估算表里 2026 全年只有 242 个交易日，与实采的 2024 同数，这本身就是
  "估算表看起来很像真数据"的一个例子。
- **未覆盖的年份不报错**。表外的年份按"只有周末、没有节假日"处理并一次性告警，所以
  `next_trading_day` 一定终止；要把这条口径变成硬失败，自己在外面查 `is_estimated` 与年份。

### 市场拼写（`market=` 收哪些写法）

`market` 的值域由入口解析器那张表派生，不是文档手抄：`0`/`1`/`2` 与 `sz`/`sh`/`bj`
在六张面（库/CLI/HTTP/WS/MCP）上同答案，大小写与空白不敏感，其余写法一律
`ParseError`。但**入口收 ≠ 协议走得通**：`Symbol.tdx_market` 给 SZ/SH/BJ 分别返回
0/1/2，而 symbol-based 的 7709 请求在 `split_symbol` 处只放行 0/1——北交所标的在这里抛
`ParseError`（"尚未验证 market=2"），不是静默按沪市发。

```python
from atst.domain.integrity import tdx_market_ids  # 协议侧认得的市场 id，现读
```

### K 线周期拼写（`period=` 收哪些写法）

周期词表只有 `atst/domain/period.py` 一处声明：规范档 `CANONICAL_PERIODS` 11 个
（`tick`/`1min`/`5min`/`15min`/`30min`/`60min`/`day`/`week`/`month`/`season`/`year`），
公开别名 `PERIOD_ALIASES` 29 个，合起来 40 种写法。空白与大小写不敏感
（`normalize_bar_period` 先 `strip().lower()` 再查别名），`"  5M "` 与 `"5min"` 同答案。
内核、CLI、HTTP、WS、MCP 五张面吃同一份派生表，不各抄一张。别名解析只发生在公开入口：
内核与会话面先 `normalize_bar_period` 再把规范拼写交所选源，而上游裸源只认规范拼写。

```python
from atst.domain.period import CANONICAL_PERIODS, PERIOD_ALIASES, normalize_bar_period
```

各面的实际接受集（离线实测）。"接受写法数"是这一入口能认下的拼写个数，"服务档"是它真能
取回的规范周期档数——两者之差就是这一面派生出来的别名：

| 入口 | 服务档 | 接受写法数 | 不服时的行为 |
|---|---|---|---|
| `Client.bars` / 统一 `bars` 查询（CLI `bars --period`、HTTP、WS、MCP 同此） | `1min`/`5min`/`15min`/`30min`/`60min`/`day`/`week`/`month`/`season`/`year`（10） | 39 | `ValidationError` `[E1010]`，消息带该 channel 的可选集 |
| `WebQuoteSession.klines`（ifzq 会话面） | 5 个分钟档 + `day`/`week`/`month`（8） | 31 | `ValueError`，列出 `KLINES_PERIOD_ALIASES` |
| `WebQuoteSession.history(source="sina")` | `5min`/`15min`/`30min`/`60min`/`120min`/`1200min`/`day`（7） | 20 | `ValueError` |
| `WebQuoteSession.history(source="eastmoney")` | `1min`/`5min`/`15min`/`30min`/`60min`/`day`（6） | 22 | `ValueError` |
| `baidu_kline` | `day`/`week`/`month`（3） | 13 | `ValueError`，并指路"分钟线请走腾讯面" |
| `SinaHistoryKlineSource`（裸源，只收规范拼写） | 同 sina 会话面（7） | 7 | `ValueError` |
| `EastmoneyHistoryKlineSource`（裸源） | 同东财会话面（6） | 6 | `ValueError` |
| `KlineSource`（腾讯 fqkline 裸源） | 5 个分钟档 + `day`/`week`/`month`（8） | 8 | `ValueError` |
| 腾讯 mkline 分钟裸源 | 5 个分钟档（5） | 5 | `ValueError` |

三条读表时要记住的口径：

- **`120min`/`1200min` 是新浪专属档**，故意不进规范集合：tdx 协议没有对应的 K 线
  category，把它们收进规范档就得伪造一个协议号，而本库的规矩是不猜协议字节。它们只由
  `sina/history_kline` 声明，因此 `bars(period="120min")` 走默认路由会被
  `[E1010]` 拒掉，写上 `provider="sina"` 才成立。
- **`tick` 是规范档但不是 K 线档**：分笔走 `ticks` 能力，`Client.bars(period="tick")`
  同样报 `[E1010]`。
- **"这一面不服务"必须显式报错，不许换个周期返回**。历史上新浪表曾把 `1min` 映射到 5 分钟档
  （把 1 分钟请求悄悄换成 5 分钟线），百度表曾把 `1m` 映射到月线（域内 `1m` 是 1 分钟）。
  这两格歧义映射都已删掉，换成了上面那一列的 `ValueError`。

### K 线 `datetime` 形状口径（日线及以上一律「日期 15:00」）

日线及以上周期**没有时间分量**，约定 `Bar.datetime` 指向**该周期的结束时刻**，
六张面跨源同形状：`"2026-08-28 15:00"`。tdx 协议解析器本来就这么落值；Web 源
（腾讯 / 新浪 / 东财 / 百度 / 东财衍生）与本地 vipdoc 日线读取器历史上各吐各的形状
（裸日期 `"2026-08-28"`、紧凑 `"20260828"`），现已统一经
`atst.domain.calendar.day_like_datetime` 归一：

```python
from atst.domain.calendar import day_like_datetime

day_like_datetime("20260828")        # '2026-08-28 15:00'
day_like_datetime("2026-08-28")      # '2026-08-28 15:00'
day_like_datetime("2026-08-28 09:35")  # '2026-08-28 09:35'（已带时刻，原样放过）
```

口径要点：

- 归一是**形状判据**（不依赖 `period` 参数）：裸日期补 `15:00`，已带时刻的分钟线
  原样通过，因此同一条 fqkline 通路上的日线与分钟线各得其形状。
- `day` / `week` / `month` / `season` / `year` 都指向**周期末交易日**的 15:00，不
  是周期内起点。
- 港股 / 美股日线同样补成 15:00（港股实际收盘 16:00）——这里统一的是**形状**，
  不是逐市场的真实收盘时刻，别据此反推收盘时间。
- **分钟线**也按形状归一：腾讯 mkline 返回的紧凑 12 位分钟戳（`"202609291455"`）
  在行 → `Bar` 的唯一入口展开成 `"2026-09-29 14:55"`，与 tdx / 东财的分钟线同形状；
  已带秒（新浪 `"2026-09-29 14:55:00"`）的行原样通过，不截断秒位。

### 出口处的域尺子（`atst.domain.integrity`）

解码越域值在结果里看得见，靠的是这四个名字：

```python
from atst.domain.integrity import (
    FIELD_CHECKERS,
    illegal_code,
    illegal_market,
    row_violations,
)
```

`row_violations(row)` 是客户端出口（`_forward_decode_caveats`）唯一的判据：一条记录里
哪个字段落在库自己声明的域外，它就点名列出哪个字段，发 `field_out_of_domain` 告警并随
`ResultMeta.warnings` 上五张面；`strict=True` 时同一条判据升级为 `TruncatedDataError`。
它盯的是**任何**解码漂移：2026-10-21 修复 0x000F/0x0010 请求体字节序并用正确请求体重采
golden 之后，这两条命令的实采样本已全部解出取值域内的值（见
`tests/unit/test_golden.py::test_the_ruler_stays_silent_on_every_other_captured_command`），
尺子的战场换成两处：解析器的**回声校验**（响应记录头与请求上下文不符时当场留痕，
`_std7709_bars.py` 两个 `_check_echo`）是第一道防线，这把尺子是第二道——错位页今天的
负控样本是修正前采集的存档（`tests/golden/quotation/_archive_wrong_request/`）。
域表本身（`FIELD_CHECKERS` 覆盖哪些字段、边界是多少）以模块现值为准，
`tests/unit/test_golden.py` 用实采样本重放盯着它不许松口。

---

## 7. 工具链（Tools）

### 主站巡检

```bash
atst hosts audit --family quotation --family ex_quotation --timeout 3 --workers 20
python scripts/audit_hosts.py --report audit.json
python scripts/contract_audit.py --ci
```

### 未知命令探测（Prober）

CLI 的 `probe` 子命令（§3 表里那支直连传输层命令）背后是 `atst.protocol.prober.Prober`：单条命令
走 `probe_command`，一段区间走 `probe_range`，把结构分析结论落成 YAML 草稿走 `archive`。

```python
from atst.protocol.prober import Prober

prober = Prober(client, rate_limit=1.0, archive_dir="probe_out")
result = prober.probe_command(0x052D, market=0, code="sh600000")
result.ok            # False 时原因在 result.notes 里，不抛异常
prober.total_probes  # 真正发出去的探测次数
prober.total_failures  # 其中发送侧抛过异常的次数
```

两个计数器是只读属性（`total_probes` / `total_failures`），口径要在读表时记住：它们只在
`_enforce_rate()` 之后与发送异常处自增，因此**被盘中守卫拒掉的探测两个都不计数**（那种情况
在发送之前就返回失败结果），dry-run（构造时不给 `client`）只计 `total_probes`。于是
`total_failures <= total_probes <= probe_command 的调用次数`，两个都不等于调用次数。
它们是给人自己接监控用的库面计数，不是 `probe` 命令输出的一部分——
`tests/protocol/test_f2_protocol_correctness.py` 里"未发出任何请求 ⇒ `total_probes == 0`"
那一条断言钉住这个口径。

### 协议规范工具

```bash
python -m atst.tools.capture        # 合规采集
python -m atst.tools.codegen        # 从 YAML 生成骨架
python -m atst.tools.spec_audit     # 双向漂移检查
python -m atst.tools.golden_audit   # Golden 门禁
```

### 可达性检查

```bash
python scripts/audit_reachability.py --strict
```

---

## 8. 可观测性与反馈（Observability / Feedback）

**这一族只有库面，而且是部署方自选的接入面**：CLI、HTTP 网关、WS、MCP 四张面都不挂载导出器，
`atst serve` 起来之后不会有人来抓 `/metrics`，指标写入只发生在库内部那几处埋点。四个
导出器与指标门面都在本节有说明——能被 import 的对外面必须在这里读得到。

### 指标门面（`atst.observability.metrics`）

指标门面上的每一格都由模块级单例 `metrics` 持有，`render()` / `render_prometheus()` 出文本、
`snapshot()` 出 dict。下表第一列与注册表现值双向锁死
（`test_interfaces_metric_series_table_matches_the_registry`），第二列是类型与标签，第三列是
**当前真的在写它的位置**——只有"有人写"的读数才是测量值。

| 序列 | 类型（标签） | 写入方 |
|---|---|---|
| `atst_protocol_parse_total` | counter（tier / family / command） | 三层解析分派出口 `atst/protocol/registry.py` |
| `atst_protocol_parse_confidence` | histogram（family / command） | 同上，只记 L1/L2 两档 |
| `atst_request_total` | counter（command / status） | 传输层两条路径（同步池 + 异步客户端） |
| `atst_request_duration_seconds` | histogram（command） | 同上 |
| `atst_stream_events_total` | counter（kind） | 流式背压丢弃钩子 `atst/streaming/engine.py` |
| `atst_stream_reconnects_total` | counter | 断线恢复那一轮 tick |
| `atst_stream_backpressure` | gauge | 同上，取丢弃时的队列长度 |
| `atst_errors_total` | counter（error_type） | 传输层两条路径的异常出口 |

便捷函数 `record_parse` / `record_request` / `record_stream_event` / `record_reconnect` /
`record_error` 与 `set_backpressure` 都写到这个单例上，全部**吞掉自身异常**：指标失败绝不许把
一次成功的请求变成失败。`instrument_client(client)` 给调用方自己的客户端套一层上报壳，
不需要改业务代码。

指标门面上没有 `atst_active_connections`：全仓没有任何连接生命周期事件写它，一根恒为初值的
对外仪表会把"运行时没有活连接"说成实测值，而池里此刻可能正挂着好几条。要这个数，得先在
transport 层补一条与 retire/drain 同刻度的连接钩子（两条池路径都要），而不是先注册再等人喂。

### 导出器

```python
from atst.observability import PrometheusExporter, StatsdExporter, OtelExporter, start_exporter
```

| 导出器 | 公开出口 | 落点与口径 |
|---|---|---|
| `PrometheusExporter` | `render()`、`write_to_file(path)`、`serve(host="127.0.0.1", port=9090)`、`stop()` | 文本快照 / 文件快照 / HTTP 端点。`write_to_file` 写失败只记日志不抛；`serve()` 起 `ThreadingHTTPServer` 并阻塞，默认只监听回环，`0.0.0.0` 是显式 opt-in，鉴权与防火墙由部署方负责 |
| `StatsdExporter` | `push()`、`push_all()`、`flush()`、`start_pushing(interval=…)`、`stop_pushing()`、`close()` | UDP 逐指标推送。`start_pushing()` 起后台 daemon 线程，重复调用先停旧线程再起新的；`interval <= 0` 记一条 info 后**不启动**；`stop_pushing()` 幂等且线程安全 |
| `OtelExporter` | `export_metrics()`、`export_spans(spans=None)`、`send(payload, kind=…)`、`last_error` | 构造 OTLP JSON 并按 HTTP 上报。本库不产 span、也没有 OTel SDK 依赖，`export_spans()` 的输入是调用方自己的追踪数据；不给 `endpoint` 时 `send()` 返回 `{"error": …}` 而不是抛异常 |
| `start_exporter` | `(kind, metrics=None, **kwargs)` | 上面三类的构造糖，`kind` 取 `prom` / `prometheus` / `statsd` / `otel`，其余关键字参数原样透传给对应类 |

三个导出器都只**读**指标门面（`extra_headers=` 除外，那是给 `/metrics` 响应加头的旋钮），
反向接线一概没有：库不会替你起线程、不会替你落盘。线程与文件的生命周期归创建方，
这一条由 `tests/architecture/test_resource_lifecycle_gates.py` 的判据盯住
（`StatsdExporter.start_pushing` 在它的归属表里）。

### 反馈上报（`atst.feedback`）

| 名字 | 出口 | 口径 |
|---|---|---|
| `FeedbackReporter` | `report_error`、`report_usage`、`report_profile`、`enabled`、`dry_run` | 开关是环境变量而不是构造参数：`ATST_FEEDBACK=1` 才真发、取 dry-run 值才只构造不发送，两者都不是时三支 report 直接返回 `False`。上报前经过 7 步脱敏，`store_dir=` 可改成本地落盘 |
| `TelemetryCollector` | `enable`、`disable`、`record_event`、`flush`、`events`、`count`、`clear` | 独立的事件缓冲，opt-in：`enable()` 之后 `record_event` 才写入，`disable()` 之后的调用静默忽略。本库运行时不会自己 enable 它——它是给调用方攒自己那侧事件用的 |
| `UserStats` | `record_command`、`record_error`、`total_commands`、`total_errors`、`average_latency`、`latency_stddev`、`commands_per_second`、`errors_by_type`、`snapshot`、`reset` | 纯本地统计，不发网络 |

---

## 完整模块索引

详见 [API 参考索引](README.md)。

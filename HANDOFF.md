# US Stock AI Paper Trader — 云端交接文档（HANDOFF）

> 本文档用于将本项目从本地对话平滑交接至 **Antigravity 云端（Remote Agents）** 独立运行。云端 Agent 首次接手时，请先通读本文件与 `CLOUD_PROMPTS.md`。

---

## 1. 项目定位与安全红线

- **唯一用途：Alpaca Paper 模拟盘**。`AlpacaPaperBroker`（`src/brokers/alpaca_broker.py`）已在代码层硬锁定仅允许访问 `https://paper-api.alpaca.markets`，严禁切换或绕过至实盘域名。
- **零泄露原则**：严禁在任何日志、回复或 Git 提交中打印或写入 `ALPACA_API_SECRET`；凭据仅通过环境变量 `ALPACA_API_KEY` 与 `ALPACA_API_SECRET` 注入（`.env` 已被 `.gitignore` 忽略）。
- **零第三方依赖**：纯 Python 3.12 标准库实现，云端 Linux 环境直接使用 `python3 trader.py ...` 即可运行，无需 `pip install`。

---

## 2. 交易风格与首轮持仓交接（Batch #1，2026-12-15 开盘建仓）

- **整体风格**：**攻守兼备（AI/云计算相对强势龙头 + 非科技板块催化分散 + 定义风险 31-DTE 月度期权）**。
- **仓位思路**：首轮动用约 38–40% 资金建立底仓与期权卫星仓，保留约 60% 现金作为加仓或回撤缓冲；计划明细保存在 `data/plans/plan_20261215_batch1.json`。

### 首轮下单与已知成交状态（截至交接前最后一次查询）
> **云端接手首跑必做**：由于交接前 3 笔正股市价单刚提交不久且本地旧 `.env` 已随重新生成密钥而失效，云端首次唤醒后请先执行 `python3 trader.py status` 与 `python3 trader.py orders --status all`，核对 `AVGO`、`AMZN`、`UNH` 的实际成交均价与账户最新总权益。

| 标的 / OCC 合约 | 方向与类型 | 数量 | 下单状态 / 已知均价 | 目标权重 | 核心买入逻辑 | 止损 / 失效条件 |
|---|---|---:|---|---|---|---|
| `AVGO` | `BUY` 市价 (`day`) | 33 股 | 已提交（`bf90def6-1874-4010-8a52-941c25112260`） | ~12% | AI ASIC/网络最强趋势龙头（+14.8% 5D、+9.1% vs SMA20、RSI 59），承接轮动资金 | 日线收破 SMA20（`$328`）或 `-8%` 跟踪止损 |
| `AMZN` | `BUY` 市价 (`day`) | 46 股 | 已提交（`c42d93bd-20b7-492c-a7de-45f96fb8d0dc`） | ~12% | 低波大盘核心压舱石（Vol20 38%），站回 SMA20（`$255.87`） | 日线收破 `$245`（跌破 SMA20 约 `5%`） |
| `UNH` | `BUY` 市价 (`day`) | 29 股 | 已提交（`c6ab79c2-6395-40be-a801-e15574218f05`） | ~10% | 非科技医疗分散配置 + 联邦 Medicaid 保费诉讼驳回利空出尽 + 超跌（RSI 33.7） | 日线收破 20 日低点 `$321` |
| `TSLA270115C00390000`<br>*(2027-01-15 $390 Call)* | `BUY` 限价 `$15.00` (`day`) | 2 张 | **已成交 `$14.00`**（权利金 `$2,800`，`8c4b45a3-d3ff-4d87-86f3-63c3ed3c2e70`） | ~2.7% | 欧盟通过 Tesla 辅助驾驶审批催化 + 31 DTE IV `46.6%` 低于 20D 实现波动率 `72.9%` | 正股收盘跌破 `$355` 或期权亏 `-40%` 止损；盈利 `+60%`～`+100%` 考虑分批/全部止盈 |
| `MSFT270115C00450000`<br>*(2027-01-15 $450 Call)* | `BUY` 限价 `$12.20` (`day`) | 2 张 | **已成交 `$11.50`**（权利金 `$2,300`，`628772f4-a596-47cb-b10c-5ec73ba3f096`） | ~2.2% | 质优大盘超跌反弹（-16.2% 20D、RSI 33.5、IV `34.6%`） | 正股收盘跌破 `$420` 或期权亏 `-40%` 止损 |

### 明确观望标的（`HOLD`）
- **`NVDA`**：受延长云客户账期与对华部分低端芯片停运消息压制，20D 波动率达 `136%`，等价格企稳后再介入。
- **`ADBE`**：刚遭 Phillip Securities 下调评级至 Reduce（目标价 `$175`），暂不接飞刀。

---

## 3. 观察股池与硬风控参数（`config.json`）

### 观察股池（28 只，已验证 Alpaca 可交易且均支持期权）
`AMZN, MSTR, ANT, CRCL, GOOG, SPCX, UNH, NVO, CRWV, LLY, ORCL, ARM, AVGO, NVDA, WMT, SMCI, IBM, ADBE, AMD, SONY, MU, DELL, QCOM, MSFT, AAPL, TSLA, INTC, QQQ`

### 正股与组合风控（`risk`）
- `max_position_pct`: `0.20`（单只正股持仓上限 20% 总权益）
- `min_cash_pct`: `0.15`（账户最低保留 15% 现金）
- `max_order_notional_usd`: `15000.0`（单笔正股下单上限 `$15,000`）
- `max_open_positions`: `6`（最多同时持有 6 个持仓，含期权合约各自独立计数）
- `max_daily_orders`: `null`（**已按用户要求取消每日下单次数上限**）
- `allow_short`: `false`（禁止正股做空）
- `enforce_watchlist`: `true`（买入标的/期权对应正股必须在 28 股池内）

### 期权风控（`options`，Alpaca 账户 Level 3，本地代码强制收紧为 Level 2 安全模式）
- `enabled`: `true`，`max_level`: `2`，`allow_naked_short`: `false`
  - 允许：买入开仓（Long Call / Long Put）、卖出平仓（Sell to Close）、有足额 100 股/张正股覆盖的备兑看涨（Covered Call）。
  - 禁止：一切裸卖空期权（Naked Short）。
- `max_option_order_usd`: `3500.0`（单笔期权买单上限 `$3,500`）
- `max_single_option_pct`: `0.05`（单个期权合约市值上限 5% 总权益）
- `max_total_options_pct`: `0.15`（全部期权多头总敞口上限 15% 总权益）
- `min_dte` / `max_dte`: `7` ～ `60` 天（禁止买入 7 天内末日期权）
- `max_bid_ask_spread_pct`: `0.12`（买卖点差超过中间价 12% 自动拦截）
- 订单规范：期权只接受整数张（`qty`）、`time_in_force="day"`，且 Alpaca 计算保证金/成本自动按 `100x` 合约乘数核算。

---

## 4. 云端日常运维与操作手册

### 常用 CLI 命令（Linux 云端使用 `python3`）
```bash
python3 trader.py status                                        # 查账户、持仓、挂单与 is_open 状态
python3 trader.py brief                                         # 生成 28 股池技术指标 + 新闻 + 近平值期权简报
python3 trader.py options TSLA --min-dte 7 --max-dte 45         # 查指定标的期权链与 Greeks
python3 trader.py execute --plan data/plans/my_plan.json --dry-run  # 强制风控预检（不真正下单）
python3 trader.py execute --plan data/plans/my_plan.json        # 正式提交模拟盘订单
python3 trader.py orders --status all                           # 查当日/历史委托及成交价
python3 trader.py cancel <order_id>                             # 撤销未成交挂单
python3 trader.py review                                        # 生成 Markdown 复盘报告
python3 -m unittest discover -s tests -v                        # 运行 20 项单元测试
```

### 三个定时巡检分工（详见 `CLOUD_PROMPTS.md`）
1. **开盘巡检（`CRON_TZ=America/New_York 35 9 * * 1-5`）**：避开开盘前 5 分钟宽点差，检查 `is_open` → `brief` → 止损止盈与新信号建仓。
2. **盘中 1 点巡检（`CRON_TZ=Asia/Shanghai 0 1 * * 2-6`）**：监控正股与期权盘中表现、突发新闻，仅触发风控或高确定性机会时动作。
3. **收盘前 10 分钟巡检（`CRON_TZ=America/New_York 50 15 * * 1-5`）**：处理未成交当日挂单、核查日线收盘止损位及期权 DTE/隔夜风险，输出 `review` 总结。

### 实战注意事项
1. **休市守卫**：每次定时唤醒先看 `status` 输出的 `is_open`，遇到美股周末或节假日休市直接跳过，不用 `--allow-after-hours` 强推。
2. **免费行情源限制**：`config.json` 已固定股票走 `iex`、期权走 `indicative`（Alpaca 免费层权限），请勿改成 `sip`/`opra` 以免 403。
3. **期权下单技巧**：先看 `options <SYM>` 确认实时 `Bid/Ask/Spread`，限价按 `$0.05` 取整并略高于 `Ask`（同时确保不超 `$3,500` 上限）提高即时成交率。
4. **云端无状态说明**：云端每次新对话沙箱内的 `data/journal.jsonl` 可能为空，所有仓位、资金、挂单真实状态一律以 Alpaca API（`status` / `orders --status all`）为准；每次交易仍按 `plan JSON -> --dry-run -> execute -> status & review` 流程走完。

---

## 5. 核心代码结构速查

| 路径 | 职责 |
|---|---|
| `trader.py` | CLI 入口（`status` / `brief` / `options` / `execute` / `review` / `orders` / `cancel`） |
| `config.json` | 股池（28 只）、Alpaca 免费源配置、正股与 Level-2 期权风控阈值 |
| `src/risk.py` | `RiskEngine` 硬风控拦截（仓位、现金、点差、DTE、覆盖备兑与防裸卖空） |
| `src/brokers/alpaca_broker.py` | Alpaca Paper 接口封装（含分页拉 K 线、期权链按现价 ±20% 与到期窗过滤） |
| `src/brokers/local_broker.py` | 离线本地演练模拟器（Black-Scholes 期权定价与自动结算） |
| `src/briefing.py` | 汇总账户、持仓、技术指标、自动筛选期权候选与最新新闻 |
| `src/indicators.py` / `src/options.py` | SMA/RSI/波动率/量比计算与 OCC 期权符号解析/Black-Scholes 希腊字母 |
| `src/journal.py` | `journal.jsonl` 日志、订单计数与 Markdown 复盘报告生成 |
| `tests/test_trader.py` | 20 项完整单元测试 |
| `CLOUD_PROMPTS.md` | Antigravity 云端环境变量与 3 个 `/automation` 提示词模板 |

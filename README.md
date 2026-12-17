# 美股 AI 模拟交易系统（US Stock AI Paper Trader）

一套**零第三方依赖**（纯 Python 3.12 标准库）的美股 AI 模拟盘框架，开箱支持两种模式：
1. **本地演练模式（`local`）**：无需网络与 API Key，内置 35 个模拟交易日的美股行情与新闻催化，支持正股与期权（Black-Scholes 定价 + Greeks）撮合、滑点、逐日推演（`sim-step`）与复盘报告。
2. **Alpaca Paper Trading 模式（`alpaca`）**：直连 Alpaca 官方模拟盘 REST API，硬锁死仅允许访问 `https://paper-api.alpaca.markets`（从代码层面拒绝实盘域名），免费提供 $100,000 模拟资金与真实美股/期权行情。

---

## 1. 快速开始（本地演练模式）

在项目目录打开终端，直接使用 `trader.cmd`：

```bat
REM 1. 查看模拟账户状态
.\trader.cmd status

REM 2. 生成大盘基准 + 7日财报/宏观日历 + 市场头条 + 技术指标 + 期权候选 + 完整新闻简报（给 AI 决策用）
.\trader.cmd brief

REM 2.5 查看某只股票的多源新闻（Alpaca + Google News）或期权链与 Greeks（例如 NVDA / MU）
.\trader.cmd news MU --days 5
.\trader.cmd options NVDA

REM 3. 用风控引擎预演下单计划（dry-run，不实际成交）
.\trader.cmd execute --plan examples\sample_plan.json --dry-run

REM 4. 正式提交模拟单
.\trader.cmd execute --plan examples\sample_plan.json

REM 5. 推进到下一个模拟交易日并查看净值变化
.\trader.cmd sim-step

REM 6. 生成 Markdown 复盘报告
.\trader.cmd review

REM 7. 需要重新开始时重置本地模拟盘
.\trader.cmd reset-local
```

---

## 2. 接入 Alpaca 美股模拟盘 API

1. 前往 [Alpaca Markets](https://app.alpaca.markets/signup) 注册免费账号并进入 **Paper Trading** 控制台生成 API Key / Secret。
2. 复制 `.env.example` 为 `.env`，填入你的模拟盘密钥：
   ```env
   ALPACA_API_KEY=你的_PAPER_KEY
   ALPACA_API_SECRET=你的_PAPER_SECRET
   ```
3. 使用 `--broker alpaca` 临时指定，或把 `config.json` 中的 `"broker": "local"` 改为 `"broker": "alpaca"`：
   ```bat
   .\trader.cmd --broker alpaca status
   .\trader.cmd --broker alpaca brief
   ```
   > 说明：免费版 Alpaca 正股行情默认使用 `feed=iex`，期权行情默认使用 `options_feed=indicative`（已在 `config.json` 配好）。若在盘外测试下单，可加 `--allow-after-hours`。如果要在 Alpaca 模拟盘跑期权，请在 Alpaca Paper 后台的 Account Settings 中确认已开启 **Options Trading Level 2**（部分模拟账户默认已开或需一键升级）。

---

## 3. 代码级硬风控规则（`config.json -> risk`）

每笔 AI 决策在真正发单前都必须通过 `src/risk.py` 的批量累积风控校验：

| 参数 | 默认值 | 说明 |
|---|---:|---|
| `max_position_pct` | `0.20` | 单只股票持仓市值上限（占总净值 20%） |
| `min_cash_pct` | `0.15` | 最低现金保留比例（至少保留 15% 现金） |
| `max_order_notional_usd` | `15000` | 单笔订单最大金额（$15,000） |
| `max_open_positions` | `null` | 持仓数量上限（默认不限，设为正整数则生效） |
| `max_daily_orders` | `5` | 每日最多执行 5 笔交易 |
| `allow_short` | `false` | 禁止裸卖空 |
| `enforce_watchlist` | `true` | 买入标的必须在 `watchlist` 白名单内 |

### 期权专属风控（`config.json -> options`，默认开启 Level 2 权限）

允许 **Long Call / Long Put**、**平仓卖出** 以及 **Covered Call**（需持有 ≥ 100 股对应正股），**严禁裸卖空期权（`allow_naked_short=false`）**：

| 参数 | 默认值 | 说明 |
|---|---:|---|
| `enabled` | `true` | 是否允许 AI 交易期权 |
| `max_level` | `2` | 权限等级（Level 2：Long Call/Put + Covered Call） |
| `max_option_order_usd` | `3500` | 单笔期权订单金额上限（合约按 100 股乘数计算） |
| `max_single_option_pct` | `0.05` | 单个期权合约总市值上限（占总净值 5%） |
| `max_total_options_pct` | `0.15` | 全部期权多头总敞口上限（占总净值 15%） |
| `min_dte` / `max_dte` | `7` / `60` | 仅允许买 7–60 天到期的合约（避免末日彩票） |
| `max_bid_ask_spread_pct` | `0.12` | 买卖价差超过 12% 自动拦截（防止买进流动性极差合约） |

---

## 4. 常见工作流（AI 自主交易闭环）

1. 运行 `.\trader.cmd brief` 拉取最新持仓、大盘及行业基准（`SPY/QQQ/SMH/TLT` 等）、未来 7 天个股财报与美国宏观日历（CPI/PPI/非农/FOMC）、Google/CNBC 市场头条、技术指标（1D/5D/20D 涨跌幅、SMA5/SMA20、RSI14、20D 年化波动率、量比）与完整多源新闻；需要深入排查单只标的时可运行 `.\trader.cmd news <SYMBOL>`。
2. 把简报交给 AI，由 AI 输出符合 `examples/sample_plan.json` 格式的交易计划（包含 `action`、`notional_usd` 或 `qty`、`thesis` 买入逻辑与 `invalidation` 失效条件）。
3. 运行 `.\trader.cmd execute --plan <plan.json>`，通过硬风控后自动下单并写入 `data/journal.jsonl`。
4. 跑通几轮后，可使用 `/schedule` 让 Agent 在每个美股交易日定时执行 `brief` → 研判 → `execute` → `review`。

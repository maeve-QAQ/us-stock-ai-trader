# US Stock AI Paper Trader — 云端交接文档（HANDOFF）

> 本文档是跨日云端交易会话的**唯一策略交接记忆**。每个美股交易日开盘将开启一个**全新云端会话**（从 GitHub `origin/main` 重新克隆），接手 AI 必须先通读本文件，尾盘 AI 在收盘前必须更新本文件并 `git commit && git push origin main` 交给下一个交易日。

---

## 1. 项目定位与安全红线

- **唯一用途：Alpaca Paper 模拟盘**。`AlpacaPaperBroker`（`src/brokers/alpaca_broker.py`）已在代码层硬锁定仅允许访问 `https://paper-api.alpaca.markets`，严禁切换或绕过至实盘域名。
- **零泄露原则**：严禁在任何日志、回复、交接文档或 Git 提交中打印或写入 `ALPACA_API_SECRET`（及 `ALPACA_API_KEY`）；凭据仅通过环境变量注入（`.env` 已被 `.gitignore` 忽略）。
- **零第三方依赖**：纯 Python 3.12 标准库实现，云端 Linux 环境直接使用 `python3 trader.py ...` 即可运行，无需 `pip install`。

---

## 2. 账户快照、当前持仓与交接状态（截至 2026-12-16 15:50 ET 收盘前）

- **整体风格**：**攻守兼备（AI/云计算相对强势龙头 + 财报催化突破 + 非科技板块分散 + 定义风险月度期权）**。
- **账户快照**（以实时 `python3 trader.py status` / `review` 为准）：
  - **总权益（Equity）**：`$98,712.50`（相对 `$100,000.00` 基线 `-1.29%`，今日自前日 `$98,329.63` 回升 `+$382.87`）
  - **可用现金（Cash）**：`$52,440.15`（`53.1%`，远高于 `15%` 最低现金要求，安全垫充裕）
  - **持仓数量**：`6` 个（4 只正股 + 2 份 30-DTE 月度期权，期权总敞口 `3.6%`，远低于 `15%` 上限；`max_open_positions` 为 `null` 无数量上限，后续可在单股 20%、期权总敞口 15% 与最低现金 15% 风控内自由开新仓或加仓）
  - **未成交挂单**：`0` 笔

### 当前持仓清单（6 个，全部已成交）

| 标的 / OCC 合约 | 方向与数量 | 实际成交均价 | 收盘参考价 | 仓位权重 | 核心买入逻辑 | 止损 / 止盈 / 失效条件 |
|---|---|---:|---:|---:|---|---|
| `AVGO` | 正股多头 `33` 股 | `$357.05` | `$363.88` | `12.2%` | AI ASIC/网络最强趋势龙头（今日大涨 `+3.76%`，5D `+14.74%`，高于 SMA20 `$328.65` 约 `+10.62%`）；**Bernstein 芯片首选催化延续 + Broadcom 推出 TrueSource 数据安全自动化扫描** | 日线收破 SMA20（`$328.65`）或 `-8%` 跟踪止损 |
| `AMZN` | 正股多头 `46` 股 | `$256.43` | `$250.17` | `11.7%` | 低波大盘核心压舱石（Vol20 `37.7%`），尾盘站稳 `$250` 上方，ButterflyMX 与 Amazon Key 展开 25,000+ 处房产门禁配送整合 | 日线收破 `$245`（跌破 SMA20 约 `5%`） |
| `UNH` | 正股多头 `29` 股 | `$341.52` | `$339.36` | `10.0%` | 非科技医疗防守配置 + **今日盘中公布 2027 财年展望与药房服务战略重组，尾盘正式宣布 2027 财年 50 亿美元股票回购计划**；股价自早盘低位 `$329.79` 强劲回升至成本线附近（浮亏大幅收窄至 `-0.63%`） | 日线收破 20 日低点 `$321` |
| `ORCL` | 正股多头 `83` 股 | `$108.16` | `$112.35` | `9.4%` | FY27 Q2 财报营收同比 `+38%` 强劲动能延续，全天大涨 `+3.53%` 稳站 SMA20（`$104.83`）上方，浮盈扩至 `+3.87%` | 日线收破 `$100.00`（财报缺口失效）或 `-8%` 跟踪止损 |
| `TSLA270115C00390000`<br>*(2027-01-15 $390 Call)* | 期权多头 `2` 张 | `$14.00` | `$10.30`<br>*(Bid/Ask `$10.15/$10.45`)* | `2.1%` | 欧盟辅助驾驶审批通过 + **今日最新催化：特斯拉正式向加州 DMV 申请无安全员无人驾驶测试许可**；正股收报 `$365.41`（稳守 `$355` 上方）；剩余 30 DTE（IV `45.8%`，Delta `+0.35`），无临期衰减风险 | 正股日线收盘跌破 `$355` 或期权亏 `-40%`（`<= $8.40`）止损；盈利 `+60%`～`+100%` 考虑分批/全部止盈 |
| `MSFT270115C00450000`<br>*(2027-01-15 $450 Call)* | 期权多头 `2` 张 | `$11.50` | `$7.65`<br>*(Bid/Ask `$7.50/$7.80`)* | `1.5%` | **【早盘关键盯盘验证成功】**正股早盘开在 `$421.99` 后坚决守住 `$420.00` 临界支撑，收盘收于 `$423.51`（RSI `23.8` 维持极度超卖）；期权价格自早盘触及的 `$6.95-$7.00` 低位强势反弹至 `$7.65`（守稳 `$6.90` 止损位）；剩余 30 DTE，等待超卖强修复 | 若 `MSFT` 日线/开盘放量跌破 `$420` 或期权价触及 `<= $6.90`（`-40%`）果断止损 |

### 明日重点关注标的（Watchlist Focus）
- **`AMD`**：今日受与 Deloitte 宣布企业计算现代化、云迁移与 AI 战略合作强劲催化，放量暴涨 `+10.33%` 至 `$459.36`，放量收复 SMA20（`$441.32`），明日重点关注趋势延续性。
- **`MU`**：与 Apple 达成 85 亿美元本土制造先进内存战略协议，今日放量大涨 `+8.51%` 至 `$805.83`（高出 SMA20 `+14.77%`），关注高位整固后的介入点或期权平价流动性改善。
- **`ARM`**：联合 Anthropic 合作开发机器人物理 AI 软硬件标准（Model Hardware Standard），大涨 `+9.70%` 至 `$172.08`（突破 SMA20 `$165.33`），形态优异。

### 明确观望标的（`HOLD`）
- **`LLY`**：因主动撤回此前关于 Foundayo 获欧盟批准的官方通报，存在监管舆情不确定性，日线跌 `-1.66%`，继续回避。
- **`NVDA`**：虽随半导体反弹收涨 `+3.54%`（`$123.77`），但受 Dan Niles 清仓与账期延长利空压制，20D 波动率仍达 `137.7%` 且处于 SMA20（`$140.28`）下方 `-11.77%`，继续观望企稳。
- **`ADBE`**：Phillip Securities 下调评级至 Reduce（目标价 `$175`），反弹力度偏弱，继续回避。
- **`SPCX`**：面临与 AT&T 的 FCC 800MHz 频谱欺诈指控纠纷，股价受挫，继续观望。

### 近期执行记录
- **2026-12-15 开盘（Batch #1，计划见 `data/plans/plan_20261215_batch1.json`）**：全部成交——买入 `AVGO` 33 股 @ `$357.05`、`AMZN` 46 股 @ `$256.43`、`UNH` 29 股 @ `$341.52`、`TSLA270115C00390000` 2 张 @ `$14.00`、`MSFT270115C00450000` 2 张 @ `$11.50`。
- **2026-12-15 盘中测试加仓（Batch #2，计划见 `data/plans/plan_20261215_batch2.json`）**：买入 `ORCL` 83 股 @ `$108.16`（订单 `7a30225c-fe7b-4997-b620-e5db422b0374`），验证云端实盘交易链路畅通。
- **2026-12-15 尾盘巡检（美东 15:50）**：0 笔未成交挂单；6 笔持仓均未触发止损/失效位，两份期权均剩 31 DTE、总敞口 `3.8%`，隔夜风险可控，尾盘不调仓；已生成复盘报告 `data/reports/report_20261215_205113.md` 并更新交接文档。
- **2026-12-16 全天交易与巡检（美东 09:35 / 12:00 / 15:50）**：
  - **开盘（09:35）**：`git pull` 同步并通读交接文档，核查 `is_open=True`；成功预约盘中（北京 01:00）与尾盘（美东 15:50）两个单会话定时任务；重点盯盘 `MSFT` 开盘防守位 `$420`（最低 `$421.99` 坚决守住，期权 Mid `$7.50` 守住 `$6.90` 止损位）；早盘执行计划 `data/plans/plan_20261216_morning.json`，坚持持有纪律不盲目追高。
  - **盘中（12:00 / 北京 01:00）**：`MSFT` 回升至 `$423.95`，期权自早盘低位反弹至 `$8.15`（`+16.4%`）；`UNH` 自 `$329.79` 大幅回升至 `$338.17`；执行盘中计划 `data/plans/plan_20261216_intraday.json`，全部持仓安全，维持 53.5% 现金防守。
  - **尾盘（15:50）**：0 笔未成交挂单；6 笔持仓全部守稳风控线，总权益回升至 `$98,712.50`（单日回升 `+$382.87`）；生成尾盘计划 `data/plans/plan_20261216_close.json` 并生成复盘报告 `data/reports/report_20261216_205058.md`；两份期权均剩 30 DTE、总敞口 `3.6%`，隔夜风险健康，全员持仓过夜。

---

## 3. 观察股池与硬风控参数（`config.json`）

### 观察股池（28 只，已验证 Alpaca 可交易且均支持期权）
`AMZN, MSTR, ANT, CRCL, GOOG, SPCX, UNH, NVO, CRWV, LLY, ORCL, ARM, AVGO, NVDA, WMT, SMCI, IBM, ADBE, AMD, SONY, MU, DELL, QCOM, MSFT, AAPL, TSLA, INTC, QQQ`

### 正股与组合风控（`risk`）
- `max_position_pct`: `0.20`（单只正股持仓上限 20% 总权益）
- `min_cash_pct`: `0.15`（账户最低保留 15% 现金）
- `max_order_notional_usd`: `15000.0`（单笔正股下单上限 `$15,000`）
- `max_open_positions`: `null`（**已按用户要求取消持仓数量上限**，由单股 20%、期权 15% 与最低现金 15% 控制风险）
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

## 4. 云端日常运维与每日单会话交接机制

### 常用 CLI 命令（Linux 云端使用 `python3`）
```bash
python3 trader.py status                                        # 查账户、持仓、挂单与 is_open 状态
python3 trader.py brief                                         # 生成基准指数 + 7日财报/宏观日历 + 头条 + 技术指标 + 基本面快照 + 期权 + 完整新闻简报
python3 trader.py fundamentals [SYM1 SYM2 ...]                  # 查全股池基本面表，或对比指定标的估值/增速/利润率/自由现金流/资产负债表（如 GOOG AMZN）
python3 trader.py news MU --days 5 --limit 8                    # 查指定标的 Alpaca 正文 + Google News 最新报道
python3 trader.py options TSLA --min-dte 7 --max-dte 45         # 查指定标的期权链与 Greeks
python3 trader.py execute --plan data/plans/my_plan.json --dry-run  # 强制风控预检（不真正下单）
python3 trader.py execute --plan data/plans/my_plan.json        # 正式提交模拟盘订单
python3 trader.py orders --status all                           # 查当日/历史委托及成交价
python3 trader.py cancel <order_id>                             # 撤销未成交挂单
python3 trader.py review                                        # 生成 Markdown 复盘报告
python3 -m unittest discover -s tests -v                        # 运行 32 项单元测试
```

### 每日单会话联动架构（每天 1 个新对话，跨日靠 GitHub `HANDOFF.md` 交接）
1. **开盘巡检（唯一循环 Cron：`35 9 * * 1-5`，`America/New_York`，每次开新对话）**：
   - 先 `git pull --ff-only` 并完整通读 `HANDOFF.md`，再运行 `python3 trader.py status` 确认 `is_open`。
   - 若休市/节假日：简短说明并跳过（**不创建**当日盘中与尾盘一次性任务）。
   - 若已开盘：在当前新对话内，用 Python `zoneinfo` 精准计算当日两个一次性触发时间，并通过 `create_trigger`（`schedule_type="one_off"`、`resume_current_conversation=true`）预约**当日盘中巡检（北京次日 `01:00`）**与**当日尾盘巡检（美东当日 `15:50`）**，然后继续完成早盘 `brief` / `options` / 交易与汇报。
   - **严禁删除或修改每日循环的开盘 Cron 触发器**。
2. **盘中巡检（由当日开盘 AI 预约的 `one_off`，继续当日对话，北京时间次日 `01:00`）**：
   - 继承当日早盘上下文，检查 `is_open` → `brief` → 复核正股与期权盘中表现、止盈止损与突发新闻风险，仅在触发风控或高确定性机会时经 `--dry-run` 后执行。
3. **尾盘巡检（由当日开盘 AI 预约的 `one_off`，继续当日对话，美东当日 `15:50`）**：
   - 核查未成交挂单、日线收盘是否触及止损/失效位及期权 DTE/隔夜风险，必要时尾盘调仓并运行 `python3 trader.py review`。
   - **收盘交接必做（即使遇到半日市已提前收盘也要更新状态）**：更新 `HANDOFF.md` 中的账户快照、全部持仓（实际均价/现价/权重/核心逻辑/最新止损与失效条件）、观望标的与当日执行记录；仅 `git add HANDOFF.md`（及当日新增的 `data/plans/plan_*.json`，严禁添加 `.env` 或密钥），核查 `git diff --cached` 无密钥泄露后执行 `git commit` 与 `git pull --rebase origin main && git push origin main`，确保次日新对话克隆到最新交接文档。

### 实战注意事项
1. **休市守卫**：每次定时唤醒先看 `status` 输出的 `is_open`，遇到美股周末或节假日休市直接跳过，不用 `--allow-after-hours` 强推。
2. **免费行情源限制**：`config.json` 已固定股票走 `iex`、期权走 `indicative`（Alpaca 免费层权限），请勿改成 `sip`/`opra` 以免 403。
3. **期权下单技巧**：先看 `options <SYM>` 确认实时 `Bid/Ask/Spread`，限价按 `$0.05` 取整并略高于 `Ask`（同时确保不超 `$3,500` 上限）提高即时成交率。
4. **实盘状态优先**：新对话沙箱内的 `data/journal.jsonl` 为空，所有仓位、资金、挂单真实状态一律以 Alpaca API（`status` / `orders --status all`）为准，`HANDOFF.md` 负责承载策略逻辑、止损失效位与跨日记忆；每次交易严格走 `plan JSON -> --dry-run -> execute -> status & review`。
5. **基本面与估值核验（必做）**：`brief` 已内置全股池基本面快照表（市值、P/E、EV/EBITDA、TTM 营收与同比增速、营业利润率、ROE、自由现金流 FCF、净现金与一致目标价空间），且可通过 `python3 trader.py fundamentals <SYM1> <SYM2>` 对候选标的做深度横向对比（TradingView 主源 + SEC EDGAR XBRL 与本地缓存兜底）。**开新仓或同赛道二选一（如云/AI/科技巨头）时，必须结合基本面估值、盈利质量、CapEx/FCF 现金流与资产负债表综合决策，严禁只看短线 K 线与消息面拍板。**
6. **多源新闻与事件风控**：`brief` 已内置大盘/行业基准（`SPY/QQQ/SMH/TLT` 等）、未来 7 天个股财报日与美国宏观日历（CPI/PPI/非农/FOMC/PCE/GDP）、Google News/CNBC 市场头条及完整无截断持仓新闻；若某标的拟开仓或出现异动，务必结合 `python3 trader.py news <SYMBOL>` 与外部检索交叉验证买入逻辑，警惕 7 天内财报与重大宏观事件窗口。

---

## 5. 核心代码结构速查

| 路径 | 职责 |
|---|---|
| `trader.py` | CLI 入口（`status` / `brief` / `fundamentals` / `news` / `options` / `execute` / `review` / `orders` / `cancel`） |
| `config.json` | 股池（28 只）、大盘基准（10 只）、简报配置、Alpaca 免费源、正股与 Level-2 期权风控阈值 |
| `src/risk.py` | `RiskEngine` 硬风控拦截（仓位、现金、点差、DTE、覆盖备兑与防裸卖空） |
| `src/brokers/alpaca_broker.py` | Alpaca Paper 接口封装（含分页拉 K 线、期权链按现价 ±20% 与到期窗过滤、`include_content` 完整新闻） |
| `src/brokers/local_broker.py` | 离线本地演练模拟器（Black-Scholes 期权定价与自动结算） |
| `src/fundamentals.py` | 基本面数据模块（TradingView 批量抓取估值/成长/利润率/现金流/资产负债表，SEC EDGAR XBRL 与本地缓存兜底） |
| `src/market_intel.py` | 外部与离线情报模块（7 天财报日历、美联储/宏观经济日历、Google News/CNBC RSS 聚合） |
| `src/briefing.py` | 汇总账户、持仓、大盘基准、财报/宏观日历、技术指标、基本面快照、期权候选与多源无截断新闻 |
| `src/indicators.py` / `src/options.py` | SMA/RSI/波动率/量比计算与 OCC 期权符号解析/Black-Scholes 希腊字母 |
| `src/journal.py` | `journal.jsonl` 日志、订单计数与 Markdown 复盘报告生成 |
| `tests/test_trader.py` | 32 项完整单元测试 |
| `CLOUD_PROMPTS.md` | Antigravity 云端环境变量与定时提示词参考 |
| `HANDOFF.md` | 跨日云端交易交接文档（开盘必读、尾盘必更新并推送至 `origin/main`） |

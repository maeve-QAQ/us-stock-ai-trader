# US Stock AI Paper Trader — 云端交接文档（HANDOFF）

> 本文档是跨日云端交易会话的**唯一策略交接记忆**。每个美股交易日开盘将开启一个**全新云端会话**（从 GitHub `origin/main` 重新克隆），接手 AI 必须先通读本文件，尾盘 AI 在收盘前必须更新本文件并 `git commit && git push origin main` 交给下一个交易日。

---

## 1. 项目定位与安全红线

- **唯一用途：Alpaca Paper 模拟盘**。`AlpacaPaperBroker`（`src/brokers/alpaca_broker.py`）已在代码层硬锁定仅允许访问 `https://paper-api.alpaca.markets`，严禁切换或绕过至实盘域名。
- **零泄露原则**：严禁在任何日志、回复、交接文档或 Git 提交中打印或写入 `ALPACA_API_SECRET`（及 `ALPACA_API_KEY`）；凭据仅通过环境变量注入（`.env` 已被 `.gitignore` 忽略）。
- **零第三方依赖**：纯 Python 3.12 标准库实现，云端 Linux 环境直接使用 `python3 trader.py ...` 即可运行，无需 `pip install`。

---

## 2. 账户快照、当前持仓与交接状态（截至 2026-12-15 15:50 ET 收盘前）

- **整体风格**：**攻守兼备（AI/云计算相对强势龙头 + 财报催化突破 + 非科技板块分散 + 定义风险月度期权）**。
- **账户快照**（以实时 `python3 trader.py status` / `review` 为准）：
  - **总权益（Equity）**：`$98,329.63`（相对 `$100,000.00` 基线 `-1.67%`）
  - **可用现金（Cash）**：`$52,440.22`（`53.3%`，远高于 `15%` 最低现金要求）
  - **持仓数量**：`6` 个（4 只正股 + 2 份 31-DTE 月度期权，期权总敞口 `3.8%`，远低于 `15%` 上限；`max_open_positions` 已设为 `null` 无数量上限，后续可在单股 20%、期权总敞口 15% 与最低现金 15% 风控内自由开新仓或加仓）
  - **未成交挂单**：`0` 笔

### 当前持仓清单（6 个，全部已成交）

| 标的 / OCC 合约 | 方向与数量 | 实际成交均价 | 收盘参考价 | 仓位权重 | 核心买入逻辑 | 止损 / 止盈 / 失效条件 |
|---|---|---:|---:|---:|---|---|
| `AVGO` | 正股多头 `33` 股 | `$357.05` | `$355.28` | `11.9%` | AI ASIC/网络最强趋势龙头（1D `+2.22%`，5D `+14.18%`，高于 SMA20 `$327.89` 约 `+8.38%`）；**今日新增催化：Bernstein 将 Broadcom 列为芯片首选（Top Chip Pick）** | 日线收破 SMA20（`$328`）或 `-8%` 跟踪止损 |
| `AMZN` | 正股多头 `46` 股 | `$256.43` | `$251.40` | `11.8%` | 低波大盘核心压舱石（Vol20 `37.6%`），今日扩大 Amazon Now 30 分钟达至 300+ 美国社区；尾盘随大盘略回落至 SMA20（`$255.58`）下方 `1.6%` | 日线收破 `$245`（跌破 SMA20 约 `5%`） |
| `UNH` | 正股多头 `29` 股 | `$341.52` | `$338.64` | `10.0%` | 非科技医疗分散配置 + **今日再获联邦法官驳回 Medicare 欺诈诉讼**（叠加早盘 Medicaid 诉讼驳回，双利空出尽）+ 超跌 RSI `32.4` | 日线收破 20 日低点 `$321` |
| `ORCL` | 正股多头 `83` 股 | `$108.16` | `$108.68` | `9.2%` | FY27 Q2 财报营收同比 `+38%` 至 `$22.1B`、云基建强劲 + 推出 AI/Cloud Universal Credits，全天放量 `2.02x` 大涨 `+10.47%` 稳站 SMA20（`$104.99`）上方，RSI `49.1` 未过热 | 日线收破 `$100.00`（财报缺口失效）或 `-8%` 跟踪止损 |
| `TSLA270115C00390000`<br>*(2027-01-15 $390 Call)* | 期权多头 `2` 张 | `$14.00` | `$11.00`<br>*(Bid/Ask `$11.10/$11.45`)* | `2.2%` | 欧盟通过 Tesla 辅助驾驶审批催化，正股尾盘 `~$366.54`（`+1.24%`）；31 DTE（Mid `$11.27`，IV `46.6%`，Delta `+0.36`）无短期末日风险 | 正股日线收盘跌破 `$355` 或期权亏 `-40%`（`<= $8.40`）止损；盈利 `+60%`～`+100%` 考虑分批/全部止盈 |
| `MSFT270115C00450000`<br>*(2027-01-15 $450 Call)* | 期权多头 `2` 张 | `$11.50` | `$7.80`<br>*(Bid/Ask `$7.85/$8.15`)* | `1.6%` | **【明早首要风控盯盘】**正股尾盘回落至 `~$422.93`（`-1.10%`，RSI `29.5` 极度超卖），距 `$420` 止损位仅 `$2.93`；31 DTE（Mid `$8.00`，IV `35.5%`，Delta `+0.30`），期权浮亏 `-32.17%`（距 `-40%` 止损价 `$6.90` 仍有缓冲，消息面无利空） | **明早重点核查**：若 `MSFT` 日线/开盘放量跌破 `$420` 或期权价触及 `<= $6.90`（`-40%`）果断止损 |

### 明日重点关注标的（Watchlist Focus）
- **`LLY`**：Morgan Stanley 上调目标价至 `$1,795`（原 `$1,596`）+ Zepbound/Foundayo 上线 Hims & Hers，关注能否收复 SMA20（`$1,389`）。
- **`NVO`**：获巴西 ANVISA 批准 FREHEMGO + Phase 3 HIBISCUS 试验积极结果，尾盘收涨 `+1.20%` 至 `$39.92`，逼近 SMA20（`$40.41`）。
- **`AMD`**：今日反弹 `+3.59%` 至 `$421.56`（逐步逼近 SMA20 `$443.93`），关注次日延续性。

### 明确观望标的（`HOLD`）
- **`NVDA`**：尾盘收弱至 `~$120.12`（`-2.60%`，RSI `26.9`），受延长云客户账期与对华部分低端芯片停运消息压制，20D 波动率达 `136.6%`，等价格企稳后再介入。
- **`ADBE`**：尾盘放量 `1.54x` 下跌 `-2.66%`（`~$198.97`），遭 Phillip Securities 下调评级至 Reduce（目标价 `$175`），暂不接飞刀。
- **`SPCX`**：连涨偏离 SMA20 `+9.4%`（`~$149.87`，5D `+11.1%`）且存在 AI 子公司合并诉讼新闻，等待回踩观察。

### 近期执行记录
- **2026-12-15 开盘（Batch #1，计划见 `data/plans/plan_20261215_batch1.json`）**：全部成交——买入 `AVGO` 33 股 @ `$357.05`、`AMZN` 46 股 @ `$256.43`、`UNH` 29 股 @ `$341.52`、`TSLA270115C00390000` 2 张 @ `$14.00`、`MSFT270115C00450000` 2 张 @ `$11.50`。
- **2026-12-15 盘中测试加仓（Batch #2，计划见 `data/plans/plan_20261215_batch2.json`）**：买入 `ORCL` 83 股 @ `$108.16`（订单 `7a30225c-fe7b-4997-b620-e5db422b0374`），验证云端实盘交易链路畅通。
- **2026-12-15 尾盘巡检（美东 15:50）**：0 笔未成交挂单；6 笔持仓均未触发止损/失效位，两份期权均剩 31 DTE、总敞口 `3.8%`，隔夜风险可控，尾盘不调仓；已生成复盘报告 `data/reports/report_20261215_205113.md` 并更新交接文档。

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
python3 trader.py brief                                         # 生成 28 股池技术指标 + 新闻 + 近平值期权简报
python3 trader.py options TSLA --min-dte 7 --max-dte 45         # 查指定标的期权链与 Greeks
python3 trader.py execute --plan data/plans/my_plan.json --dry-run  # 强制风控预检（不真正下单）
python3 trader.py execute --plan data/plans/my_plan.json        # 正式提交模拟盘订单
python3 trader.py orders --status all                           # 查当日/历史委托及成交价
python3 trader.py cancel <order_id>                             # 撤销未成交挂单
python3 trader.py review                                        # 生成 Markdown 复盘报告
python3 -m unittest discover -s tests -v                        # 运行 20 项单元测试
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
| `CLOUD_PROMPTS.md` | Antigravity 云端环境变量与定时提示词参考 |
| `HANDOFF.md` | 跨日云端交易交接文档（开盘必读、尾盘必更新并推送至 `origin/main`） |

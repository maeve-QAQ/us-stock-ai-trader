# US Stock AI Paper Trader — 云端交接文档（HANDOFF）

> 本文档是跨日云端交易会话的**唯一策略交接记忆**。每个美股交易日开盘将开启一个**全新云端会话**（从 GitHub `origin/main` 重新克隆），接手 AI 必须先通读本文件，尾盘 AI 在收盘前必须更新本文件并 `git commit && git push origin main` 交给下一个交易日。

---

## 1. 项目定位与安全红线

- **唯一用途：Alpaca Paper 模拟盘**。`AlpacaPaperBroker`（`src/brokers/alpaca_broker.py`）已在代码层硬锁定仅允许访问 `https://paper-api.alpaca.markets`，严禁切换或绕过至实盘域名。
- **零泄露原则**：严禁在任何日志、回复、交接文档或 Git 提交中打印或写入 `ALPACA_API_SECRET`（及 `ALPACA_API_KEY`）；凭据仅通过环境变量注入（`.env` 已被 `.gitignore` 忽略）。
- **零第三方依赖**：纯 Python 3.12 标准库实现，云端 Linux 环境直接使用 `python3 trader.py ...` 即可运行，无需 `pip install`。

---

## 2. 账户快照、当前持仓与交接状态（截至 2026-12-18 15:50 ET 收盘前）

- **整体风格**：**攻守兼备 + 基本面估值锚定（AI/云计算高成长核心龙头 + 低估值高净现金基本面压舱石 + 非科技板块分散 + 定义风险月度期权）**。
- **账户快照**（以实时 `python3 trader.py status` / `review` 为准）：
  - **总权益（Equity）**：`$104,525.11`（相对 `$100,000.00` 基线 **`+4.53%`**，较前日收盘 `$102,093.25` 单日大涨 **`+$2,431.86`**，创实盘模拟以来历史最高收盘）
  - **可用现金（Cash）**：`$42,577.58`（`40.7%`，远高于 `15%` 最低现金要求，安全垫极其充裕）
  - **持仓数量**：`7` 个（5 只正股 + 2 份 28-DTE 月度期权，期权总敞口 `6.4%`，远低于 `15%` 上限；`max_open_positions` 为 `null` 无数量上限，后续可在单股 20%、期权总敞口 15% 与最低现金 15% 风控内自由开新仓或加仓）
  - **未成交挂单**：`0` 笔

### 当前持仓清单（7 个，全员盈利状态）

| 标的 / OCC 合约 | 方向与数量 | 实际成交均价 | 收盘参考价 | 仓位权重 | 核心买入逻辑（基本面 + 技术面 + 催化） | 止损 / 止盈 / 失效条件 |
|---|---|---:|---:|---:|---|---|
| `AVGO` | 正股多头 `33` 股 | `$357.05` | `$392.05` | `12.4%` | AI ASIC/网络绝对主攻龙头（今日收涨逼近 `$400` 大关，浮盈扩至 **`+9.80%`**，盈利 `+$1,155.00`）；基本面硬核（TTM 营收 `+66.8%`、营业利润率 `51.7%`、FCF `+$45.3B`）；多头动能强劲且未见见顶信号 | 日线收破 SMA20（`$332.17`）或 `-8%` 跟踪止损 |
| `AMZN` | 正股多头 `46` 股 | `$256.43` | `$265.18` | `11.7%` | 低波大盘核心压舱石，今日放量上涨至 `$265.18` 稳站 SMA20（`$254.86`）上方，浮盈扩至 **`+3.41%`**；AWS 携手 Nvidia 账期与 STMicro 光互连大单，密西西比数据中心 100% 循环水冷项目推进，多头结构健康 | 日线收破 `$245.00`（跌破 SMA20 约 `4%`） |
| `UNH` | 正股多头 `29` 股 | `$341.52` | `$347.35` | `9.6%` | 非科技医疗防守价值配置（P/E `19.7x`、FCF `+$22.8B`）+ 2027 财年 50 亿美元股票回购计划；Enterprise Summit 后 RBC 等投行上调长期 EPS 复合增长预期，守稳均线，浮盈 **`+1.71%`** | 日线收破 20 日低点 `$321.00` |
| `ORCL` | 正股多头 `83` 股 | `$108.16` | `$120.15` | `9.5%` | FY27 Q2 财报动能延续，今日高位稳守 `$120` 关口，浮盈保持在 **`+11.09%`**（盈利 `+$995.17`）；Project Jupiter 数据中心天然气管线监管审批通过，AI 基础设施支撑扎实 | 日线收破 `$100.00`（财报缺口失效）或 `-8%` 跟踪止损 |
| `GOOG` | 正股多头 `36` 股 | `$273.96` | `$278.50` | `9.6%` | 全股池性价比最优龙头：P/E 仅 `14.2x`、营收同比 `+22.2%`、FCF `+$19.75B`、净现金 `+$118.46B`；今日盘中 Reddit 确认延长 120 天数据授权强化 AI 训练搜索，股价收于 `$278.50`，稳健翻红至 **`+1.66%`** | 日线收破 20 日低点 **`$255.00`**（约 `-6.9%`）或重大基本面/监管恶化 |
| `MSFT270115C00450000`<br>*(2027-01-15 $450 Call)* | 期权多头 `2` 张 | `$11.50` | `$16.70`<br>*(Bid/Ask `$16.50/$16.90`)* | `3.2%` | 正股稳步回升逼近均线，期权暴涨至 `$16.70`，浮盈扩至 **`+45.22%`**（单日贡献 `+$580`，累计盈利 `+$1,040.00`）；Delta `+0.53`，IV `32.4%`，剩余 28 DTE，周末时间损耗完全可控 | 若 `MSFT` 日线收破 `$420` 或期权价触及 `<= $6.90`（`-40%`）止损；盈利 `+60%`～`+100%`（`>= $18.40`）分批/全部止盈 |
| `TSLA270115C00390000`<br>*(2027-01-15 $390 Call)* | 期权多头 `2` 张 | `$14.00` | `$17.00`<br>*(Bid/Ask `$16.85/$17.15`)* | `3.3%` | Seaport Global 今日将目标价上调至 `$483`，欧盟审批+加州路测催化发酵；正股高位整固，期权大涨至 `$17.00` 翻红至 **`+21.43%`**（累计盈利 `+$600.00`）；Delta `+0.54`，剩余 28 DTE，周末隔夜风险健康 | 正股日线收盘跌破 `$355` 或期权亏 `-40%`（`<= $8.40`）止损；盈利 `+60%`～`+100%`（`>= $22.40`）考虑分批/全部止盈 |

### 明日/下周重点关注标的（Watchlist Focus，基本面 + 技术面综合筛选）
- **`NVDA`**：**基本面极强**（P/E `14.3x`、营收 `+93.3%`、营业利润率 `66.1%`、FCF `+$148.7B`、净现金 `+$59.0B`），今日因司法部调查官员质询与云厂商出口管制合规消息在 SMA20 下方窄幅整理（收在 `$136` 附近 vs SMA20 `$139.12`）。利空逐步被市场消化，**下周重点观察放量站回 SMA20 后的右侧布局窗口**。
- **`MU`**：基本面强劲（P/E `11.2x`、营收 `+256.3%`、FCF `+$59.0B`），偏离 SMA20 约 `+10%`（`$714.78`），等待财报落地与高位整固后的介入窗口。
- **`DELL`**：基本面高性价比（P/E `14.6x`、营收 `+71.9%`、正 FCF `+$11.5B`），站稳 SMA20（`+7%`），RSI `54.5` 健康，右侧跟踪。
- **`NVO`**：深度价值防守备选（P/E `10.1x`、OpM `48.4%`、ROE `59.0%`、正 FCF `+$11.0B`），股价紧贴 SMA20（`$40.41`），若需增配低波防守可重点考量。

### 明确观望标的（`HOLD` / 暂回避）
- **`AMD` / `ARM`**：短期涨幅过大（`AMD` `+13.5%` vs SMA20 且 P/E `105x`；`ARM` `+14.4%` vs SMA20 且 P/E `216x`），严禁追高。
- **`LLY`**：Foundayo 欧盟批准启动商业化但余波未清，股价仍低于 SMA20 `-5.19%`，继续观望。
- **`ADBE`**：虽 Wells Fargo 上调至 `$180`，但仍处 SMA20 下方 `-6.51%`，等待放量站回均线再看。
- **`SPCX`**：AT&T 800MHz 频谱纠纷未解且缺乏公开完整财务数据，继续回避。

### 近期执行记录
- **2026-12-15 开盘（Batch #1，计划见 `data/plans/plan_20261215_batch1.json`）**：全部成交——买入 `AVGO` 33 股 @ `$357.05`、`AMZN` 46 股 @ `$256.43`、`UNH` 29 股 @ `$341.52`、`TSLA270115C00390000` 2 张 @ `$14.00`、`MSFT270115C00450000` 2 张 @ `$11.50`。
- **2026-12-15 盘中测试加仓（Batch #2，计划见 `data/plans/plan_20261215_batch2.json`）**：买入 `ORCL` 83 股 @ `$108.16`（订单 `7a30225c-fe7b-4997-b620-e5db422b0374`），验证云端实盘交易链路畅通。
- **2026-12-15 尾盘巡检（美东 15:50）**：0 笔未成交挂单；6 笔持仓均未触发止损/失效位，生成复盘报告 `data/reports/report_20261215_205113.md` 并更新交接文档。
- **2026-12-16 全天交易与巡检（美东 09:35 / 12:00 / 15:50）**：开盘、盘中、尾盘全员坚守风控线（`MSFT` 精准守住 `$420` 支撑），维持 6 笔持仓与 53.1% 现金，总权益回升至 `$98,712.50`（单日 `+$382.87`），生成复盘报告 `data/reports/report_20261216_205058.md`。
- **2026-12-17 全天交易、系统升级与巡检（美东 09:35 / 10:45 / 12:00 / 15:50）**：
  - **开盘（09:35）**：`git pull` 同步并通读交接文档，核查 `is_open=True`，成功预约盘中与尾盘一次性任务；科技股高开推动组合重回 `$100,533` 上方，执行早盘观察计划 `data/plans/plan_20261217_morning.json` 不追高脉冲。
  - **系统升级（10:45，提交 `51d9e30`）**：按用户要求新增零依赖基本面引擎 `src/fundamentals.py`（TradingView 批量抓取 27 股 + SEC EDGAR XBRL 与本地缓存兜底），集成进 `trader.py brief` 与 `trader.py fundamentals` 命令，通过全部 32 项单元测试并固化进 `HANDOFF.md` 选股纪律。
  - **盘中（12:00 / 北京 01:00）**：结合新上线基本面数据与大盘强势突破（`QQQ +3.79%`），执行计划 `data/plans/plan_20261217_intraday.json` —— **市价买入 `GOOG` 36 股 @ `$273.96`**（订单 `56530b38-ba63-42b6-b224-6a637e6928d2`，已成交），将低估高净现金基本面龙头纳入核心仓位；其余 6 笔持仓全部健康持有。
  - **尾盘（15:50）**：0 笔未成交挂单；7 笔持仓全部守稳风控线，总权益收于 `$102,093.25`，现金留存 `41.7%`，执行尾盘计划 `data/plans/plan_20261217_close.json` 并生成复盘报告 `data/reports/report_20261217_205122.md`，更新交接文档推送 GitHub。
- **2026-12-18 全天交易与单会话编排巡检（美东 09:35 / 12:00 / 15:50）**：
  - **开盘（09:35）**：`git pull` 确认同步最新仓库并通读交接文档；核查 `is_open=True`，用 Python `zoneinfo` 精准计算并成功在当前单会话内预约盘中（北京 01:00）与尾盘（美东 15:50）两个一次性任务；总权益突破 `$102,817`，持仓运行健康，严格执行不追高脉冲纪律，维持全员 HOLD。
  - **盘中（12:00 / 北京 01:00）**：大盘全线放量 Risk-On（SPY `+1.15%`、QQQ `+1.18%`、VIXY 跌破 19），总权益盘中冲至 `$104,942.64` 历史新高；7 笔持仓全线上涨盈利（`MSFT` Call `+41.7%`、`TSLA` Call `+35%`、`ORCL` `+11.6%`、`AVGO` `+9.9%`），无任何标的触及止盈或止损底线，保持 40.6% 充沛现金继续监控。
  - **尾盘（15:50）**：0 笔未成交挂单；7 笔持仓全员收红盈利，总权益收报 **`$104,525.11`**（相对基线 **`+4.53%`**，较前日大涨 **`+$2,431.86`**，创实盘模拟最高收盘记）；可用现金 **`$42,577.58`**（`40.7%`）；两份月度期权总敞口仅 `6.4%`，剩余 28 DTE，周末隔夜风险极佳；运行 `python3 trader.py review` 生成复盘报告 `data/reports/report_20261218_205051.md`，更新 `HANDOFF.md` 账户快照、全持仓盈利表及当日记录，合规推送到 GitHub `origin/main`。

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

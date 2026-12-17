# US Stock AI Paper Trader — 云端交接文档（HANDOFF）

> 本文档是跨日云端交易会话的**唯一策略交接记忆**。每个美股交易日开盘将开启一个**全新云端会话**（从 GitHub `origin/main` 重新克隆），接手 AI 必须先通读本文件，尾盘 AI 在收盘前必须更新本文件并 `git commit && git push origin main` 交给下一个交易日。

---

## 1. 项目定位与安全红线

- **唯一用途：Alpaca Paper 模拟盘**。`AlpacaPaperBroker`（`src/brokers/alpaca_broker.py`）已在代码层硬锁定仅允许访问 `https://paper-api.alpaca.markets`，严禁切换或绕过至实盘域名。
- **零泄露原则**：严禁在任何日志、回复、交接文档或 Git 提交中打印或写入 `ALPACA_API_SECRET`（及 `ALPACA_API_KEY`）；凭据仅通过环境变量注入（`.env` 已被 `.gitignore` 忽略）。
- **零第三方依赖**：纯 Python 3.12 标准库实现，云端 Linux 环境直接使用 `python3 trader.py ...` 即可运行，无需 `pip install`。

---

## 2. 账户快照、当前持仓与交接状态（截至 2026-12-17 15:51 ET 收盘前）

- **整体风格**：**攻守兼备 + 基本面估值锚定（AI/云计算高成长核心龙头 + 低估值高净现金基本面压舱石 + 非科技板块分散 + 定义风险月度期权）**。
- **账户快照**（以实时 `python3 trader.py status` / `review` 为准）：
  - **总权益（Equity）**：`$102,093.25`（相对 `$100,000.00` 基线 **`+2.09%`**，较前日收盘 `$98,712.50` 单日大涨 **`+$3,380.75`**）
  - **可用现金（Cash）**：`$42,577.59`（`41.7%`，远高于 `15%` 最低现金要求，安全垫充裕）
  - **持仓数量**：`7` 个（5 只正股 + 2 份 29-DTE 月度期权，期权总敞口 `4.9%`，远低于 `15%` 上限；`max_open_positions` 为 `null` 无数量上限，后续可在单股 20%、期权总敞口 15% 与最低现金 15% 风控内自由开新仓或加仓）
  - **未成交挂单**：`0` 笔

### 当前持仓清单（7 个，全部已成交）

| 标的 / OCC 合约 | 方向与数量 | 实际成交均价 | 收盘参考价 | 仓位权重 | 核心买入逻辑（基本面 + 技术面 + 催化） | 止损 / 止盈 / 失效条件 |
|---|---|---:|---:|---:|---|---|
| `AVGO` | 正股多头 `33` 股 | `$357.05` | `$383.75` | `12.4%` | AI ASIC/网络绝对主攻龙头（今日大涨 `+6.79%`，5D `+19.08%`，浮盈 **`+7.48%`**）；基本面硬核（TTM 营收 `+66.8%`、营业利润率 `51.7%`、FCF `+$45.3B`）；尽管 Musk 盘中否认 SpaceX 定制芯片传闻，股价仍放量创新高印证机构强买盘 | 日线收破 SMA20（`$330.00`）或 `-8%` 跟踪止损 |
| `AMZN` | 正股多头 `46` 股 | `$256.43` | `$259.75` | `11.7%` | 低波大盘核心压舱石（Vol20 `37.9%`），今日收涨 `+3.95%` 稳站 SMA20（`$254.76`）上方，浮盈 **`+1.29%`**；AWS 获 Nvidia 364 天账期及 STMicro 光互连大单（注意重 CapEx 期 FCF 为负，后续与 `GOOG` 协同控仓） | 日线收破 `$245.00`（跌破 SMA20 约 `4%`） |
| `UNH` | 正股多头 `29` 股 | `$341.52` | `$347.70` | `9.9%` | 非科技医疗防守价值配置（P/E `19.7x`、FCF `+$22.8B`）+ **2027 财年 50 亿美元股票回购计划催化兑现**；今日涨 `+2.61%` 逼近 SMA20（`$348.44`），成功翻红至 **`+1.81%`** | 日线收破 20 日低点 `$321.00` |
| `ORCL` | 正股多头 `83` 股 | `$108.16` | `$119.80` | `9.7%` | FY27 Q2 财报营收同比 `+38%` 强劲动能延续，今日再涨 `+6.54%`（5D `+23.65%`），浮盈扩至 **`+10.76%`**；注意重资本开支期负 FCF（`-$43.2B`）及 `$13.3B` 监管预付款退还披露，做好移动止盈保护 | 日线收破 `$100.00`（财报缺口失效）或 `-8%` 跟踪止损 |
| `GOOG` | 正股多头 `36` 股 | `$273.96` | `$274.90` | `9.7%` | **【今日盘中基于新上线基本面引擎高确定性建仓】**全股池性价比与财务质量综合最优：P/E 仅 **`14.2x`**（PEG `0.15`）、营收 `$471B` 同比 **`+22.2%`**（单季 `+24.2%`）、营业利润率 `33.3%`、ROE `44.3%`、高 CapEx 下仍保持正 FCF（`+$19.75B`）及 **`+$118.46B` 净现金**，一致目标价 `$387.10`（`+41%` 空间）；同意支付 `$1B` FTC 罚款消除校园搜索 AI 监管靴子，今日涨 `+5.06%` 紧贴 SMA20（`$275.74`） | 日线收破 20 日低点 **`$255.00`**（约 `-6.9%`）或重大基本面/监管恶化 |
| `MSFT270115C00450000`<br>*(2027-01-15 $450 Call)* | 期权多头 `2` 张 | `$11.50` | `$12.55`<br>*(Bid/Ask `$12.80/$13.15`)* | `2.5%` | 正股放量大涨 `+4.15%` 收于 `$438.73`（远离 `$420` 支撑，基本面 P/E `22.8x`、OpM `47.1%`、FCF `+$60B`）；期权自前日 `$7.65` 暴涨超 `+64%` 翻红至 **`+9.13%`**（Mid `$12.98`，剩余 29 DTE，IV `35.0%`，Delta `+0.43`），等待继续冲向 SMA20（`$464.86`） | 若 `MSFT` 日线收破 `$420` 或期权价触及 `<= $6.90`（`-40%`）止损；盈利 `+60%`～`+100%`（`>= $18.40`）分批/全部止盈 |
| `TSLA270115C00390000`<br>*(2027-01-15 $390 Call)* | 期权多头 `2` 张 | `$14.00` | `$12.35`<br>*(Bid/Ask `$12.70/$13.05`)* | `2.4%` | 欧盟辅助驾驶审批 + 加州无安全员测试许可申请 + 中国限时 FSD 转移催化；正股收涨 `+3.27%` 至 `$375.31` 稳守 `$355` 上方（留意 SVP 朱晓彤减持 `$12M` 常规 Form 4 公告）；期权 Mid `$12.88`（剩余 29 DTE，IV `43.7%`，Delta `+0.41`），隔夜风险可控 | 正股日线收盘跌破 `$355` 或期权亏 `-40%`（`<= $8.40`）止损；盈利 `+60%`～`+100%` 考虑分批/全部止盈 |

### 明日重点关注标的（Watchlist Focus，基本面 + 技术面综合筛选）
- **`NVDA`**：**基本面极强**（P/E `14.3x`、营收 `+93.3%`、营业利润率 `66.1%`、FCF `+$148.7B`、净现金 `+$59.0B`），今日参议院听证会商务部长 Lutnick 确认 NVDA 已于 2025 年 6 月主动切断 Megaspeed 芯片供应（利空靴子落地），股价大涨 `+11.92%` 至 `$137.28` 逼近 SMA20（`$139.61`）。今日因单日暴拉不追高，**明日重点观察站稳 SMA20 后的回踩/整理低吸机会**。
- **`MU`**：基本面炸裂（P/E `11.2x`、营收 `+256.3%`、OpM `75.0%`、FCF `+$59.0B`）+ 宣布 250 亿美元纽约 HBM 先进封装投资，但已偏离 SMA20 `+18.25%`（`$837.88`），等待财报落地与高位整固后的介入窗口。
- **`DELL`**：基本面高性价比（P/E `14.6x`、营收 `+71.9%`、正 FCF `+$11.5B`），今日涨 `+7.50%` 站稳 SMA20（`+6.0%`），RSI `54.5` 健康，纳入右侧关注。
- **`NVO`**：深度价值防守备选（P/E `10.1x`、OpM `48.4%`、ROE `59.0%`、正 FCF `+$11.0B`），股价 `$40.22` 紧贴 SMA20（`$40.39`），若需增配低波防守可重点考量。

### 明确观望标的（`HOLD` / 暂回避）
- **`AMD` / `ARM`**：虽有 Wells Fargo 重申买入（`$650` 目标价）及物理 AI 催化，但短期涨幅过大（`AMD` `+13.5%` vs SMA20 且 P/E `105x`；`ARM` `+14.4%` vs SMA20 且 P/E `216x`），严禁追高。
- **`LLY`**：Foundayo 欧盟批准撤回事件余波未清，且股价仍低于 SMA20 `-3.76%`（P/E `43.4x`），继续观望。
- **`ADBE`**：虽估值低（P/E `10.9x`）且 Photoshop 获 2027 AI 编辑推荐，但仍处 SMA20 下方 `-6.85%` 且承压评级下调，等待放量站回均线再看。
- **`SPCX`**：AT&T 800MHz 频谱纠纷未解且缺乏公开完整营收/盈利披露，继续回避。

### 近期执行记录
- **2026-12-15 开盘（Batch #1，计划见 `data/plans/plan_20261215_batch1.json`）**：全部成交——买入 `AVGO` 33 股 @ `$357.05`、`AMZN` 46 股 @ `$256.43`、`UNH` 29 股 @ `$341.52`、`TSLA270115C00390000` 2 张 @ `$14.00`、`MSFT270115C00450000` 2 张 @ `$11.50`。
- **2026-12-15 盘中测试加仓（Batch #2，计划见 `data/plans/plan_20261215_batch2.json`）**：买入 `ORCL` 83 股 @ `$108.16`（订单 `7a30225c-fe7b-4997-b620-e5db422b0374`），验证云端实盘交易链路畅通。
- **2026-12-15 尾盘巡检（美东 15:50）**：0 笔未成交挂单；6 笔持仓均未触发止损/失效位，生成复盘报告 `data/reports/report_20261215_205113.md` 并更新交接文档。
- **2026-12-16 全天交易与巡检（美东 09:35 / 12:00 / 15:50）**：开盘、盘中、尾盘全员坚守风控线（`MSFT` 精准守住 `$420` 支撑），维持 6 笔持仓与 53.1% 现金，总权益回升至 `$98,712.50`（单日 `+$382.87`），生成复盘报告 `data/reports/report_20261216_205058.md`。
- **2026-12-17 全天交易、系统升级与巡检（美东 09:35 / 10:45 / 12:00 / 15:50）**：
  - **开盘（09:35）**：`git pull` 同步并通读交接文档，核查 `is_open=True`，成功预约盘中与尾盘一次性任务；科技股高开推动组合重回 `$100,533` 上方，执行早盘观察计划 `data/plans/plan_20261217_morning.json` 不追高脉冲。
  - **系统升级（10:45，提交 `51d9e30`）**：按用户要求新增零依赖基本面引擎 `src/fundamentals.py`（TradingView 批量抓取 27 股 + SEC EDGAR XBRL 与本地缓存兜底），集成进 `trader.py brief` 与 `trader.py fundamentals` 命令，通过全部 32 项单元测试并固化进 `HANDOFF.md` 选股纪律。
  - **盘中（12:00 / 北京 01:00）**：结合新上线基本面数据与大盘强势突破（`QQQ +3.79%`），执行计划 `data/plans/plan_20261217_intraday.json` —— **市价买入 `GOOG` 36 股 @ `$273.96`**（订单 `56530b38-ba63-42b6-b224-6a637e6928d2`，已成交），将低估高净现金基本面龙头纳入核心仓位；其余 6 笔持仓全部健康持有。
  - **尾盘（15:50）**：0 笔未成交挂单；7 笔持仓全部守稳风控线（5 只正股与 `MSFT` Call 全部浮盈），总权益收于 `$102,093.25`（单日大涨 `+$3,380.75`，相对基线 `+2.09%`），现金留存 `41.7%`（`$42,577.59`），两份期权均剩 29 DTE、总敞口 `4.9%`，隔夜风险健康；执行尾盘计划 `data/plans/plan_20261217_close.json` 并生成复盘报告 `data/reports/report_20261217_205122.md`，更新交接文档推送 GitHub。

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

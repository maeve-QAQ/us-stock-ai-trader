# US Stock AI Paper Trader — 云端交接文档（HANDOFF）

> 本文档是跨日云端交易会话的**唯一策略交接记忆**。每个美股交易日开盘将开启一个**全新云端会话**（从 GitHub `origin/main` 重新克隆），接手 AI 必须先通读本文件，尾盘 AI 在收盘前必须更新本文件并 `git commit && git push origin main` 交给下一个交易日。

---

## 1. 项目定位与安全红线

- **唯一用途：Alpaca Paper 模拟盘**。`AlpacaPaperBroker`（`src/brokers/alpaca_broker.py`）已在代码层硬锁定仅允许访问 `https://paper-api.alpaca.markets`，严禁切换或绕过至实盘域名。
- **零泄露原则**：严禁在任何日志、回复、交接文档或 Git 提交中打印或写入 `ALPACA_API_SECRET`（及 `ALPACA_API_KEY`）；凭据仅通过环境变量注入（`.env` 已被 `.gitignore` 忽略）。
- **零第三方依赖**：纯 Python 3.12 标准库实现，云端 Linux 环境直接使用 `python3 trader.py ...` 即可运行，无需 `pip install`。

---

## 2. 账户快照、当前持仓与交接状态（截至 2026-12-29 15:50 ET 收盘后）

- **整体风格**：**攻守兼备 + 基本面估值锚定（AI/云计算高成长核心龙头 + 低估值高净现金基本面压舱石 + 非科技板块分散 + 现金充沛防御）**。
- **账户快照**（以实时 `python3 trader.py status` / `review` 为准）：
  - **总权益（Equity）**：`$105,562.37`（相对 `$100,000.00` 基线 **`+5.56%`**，连续 6 个交易日稳稳保持在 >5.5% 稳健正收益区间！）
  - **可用现金（Cash）**：`$41,592.48`（`39.4%`，现金储备充盈，远高于 `15%` 最低现金要求，安全垫固若金汤）
  - **持仓数量**：`6` 个（全部为核心高壁垒优质正股；期权敞口保持 `0.0%`，完全消除时间价值衰减与到期归零风险；`max_open_positions` 为 `null` 无数量上限）
  - **未成交挂单**：`0` 笔

### 当前持仓清单（6 个，全员正股多头，结构健康，防御纵深极强）

| 标的 / OCC 合约 | 方向与数量 | 实际成交均价 | 收盘参考价 | 仓位权重 | 核心买入逻辑（基本面 + 技术面 + 催化） | 止损 / 止盈 / 失效条件 |
|---|---|---:|---:|---:|---|---|
| `AVGO` | 正股多头 `33` 股 | `$357.05` | `$398.38` | `12.5%` | AI ASIC/网络定制芯片绝对霸主，早盘放量攻破 **`$404`** 创历史新高，尾盘平稳收于 `$398.38`，单股浮盈仍高达 **`+11.58%`**（单只盈利 **`+$1,363.89`**）；与 Frore Systems 合作引入 LiquidJet 先进液冷散热赋能下一代 3.5D XDSiP AI 加速芯片，基本面极度坚固；稳稳站上所有短期均线上方 | 日线收破 SMA20（`$359.38`）或 `-8%` 跟踪止损（`$370.00`） |
| `AMZN` | 正股多头 `46` 股 | `$256.43` | `$274.03` | `11.9%` | 低波大盘核心压舱石，全天表现抗跌稳健收报 `$274.03`，浮盈扩大至 **`+6.86%`**（盈利 `+$809.51`）；站稳 SMA20（`$261.43`）上方，AWS 企业 AI 与云基础设施需求强劲，Evercore ISI 预计 2027 年大型科技公司 CapEx 达 1.51 万亿美元（AMZN 占核心份额） | 日线收破 `$245.00`（跌破 SMA20 约 `6%`） |
| `ORCL` | 正股多头 `83` 股 | `$108.16` | `$114.85` | `9.0%` | 云基础设施动能与 FY27 Q2 财报动能支撑，尾盘稳守 `$114.85`，浮盈保持在 **`+6.19%`**（盈利 `+$555.27`）；站稳 SMA20（`$108.98`），SAIL 董事会赋能与 Project Jupiter 数据中心落地持续推进 | 日线收破 `$100.00` 缺口或 `-8%` 跟踪止损（`$113.00`） |
| `UNH` | 正股多头 `29` 股 | `$341.52` | `$354.27` | `9.7%` | 非科技医疗防守价值配置（P/E `19.8x`、FCF `+$22.8B`）+ 50 亿美元回购；Surgery Partners 特别委员会确认 UNH 的 28 美元/股收购要约具优越性，推动股价逆势抗跌收于 `$354.27`，浮盈保持在 **`+3.73%`**（盈利 `+$369.79`），稳稳站上 SMA20（`$350.77`） | 日线收破 20 日低点 `$325.49` |
| `GOOG` | 正股多头 `36` 股 | `$273.96` | `$282.28` | `9.6%` | 全股池性价比最优龙头：P/E 仅 `14.9x`、营收同比 `+22.2%`、FCF `+$19.75B`、净现金 `+$118.46B`；Evercore ISI 报告强化 2027 年 AI 资本支出预期，DeepMind 为 Gemini Carbon/Neon 模型上线密码安全防护，尾盘收报 `$282.28`，浮盈 **`+3.04%`**（盈利 `+$299.52`），站稳 SMA20（`$279.23`） | 日线收破 20 日低点 **`$255.86`** 或重大基本面恶化 |
| `NVDA` | 正股多头 `59` 股 | `$142.11` | `$139.82` | `7.8%` | 基本面硬核（P/E `14.9x`、营收 `+93.3%`、FCF `+$148.7B`、净现金 `+$59.0B`）；马斯克公开澄清 SpaceX 按标准市场价采购英伟达芯片，打破折价传闻，定价权极其稳固；日内随半导体板块回踩收于 `$139.82`，浮亏仅 `-1.61%`（`-$135.00`），稳稳运行在 SMA20（`$136.61`）与关键防守支撑 **`$135.00`** 上方 | 日线收破 `$135.00` 关键支撑；若破位按纪律减仓 |

### 明日/后续重点关注标的（Watchlist Focus，基本面 + 技术面综合筛选）
- **`NVO`**：深度价值防守标的（P/E `10.1x`、OpM `48.4%`、ROE `59.0%`、正 FCF `+$11.0B`），Weight Watchers Med+ 项目引入新减肥药 Glemway 刺激股价反弹后在 `$40.10` 附近整固，站稳 SMA20（`$40.17`），持续跟踪回调吸纳买点。
- **`MU`**：基本面强劲（P/E `11.2x`、营收 `+256.3%`、FCF `+$59.0B`），五角大楼将 CXMT 移出军工名单令市场评估竞争格局，收报 `$737.50` 消化获利盘，等待节后右侧量价企稳信号。
- **`DELL`**：基本面高性价比（P/E `15.0x`、营收 `+71.9%`、正 FCF `+$11.5B`），收报 `$357.80`，稳稳站上 SMA20（`$343.99`），持续跟踪逢低布局机会。

### 明确观望标的（`HOLD` / 暂回避）
- **`AMD` / `ARM`**：估值倍数偏高（AMD P/E 102x，ARM P/E 209x），芯片出口管制法案落地期间避免追高。
- **`SMCI`**：宣布增发股份计划引发市场摊薄担忧，短期基本面风险上升，坚决回避。
- **`MSTR`**：连续 8 周买入后暂停增持比特币并转为回购优先股，波动剧烈，回避。
- **`LLY`**：处于均线下方弱势整理，继续观望。
- **`ADBE`**：处于底部震荡，等待放量站回均线再评估。
- **`SPCX`**：Jim Chanos 公开做空并质疑其万亿美元估值，缺乏完整公开财报数据，继续回避。

### 近期执行记录
- **2026-12-15 开盘（Batch #1，计划见 `data/plans/plan_20261215_batch1.json`）**：全部成交——买入 `AVGO` 33 股 @ `$357.05`、`AMZN` 46 股 @ `$256.43`、`UNH` 29 股 @ `$341.52`、`TSLA270115C00390000` 2 张 @ `$14.00`、`MSFT270115C00450000` 2 张 @ `$11.50`。
- **2026-12-15 盘中测试加仓（Batch #2，计划见 `data/plans/plan_20261215_batch2.json`）**：买入 `ORCL` 83 股 @ `$108.16`（订单 `7a30225c-fe7b-4997-b620-e5db422b0374`），验证云端实盘交易链路畅通。
- **2026-12-15 尾盘巡检（美东 15:50）**：0 笔未成交挂单；6 笔持仓均未触发止损/失效位，生成复盘报告 `data/reports/report_20261215_205113.md` 并更新交接文档。
- **2026-12-16 全天交易与巡检（美东 09:35 / 12:00 / 15:50）**：开盘、盘中、尾盘全员坚守风控线（`MSFT` 精准守住 `$420` 支撑），维持 6 笔持仓与 53.1% 现金，总权益回升至 `$98,712.50`（单日 `+$382.87`），生成复盘报告 `data/reports/report_20261216_205058.md`。
- **2026-12-17 全天交易、系统升级与巡检（美东 09:35 / 10:45 / 12:00 / 15:50）**：开盘预约任务，上午上线零依赖基本面引擎 `src/fundamentals.py`（提交 `51d9e30`），盘中市价买入 `GOOG` 36 股 @ `$273.96`，尾盘收报 `$102,093.25`，更新交接文档。
- **2026-12-18 全天交易与单会话编排巡检（美东 09:35 / 12:00 / 15:50）**：开盘精准计算预约两项单会话任务，全天科技股放量突破，总权益突破 `$104,525.11`，更新交接文档。
- **2026-12-21 全天交易与单会话编排巡检（美东 09:35 / 12:00 / 15:50，计划见 `data/plans/plan_20261221_morning.json`）**：开盘分批止盈：限价卖出 1 张 `MSFT270115C00450000` @ `$21.50`（锁利 `+$1,000.00`），限价卖出 1 张 `TSLA270115C00390000` @ `$22.90`（锁利 `+$890.00`）；同时右侧买入 59 股 `NVDA` @ `$142.11`；尾盘总权益收报 `$106,456.89`，更新交接文档。
- **2026-12-22 全天交易与单会话编排巡检（美东 09:35 / 12:00 / 15:50，计划见 `data/plans/plan_20261222_morning.json`、`plan_20261222_intraday.json`、`plan_20261222_close.json`）**：开盘面对国会出口管制法案打压坚守不慌杀跌纪律，午后大盘放量回升，NVDA 守稳 `$135.00` 支撑，总权益收报 `$105,601.34`，更新交接文档。
- **2026-12-23 全天交易、纪律止盈与单会话编排巡检（美东 09:35 / 12:00 / 15:50，计划见 `data/plans/plan_20261223_morning.json`、`plan_20261223_intraday.json`、`plan_20261223_close.json`）**：开盘预约任务；盘中按移动止盈清仓底线在 `$17.55` 平仓最后 1 张 `MSFT270115C00450000` 期权，锁定 `+$605.00`（全仓两张累计锁利 `+$1,605.00`，总 ROI `+69.78%`）；尾盘总权益收报 `$106,167.83`，更新交接文档。
- **2026-12-24 全天交易、平安夜半日市守纪与单会话编排巡检（美东 09:35 / 12:00 / 14:30 / 15:50）**：
  - **开盘（09:35）**：`git pull` 确认同步最新仓库并通读交接文档；核查 `is_open=True`，识别今日为平安夜半日市（美东 13:00 提前收盘）；用 Python `zoneinfo` 精准计算并在当前会话内成功预约午盘（北京 01:00 / 美东 12:00）、午后（美东 14:30）与尾盘（美东 15:50）三个一次性任务；总权益稳步上扬至 `$106,690.30`，早盘审慎监控，执行不追高、全员 HOLD 纪律。
  - **午盘（12:00 / 北京 01:00）**：核查 `is_open=True`（距 13:00 收盘仅剩 60 分钟），运行 `brief` 复核；全员 7 笔持仓全部处于盈利状态（NVDA 盘中翻红至 `$142.48`，UNH 冲高至 `$351.94`），总权益再创历史新高 `$106,758.84`；风控安全，全员继续维持 HOLD。
  - **午后（14:30）**：核查确认 `is_open=False`（半日市已于美东 13:00 提前收盘），按巡检预案简短说明提前收盘并跳过一切盘中交易，持仓与资金安全无虞。
  - **尾盘（15:50）**：0 笔未成交挂单；美股常规交易在圣诞假期前平稳收官，总权益收报 **`$106,340.76`**（相对基线 **`+6.34%`**，较前日续涨 **`+$172.93`**，连续 4 个交易日录得稳健正收益）；可用现金 **`$40,387.58`**（`38.0%`）；期权总敞口降至极安全的 `1.5%`（`$1,560.00`）；运行 `python3 trader.py review` 生成复盘报告 `data/reports/report_20261224_205035.md`，更新交接文档并推送到 GitHub `origin/main`。
- **2026-12-28 全天交易、纪律平仓期权与单会话编排巡检（美东 09:35 / 12:00 / 14:30 / 15:50，计划见 `data/plans/plan_20261228_morning.json`）**：
  - **开盘（09:35）**：`git pull` 同步最新仓库并通读交接文档；核查 `is_open=True`；用 Python `zoneinfo` 精准计算并在当前会话内成功预约午盘（北京 01:00）、午后（美东 14:30）与尾盘（美东 15:50）三个一次性任务；早盘期权买卖报价跌至 `$12.00 / $12.50` 触及预设的 `<= $14.00` 纪律止损线，果断生成交易计划 `data/plans/plan_20261228_morning.json`，经 `--dry-run` 强制预检通过后以限价 `$12.00` 下单卖出平仓剩余 1 张 `TSLA270115C00390000` 期权，订单获滑点优化在 **`$12.05`** 瞬间全部成交，结合 12 月 21 日首张以 `$22.90` 止盈，全仓两张期权**累计锁定净利润 `+$694.98`（总 ROI `+24.8%`）**，彻底消除剩余 18 天 Theta（-$39/日）损耗，现金充盈至 39.2%；6 只核心正股坚守 HOLD 纪律。
  - **午盘（12:00 / 北京 01:00）**：核查 `is_open=True`，运行 `brief` 复核；大盘探底回升，TSLA 正股下探至 `$382.56` 验证早盘期权平仓时机极为精准；持仓正股全线上扬，总权益升至 `$105,834.13`，维持全员 HOLD。
  - **午后（14:30）**：核查 `is_open=True`，运行 `brief`；13:00 ET 美债拍卖平稳吸收，TLT 稳定在 79.67，VIXY 重挫 `-2.79%` 报 17.08；AVGO 强势攻破 `$400` 大关至 `$401.34`，NVDA 回升至 `$140.99` 几近抹平跌幅；总权益升至 `$106,096.18`；继续维持全员 HOLD。
  - **尾盘（15:50）**：0 笔未成交挂单，全天成交 1 笔平仓委托；总权益稳步收报 **`$106,151.21`**（相对基线 **`+6.15%`**，较早盘平仓后续涨 **`+$785.41`**）；可用现金 **`$41,592.56`**（`39.2%`）；期权总敞口降至 `0.0%`，组合全由核心龙头正股构成，风险防线固若金汤；运行 `python3 trader.py review` 生成复盘报告 `data/reports/report_20261228_205034.md`，更新交接文档并推送到 GitHub `origin/main`。
- **2026-12-29 全天交易、单会话四段编排巡检与守纪持仓（美东 09:35 / 12:00 / 14:30 / 15:50）**：
  - **开盘（09:35）**：`git pull` 同步最新仓库并通读交接文档；核查 `is_open=True`；用 Python `zoneinfo` 精准计算并在当前会话内成功预约午盘（北京 01:00）、午后（美东 14:30）与尾盘（美东 15:50）三个一次性任务；总权益开盘冲高至 `$106,332.41`（较基线 `+6.33%`），AVGO 放量突破 `$404` 创历史新高，全员 6 只持仓 100% 录得正浮盈；坚守不追高纪律，全员 HOLD。
  - **午盘（12:00 / 北京 01:00）**：核查 `is_open=True`，运行 `brief` 复核；大盘微幅整理，总权益保持在 `$105,817.69`；马斯克公开澄清 SpaceX 按标准市场价采购 NVDA 芯片破除折价谣言；持仓风控完好，全员维持 HOLD。
  - **午后（14:30）**：核查 `is_open=True`，运行 `brief`；13:00 ET 美债标售平稳吸收，TLT 稳定在 79.39，VIXY 维持在 17.11 绝对低位；UNH 与 AMZN 逆势走强，NVDA 回踩但稳守 `$135.00` 支撑；全员维持 HOLD。
  - **尾盘（15:50）**：0 笔未成交挂单，全天 0 笔新增冲动委托；总权益稳步收报 **`$105,562.37`**（相对基线 **`+5.56%`**，连续 6 个交易日稳稳保持在 >5.5% 正收益区间）；可用现金 **`$41,592.48`**（`39.4%`）；期权总敞口 `0.0%`，组合全由核心龙头正股构成，风险防线固若金汤；运行 `python3 trader.py review` 生成复盘报告 `data/reports/report_20261229_205044.md`，更新交接文档并推送到 GitHub `origin/main`。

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
python3 trader.py refresh-cache --calendar-days 45              # 刷新仓库内基本面与财报/宏观日历缓存（无需 Alpaca 密钥）
python3 trader.py review                                        # 生成 Markdown 复盘报告
python3 -m unittest discover -s tests -v                        # 运行 35 项单元测试
```

### 每日单会话联动架构（每天 1 个新对话，跨日靠 GitHub `HANDOFF.md` 交接）
1. **开盘巡检（唯一循环 Cron：`35 9 * * 1-5`，`America/New_York`，每次开新对话）**：
   - 先 `git pull --ff-only` 并完整通读 `HANDOFF.md`，再运行 `python3 trader.py status` 确认 `is_open`。
   - 若休市/节假日：简短说明并跳过（**不创建**当日午盘、午后与尾盘一次性任务）。
   - 若已开盘：在当前新对话内，用 Python `zoneinfo` 精准计算当日三个一次性触发时间（**2026-12-24 经用户明确批准新增美东 `14:30` 午后巡检，优先按此三段执行**）：
     `python3 -c "from datetime import datetime, time, timedelta; from zoneinfo import ZoneInfo; ny = datetime.now(ZoneInfo('America/New_York')).date(); print('MIDDAY:', datetime.combine(ny + timedelta(days=1), time(1, 0), ZoneInfo('Asia/Shanghai')).isoformat()); print('AFTERNOON:', datetime.combine(ny, time(14, 30), ZoneInfo('America/New_York')).isoformat()); print('CLOSE:', datetime.combine(ny, time(15, 50), ZoneInfo('America/New_York')).isoformat())"`
     并通过 `create_trigger`（`schedule_type="one_off"`、`resume_current_conversation=true`）预约**当日午盘巡检（北京次日 `01:00`）**、**当日午后巡检（美东当日 `14:30`）**与**当日尾盘巡检（美东当日 `15:50`）**，然后继续完成早盘 `brief` / `options` / 交易与汇报。
   - **严禁删除或修改每日循环的开盘 Cron 触发器**。
2. **午盘巡检（由当日开盘 AI 预约的 `one_off`，继续当日对话，北京时间次日 `01:00`）**：
   - 继承当日早盘上下文，检查 `is_open` → `brief` → 复核正股与期权盘中表现、止盈止损与突发新闻风险，仅在触发风控或高确定性机会时经 `--dry-run` 后执行。
3. **午后巡检（由当日开盘 AI 预约的 `one_off`，继续当日对话，美东当日 `14:30`）**：
   - 填补午盘到尾盘近 4 小时盲区，覆盖 13:00 ET 美债拍卖、14:00 ET FOMC 决议/纪要及午后机构趋势启动，同时保留 90 分钟充裕流动性处理期权移动止盈与闲置现金右侧机会（半日市提前收盘时 `is_open=False` 自动跳过）。
4. **尾盘巡检（由当日开盘 AI 预约的 `one_off`，继续当日对话，美东当日 `15:50`）**：
   - 核查未成交挂单、日线收盘是否触及止损/失效位及期权 DTE/隔夜风险，必要时尾盘调仓并运行 `python3 trader.py review`。
   - **收盘交接必做（即使遇到半日市已提前收盘也要更新状态）**：更新 `HANDOFF.md` 中的账户快照、全部持仓（实际均价/现价/权重/核心逻辑/最新止损与失效条件）、观望标的与当日执行记录；仅 `git add HANDOFF.md`（及当日新增的 `data/plans/plan_*.json`，严禁添加 `.env` 或密钥），核查 `git diff --cached` 无密钥泄露后执行 `git commit` 与 `git pull --rebase origin main && git push origin main`，确保次日新对话克隆到最新交接文档。

### 实战注意事项
1. **休市守卫**：每次定时唤醒先看 `status` 输出的 `is_open`，遇到美股周末或节假日休市直接跳过，不用 `--allow-after-hours` 强推。
2. **免费行情源限制**：`config.json` 已固定股票走 `iex`、期权走 `indicative`（Alpaca 免费层权限），请勿改成 `sip`/`opra` 以免 403。
3. **期权下单技巧**：先看 `options <SYM>` 确认实时 `Bid/Ask/Spread`，限价按 `$0.05` 取整并略高于 `Ask`（同时确保不超 `$3,500` 上限）提高即时成交率。
4. **实盘状态优先**：新对话沙箱内的 `data/journal.jsonl` 为空，所有仓位、资金、挂单真实状态一律以 Alpaca API（`status` / `orders --status all`）为准，`HANDOFF.md` 负责承载策略逻辑、止损失效位与跨日记忆；每次交易严格走 `plan JSON -> --dry-run -> execute -> status & review`。
5. **基本面与估值核验（必做）**：`brief` 已内置全股池基本面快照表（市值、P/E、EV/EBITDA、TTM 营收与同比增速、营业利润率、ROE、自由现金流 FCF、净现金与一致目标价空间），且可通过 `python3 trader.py fundamentals <SYM1> <SYM2>` 对候选标的做深度横向对比（TradingView 主源 + SEC EDGAR XBRL 与仓库内 `data/fundamentals_cache.json` 兜底，并按实时 Alpaca 股价动态重算市值/PE/目标价空间）。**开新仓或同赛道二选一（如云/AI/科技巨头）时，必须结合基本面估值、盈利质量、CapEx/FCF 现金流与资产负债表综合决策，严禁只看短线 K 线与消息面拍板。**
6. **多源新闻与事件风控**：`brief` 已内置大盘/行业基准（`SPY/QQQ/SMH/TLT` 等）、未来 7 天个股财报日与美国宏观日历（CPI/PPI/非农/FOMC/PCE/GDP，云端离线时自动回退至仓库内 `data/calendar_cache.json` 动态重算 `days_until` 并合并官方 FOMC 日期）、Google News/CNBC 市场头条及完整无截断持仓新闻；GitHub Actions（`.github/workflows/refresh-intel-cache.yml`）每个美股交易日开盘前（13:00 UTC）自动运行 `python3 trader.py refresh-cache` 刷新并推送缓存至 `main`。

---

## 5. 核心代码结构速查

| 路径 | 职责 |
|---|---|
| `trader.py` | CLI 入口（`status` / `brief` / `fundamentals` / `refresh-cache` / `news` / `options` / `execute` / `review` / `orders` / `cancel`） |
| `config.json` | 股池（28 只）、大盘基准（10 只）、简报配置、Alpaca 免费源、正股与 Level-2 期权风控阈值 |
| `src/risk.py` | `RiskEngine` 硬风控拦截（仓位、现金、点差、DTE、覆盖备兑与防裸卖空） |
| `src/brokers/alpaca_broker.py` | Alpaca Paper 接口封装（含分页拉 K 线、期权链按现价 ±20% 与到期窗过滤、`include_content` 完整新闻） |
| `src/brokers/local_broker.py` | 离线本地演练模拟器（Black-Scholes 期权定价与自动结算） |
| `src/fundamentals.py` | 基本面数据模块（TradingView 批量抓取估值/成长/利润率/现金流/资产负债表，SEC EDGAR XBRL 与本地缓存按现价动态重算兜底） |
| `src/market_intel.py` | 外部与离线情报模块（7 天财报日历、美联储/宏观经济日历含 `calendar_cache.json` 离线兜底、Google News/CNBC RSS 聚合） |
| `src/briefing.py` | 汇总账户、持仓、大盘基准、财报/宏观日历、技术指标、基本面快照、期权候选与多源无截断新闻 |
| `src/indicators.py` / `src/options.py` | SMA/RSI/波动率/量比计算与 OCC 期权符号解析/Black-Scholes 希腊字母 |
| `src/journal.py` | `journal.jsonl` 日志、订单计数与 Markdown 复盘报告生成 |
| `data/fundamentals_cache.json` | 仓库跟踪的 27 股基本面缓存快照（供云端离线沙箱兜底并按现价动态重算估值） |
| `data/calendar_cache.json` | 仓库跟踪的 45 日财报与美国宏观日历缓存（供云端离线沙箱动态过滤与倒计时） |
| `.github/workflows/refresh-intel-cache.yml` | GitHub Actions 定时任务（工作日 13:00 UTC 自动刷新并推送基本面与日历缓存） |
| `tests/test_trader.py` | 35 项完整单元测试 |
| `CLOUD_PROMPTS.md` | Antigravity 云端环境变量与定时提示词参考 |
| `HANDOFF.md` | 跨日云端交易交接文档（开盘必读、尾盘必更新并推送至 `origin/main`） |

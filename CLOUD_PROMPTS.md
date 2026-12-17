# Antigravity 云端模式（Remote Agents）接入指南

本指南用于在 **Antigravity Web / Remote Agents**（[https://antigravity.google.com](https://antigravity.google.com)）中无人值守运行本模拟交易系统，自动完成美股开盘、盘中、尾盘巡检与下单复盘。

---

## 第一步：关联 GitHub 私有仓库

1. 将本项目推送到你的 GitHub **私有仓库**（如 `us-stock-ai-trader`）。
2. 在 Antigravity 云端新建或导入项目，选择该 GitHub 私有仓库作为工作区。

> **安全提醒**：`.env` 已被 `.gitignore` 忽略，**切勿**将真实 API Key / Secret 提交进 Git 仓库。

---

## 第二步：配置云端环境变量与网络权限

在云端项目的 **Project Settings > Environment** 中添加以下环境变量：

| 变量名 | 说明 |
|---|---|
| `ALPACA_API_KEY` | 你的 Alpaca Paper API Key |
| `ALPACA_API_SECRET` | 你的 Alpaca Paper API Secret |

同时确认云端项目的网络访问权限（Internet Access / Allowed Hosts）允许访问 Alpaca 域名：
- `paper-api.alpaca.markets`
- `data.alpaca.markets`

若需启用完整财报/宏观日历与 Google/CNBC 市场头条（可选，不可达时会自动降级并保留简报其余板块正常输出），可一并放行：
- `scanner.tradingview.com`（未来 7 天美股财报日历）
- `economic-calendar.tradingview.com`、`www.federalreserve.gov`、`nfs.faireconomy.media`（未来 7 天美国宏观经济与 FOMC 日历）
- `news.google.com`、`search.cnbc.com`（市场头条与个股多源新闻）

> 说明：`trader.py` 与 `src/config.py` 会自动读取环境变量中的 `ALPACA_API_KEY` / `ALPACA_API_SECRET`；即使云端每次新建无状态会话，本地风控引擎仍严格执行 `config.json` 中的仓位上限、现金保留、单笔限额与 Level-2 期权风控规则。

---

## 第三步：在云端配置 3 个 `/automation` 定时任务

在云端项目对话中依次输入 `/automation`，或在 **Automations** 面板创建以下 3 个定时任务（Linux 云端沙箱直接使用 `python3 trader.py`）：

### 1. 开盘巡检（美东 09:35，自动随美股冬/夏令时切换）
- **Cron**：`CRON_TZ=America/New_York 35 9 * * 1-5`
- **提示词（Instructions）**：
```text
【美股开盘巡检 | 美东 09:35】请先在项目根目录运行 `python3 trader.py status` 确认 `is_open`；若美股休市或节假日则简短说明并跳过。若已开盘：运行 `python3 trader.py brief` 检视持仓盈亏、止损/失效条件与股池最新行情新闻；如需查看特定标的美股期权链，可运行 `python3 trader.py options <SYMBOL> --min-dte 7 --max-dte 45`。如有高胜率建仓/调仓或风控触发，按 `config.json` 规则生成计划 JSON -> 运行 `python3 trader.py execute --plan <path> --dry-run` 预检 -> 通过后执行 `python3 trader.py execute --plan <path>` -> 运行 `python3 trader.py status` 与 `python3 trader.py review`，最后输出简明中文早盘操作汇报（严禁打印或泄露 `ALPACA_API_SECRET`）。
```

### 2. 盘中 1 点巡检（北京时间每日凌晨 01:00，对应美东冬令时 12:00 / 夏令时 13:00）
- **Cron**：`CRON_TZ=Asia/Shanghai 0 1 * * 2-6`
- **提示词（Instructions）**：
```text
【美股盘中巡检 | 北京 01:00】请先在项目根目录运行 `python3 trader.py status` 确认 `is_open`；若休市则简短说明并跳过。若正常交易中：运行 `python3 trader.py brief` 复核持仓正股与期权盘中表现、止盈止损与突发新闻风险；仅在触发止损/止盈或出现高确定性机会时生成计划经 `--dry-run` 预检后执行，否则以监控持仓为主，并输出简明中文盘中巡检汇报（严禁打印或泄露 `ALPACA_API_SECRET`）。
```

### 3. 收盘前 10 分钟巡检（美东 15:50，自动随美股冬/夏令时切换）
- **Cron**：`CRON_TZ=America/New_York 50 15 * * 1-5`
- **提示词（Instructions）**：
```text
【美股尾盘巡检 | 美东 15:50】请先在项目根目录运行 `python3 trader.py status` 与 `python3 trader.py orders --status open` 确认 `is_open`；若休市则简短说明并跳过。若正常交易中：核查未成交当日挂单、日线收盘是否触及止损/失效位及期权 DTE/隔夜风险；如需尾盘调仓则生成计划经 `--dry-run` 预检后执行，最后运行 `python3 trader.py review` 生成当日复盘报告并输出简明中文尾盘总结（严禁打印或泄露 `ALPACA_API_SECRET`）。
```

---

## 第四步：启用与防重提醒

1. 在云端 **Automations** 面板分别开启上述 3 个任务，建议先运行一次验证权限与网络访问正常。
2. **避免两边重复下单**：云端定时启用后，记得回到本地对话让我关闭本地挂着的 3 个定时任务。

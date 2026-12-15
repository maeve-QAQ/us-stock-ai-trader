"""Trade journaling (JSONL) and Markdown review report generation."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None  # type: ignore[assignment]

from src.models import Account, OrderResult, Position


def append_entry(journal_path: Path, entry: Dict[str, Any]) -> None:
    """Append a single JSON record to journal.jsonl."""
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(entry, ensure_ascii=False)
    with journal_path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def load_entries(journal_path: Path, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Read journal records from journal.jsonl."""
    if not journal_path.exists():
        return []
    entries: List[Dict[str, Any]] = []
    for raw_line in journal_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    if limit is not None and limit > 0:
        return entries[-limit:]
    return entries


def count_today_orders(journal_path: Path, trade_date: Optional[str] = None) -> int:
    """Count executed (non-dry-run) orders recorded on the target YYYY-MM-DD date."""
    target_date = trade_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    count = 0
    for entry in load_entries(journal_path):
        if entry.get("status") != "executed":
            continue
        ts = str(entry.get("trade_date") or entry.get("timestamp", ""))
        if ts.startswith(target_date):
            count += 1
    return count


def count_broker_today_orders(orders: Sequence[OrderResult], trade_date: Optional[str] = None) -> int:
    """Count active or filled broker orders submitted on the target US-market YYYY-MM-DD date."""
    target_date = trade_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    excluded = {"canceled", "expired", "rejected", "suspended"}
    ny_tz = None
    if ZoneInfo is not None:
        try:
            ny_tz = ZoneInfo("America/New_York")
        except Exception:
            ny_tz = None

    count = 0
    for order in orders:
        if (order.status or "").lower() in excluded:
            continue
        raw_ts = (order.submitted_at or "").strip()
        if not raw_ts:
            continue
        order_date = raw_ts[:10]
        if ny_tz is not None:
            try:
                dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                order_date = dt.astimezone(ny_tz).strftime("%Y-%m-%d")
            except Exception:
                order_date = raw_ts[:10]
        if order_date == target_date:
            count += 1
    return count


def generate_review_report(
    account: Account,
    positions: Sequence[Position],
    open_orders: Sequence[OrderResult],
    recent_entries: Sequence[Dict[str, Any]],
    reports_dir: Path,
    initial_cash: float = 100000.0,
) -> Tuple[Path, str]:
    """Generate and save a Markdown portfolio review & trade journal report."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%d_%H%M%S")
    report_path = reports_dir / f"report_{stamp}.md"

    total_ret_pct = ((account.equity - initial_cash) / initial_cash * 100.0) if initial_cash > 0 else 0.0
    cash_pct = (account.cash / account.equity * 100.0) if account.equity > 0 else 0.0

    lines: List[str] = [
        f"# US Stock AI Paper Trading Review ({now.strftime('%Y-%m-%d %H:%M UTC')})",
        "",
        "## 1. Account Snapshot",
        f"- **Broker**: `{account.broker}` (`{account.status}`)",
        f"- **Equity**: `${account.equity:,.2f}` (vs `${initial_cash:,.2f}` baseline: `{total_ret_pct:+.2f}%`)",
        f"- **Cash**: `${account.cash:,.2f}` (`{cash_pct:.1f}%` of equity)",
        f"- **Realized P&L (local tracked)**: `${account.realized_pnl:+,.2f}`",
        f"- **Unrealized P&L**: `${account.unrealized_pnl:+,.2f}`",
        "",
        "## 2. Open Positions",
    ]

    if not positions:
        lines.append("_No open positions._")
    else:
        lines.append("| Symbol | Qty | Avg Entry | Current | Market Value | Weight | Unrealized P&L |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|")
        for p in positions:
            weight = (p.market_value / account.equity * 100.0) if account.equity > 0 else 0.0
            lines.append(
                f"| {p.symbol} | {p.qty:g} | ${p.avg_entry_price:.2f} | ${p.current_price:.2f} "
                f"| ${p.market_value:,.2f} | {weight:.1f}% | ${p.unrealized_pl:+,.2f} ({p.unrealized_plpc:+.2f}%) |"
            )

    lines.extend(["", "## 3. Open Orders"])
    if not open_orders:
        lines.append("_No open orders._")
    else:
        for o in open_orders:
            px_info = f"@ ${o.limit_price:.2f}" if o.limit_price else "market"
            lines.append(f"- `{o.order_id}`: {o.side.upper()} {o.qty:g} {o.symbol} ({o.order_type} {px_info}) [{o.status}]")

    lines.extend(["", "## 4. Recent Journal Entries"])
    if not recent_entries:
        lines.append("_No journal entries recorded yet._")
    else:
        for item in reversed(list(recent_entries[-20:])):
            ts = str(item.get("timestamp", ""))[:19]
            sym = item.get("symbol", "")
            action = str(item.get("action", "")).upper()
            status = item.get("status", "")
            qty = item.get("resolved_qty") or item.get("qty") or ""
            thesis = item.get("thesis", "")
            reasons = "; ".join(item.get("reasons", []))
            lines.append(f"- **[{ts}] {action} {qty} {sym}** — `{status}` | {reasons}" + (f" | Thesis: {thesis}" if thesis else ""))

    markdown = "\n".join(lines) + "\n"
    report_path.write_text(markdown, encoding="utf-8")
    return report_path, markdown

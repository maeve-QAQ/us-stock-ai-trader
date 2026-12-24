"""CLI entry point for the US Stock AI Paper Trader."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.briefing import build_briefing
from src.brokers.alpaca_broker import AlpacaAPIError, AlpacaPaperBroker
from src.brokers.base import Broker
from src.brokers.local_broker import LocalDrillBroker
from src.config import get_alpaca_credentials, load_config
from src.fundamentals import (
    build_local_mock_fundamentals,
    fetch_fundamentals,
    format_fundamentals_detail,
    format_fundamentals_table,
)
from src.journal import (
    append_entry,
    count_broker_today_orders,
    count_today_orders,
    generate_review_report,
    load_entries,
)
from src.market_intel import (
    clean_text,
    fetch_google_stock_news,
    fetch_upcoming_earnings,
    fetch_upcoming_macro_events,
    resolve_et_date,
    smart_truncate,
)
from src.models import DecisionPlan, NewsItem, OptionQuote
from src.options import is_option_symbol, parse_occ_symbol
from src.risk import RiskEngine


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _create_broker(config: Dict[str, Any], project_root: Path, broker_override: Optional[str]) -> Broker:
    broker_name = (broker_override or config.get("broker", "local")).strip().lower()
    if broker_name == "local":
        sim_cfg = config.get("local_sim", {})
        return LocalDrillBroker(
            state_path=project_root / "data" / "local_account.json",
            initial_cash=float(sim_cfg.get("initial_cash", 100000.0)),
            slippage_bps=float(sim_cfg.get("slippage_bps", 5.0)),
            start_day_index=int(sim_cfg.get("start_day_index", 25)),
        )
    if broker_name == "alpaca":
        alp_cfg = config.get("alpaca", {})
        api_key, api_secret = get_alpaca_credentials()
        return AlpacaPaperBroker(
            api_key=api_key,
            api_secret=api_secret,
            paper_base_url=str(alp_cfg.get("paper_base_url", "https://paper-api.alpaca.markets")),
            data_base_url=str(alp_cfg.get("data_base_url", "https://data.alpaca.markets")),
            data_feed=str(alp_cfg.get("data_feed", "iex")),
            options_feed=str(alp_cfg.get("options_feed", "indicative")),
        )
    raise ValueError(f"Unknown broker '{broker_name}'. Choose 'local' or 'alpaca'.")


def _cmd_status(broker: Broker) -> int:
    account = broker.get_account()
    positions = broker.get_positions()
    open_orders = broker.get_orders(status="open")
    clock = broker.get_clock()

    cash_pct = (account.cash / account.equity * 100.0) if account.equity > 0 else 0.0
    print(f"Broker      : {account.broker} ({account.status})")
    print(f"Market Clock: {clock.timestamp} | is_open={clock.is_open}")
    print(f"Equity      : ${account.equity:,.2f}")
    print(f"Cash        : ${account.cash:,.2f} ({cash_pct:.1f}%)")
    print(f"Buying Power: ${account.buying_power:,.2f}")
    print(f"Unrealized  : ${account.unrealized_pnl:+,.2f} | Realized: ${account.realized_pnl:+,.2f}")
    print("")
    print(f"Open Positions ({len(positions)}):")
    if not positions:
        print("  (None)")
    else:
        for p in positions:
            w = (p.market_value / account.equity * 100.0) if account.equity > 0 else 0.0
            print(
                f"  {p.symbol:<6} qty={p.qty:<8g} avg=${p.avg_entry_price:<8.2f} "
                f"cur=${p.current_price:<8.2f} val=${p.market_value:<10,.2f} "
                f"w={w:>5.1f}% uPL=${p.unrealized_pl:+,.2f} ({p.unrealized_plpc:+.2f}%)"
            )
    print("")
    print(f"Open Orders ({len(open_orders)}):")
    if not open_orders:
        print("  (None)")
    else:
        for o in open_orders:
            px = f"@ ${o.limit_price:.2f}" if o.limit_price else "market"
            print(f"  {o.order_id} | {o.side.upper()} {o.qty:g} {o.symbol} ({o.order_type} {px}) [{o.status}]")
    return 0


def _cmd_brief(broker: Broker, config: Dict[str, Any], project_root: Path) -> int:
    journal_path = project_root / "data" / "journal.jsonl"
    briefs_dir = project_root / "data" / "briefs"
    _, _, summary_text = build_briefing(broker, config, journal_path, briefs_dir)
    print(summary_text)
    return 0


def _cmd_execute(
    broker: Broker,
    config: Dict[str, Any],
    project_root: Path,
    plan_path: Path,
    dry_run: bool,
    allow_after_hours: bool,
) -> int:
    if not plan_path.exists():
        print(f"Error: Plan file not found: {plan_path}", file=sys.stderr)
        return 1

    raw_plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan = DecisionPlan.from_dict(raw_plan)

    account = broker.get_account()
    positions = broker.get_positions()
    open_orders = broker.get_orders(status="open")
    clock = broker.get_clock()

    symbols = sorted(
        set(config.get("watchlist", []))
        | {p.symbol.upper() for p in positions}
        | {d.symbol.upper() for d in plan.decisions if d.symbol}
    )
    latest_prices = broker.get_latest_prices(symbols)

    journal_path = project_root / "data" / "journal.jsonl"
    trade_date = clock.timestamp[:10] if clock.timestamp else datetime.now(timezone.utc).strftime("%Y-%m-%d")
    daily_orders = count_today_orders(journal_path, trade_date=trade_date)
    try:
        all_orders = broker.get_orders(status="all")
    except Exception:
        all_orders = list(open_orders)
    daily_orders = max(daily_orders, count_broker_today_orders(all_orders, trade_date=trade_date))

    require_open = bool(config.get("alpaca", {}).get("require_market_open", True))
    if broker.name == "local":
        require_open = False

    opt_cfg = config.get("options", {})
    opt_underlyings = sorted(
        {
            parse_occ_symbol(d.symbol).underlying
            for d in plan.decisions
            if d.symbol and is_option_symbol(d.symbol)
        }
    )
    option_quotes: Dict[str, OptionQuote] = {}
    if opt_underlyings:
        min_dte = int(opt_cfg.get("min_dte", 7))
        max_dte = int(opt_cfg.get("max_dte", 60))
        for und in opt_underlyings:
            try:
                for q in broker.get_option_chain(und, min_dte=min_dte, max_dte=max_dte):
                    option_quotes[q.symbol.upper()] = q
            except Exception:
                pass

    engine = RiskEngine(
        risk_config=config.get("risk", {}),
        watchlist=config.get("watchlist", []),
        require_market_open=require_open,
        options_config=opt_cfg,
    )
    evaluations = engine.evaluate_plan(
        plan=plan,
        account=account,
        positions=positions,
        open_orders=open_orders,
        latest_prices=latest_prices,
        clock=clock,
        daily_order_count=daily_orders,
        allow_after_hours=allow_after_hours,
        option_quotes=option_quotes,
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    print(f"Executing plan ({broker.name}) | dry_run={dry_run} | trade_date={trade_date}")
    if plan.market_view:
        print(f"Market view: {plan.market_view}")
    print("-" * 78)

    for decision, order_req, check in evaluations:
        action = decision.action.lower()
        if action == "hold":
            status = "hold"
            print(f"[HOLD    ] {decision.symbol:<6} | {decision.thesis or 'No action'}")
            append_entry(
                journal_path,
                {
                    "timestamp": now_iso,
                    "trade_date": trade_date,
                    "broker": broker.name,
                    "symbol": decision.symbol,
                    "action": "hold",
                    "status": status,
                    "reasons": check.reasons,
                    "thesis": decision.thesis,
                },
            )
            continue

        if not check.approved or order_req is None:
            status = "rejected"
            reason_str = "; ".join(check.reasons)
            print(f"[REJECTED] {action.upper():<4} {decision.symbol:<6} | {reason_str}")
            append_entry(
                journal_path,
                {
                    "timestamp": now_iso,
                    "trade_date": trade_date,
                    "broker": broker.name,
                    "symbol": decision.symbol,
                    "action": action,
                    "qty": decision.qty,
                    "notional_usd": decision.notional_usd,
                    "resolved_qty": check.resolved_qty,
                    "estimated_notional": check.estimated_notional,
                    "status": status,
                    "reasons": check.reasons,
                    "thesis": decision.thesis,
                },
            )
            continue

        if dry_run:
            status = "dry_run_approved"
            print(
                f"[DRY-RUN ] {order_req.side.upper():<4} {order_req.qty:g} {order_req.symbol:<6} "
                f"({order_req.order_type}, est=${check.estimated_notional:,.2f}) | OK"
            )
            append_entry(
                journal_path,
                {
                    "timestamp": now_iso,
                    "trade_date": trade_date,
                    "broker": broker.name,
                    "symbol": order_req.symbol,
                    "action": order_req.side,
                    "resolved_qty": order_req.qty,
                    "estimated_notional": check.estimated_notional,
                    "order_type": order_req.order_type,
                    "status": status,
                    "reasons": check.reasons,
                    "thesis": decision.thesis,
                },
            )
            continue

        try:
            order_res = broker.submit_order(order_req)
            fill_info = (
                f"@ ${order_res.filled_avg_price:.2f}"
                if order_res.filled_avg_price is not None
                else f"({order_res.status})"
            )
            print(
                f"[EXECUTED] {order_res.side.upper():<4} {order_res.qty:g} {order_res.symbol:<6} "
                f"{fill_info} | id={order_res.order_id} status={order_res.status}"
            )
            append_entry(
                journal_path,
                {
                    "timestamp": now_iso,
                    "trade_date": trade_date,
                    "broker": broker.name,
                    "symbol": order_res.symbol,
                    "action": order_res.side,
                    "resolved_qty": order_res.qty,
                    "estimated_notional": check.estimated_notional,
                    "order_id": order_res.order_id,
                    "order_status": order_res.status,
                    "filled_avg_price": order_res.filled_avg_price,
                    "status": "executed",
                    "reasons": check.reasons,
                    "thesis": decision.thesis,
                    "invalidation": decision.invalidation,
                },
            )
        except Exception as exc:
            print(f"[ERROR   ] {order_req.side.upper():<4} {order_req.symbol:<6} | {exc}")
            append_entry(
                journal_path,
                {
                    "timestamp": now_iso,
                    "trade_date": trade_date,
                    "broker": broker.name,
                    "symbol": order_req.symbol,
                    "action": order_req.side,
                    "resolved_qty": order_req.qty,
                    "status": "broker_error",
                    "reasons": [str(exc)],
                    "thesis": decision.thesis,
                },
            )
    return 0


def _cmd_review(broker: Broker, config: Dict[str, Any], project_root: Path) -> int:
    account = broker.get_account()
    positions = broker.get_positions()
    open_orders = broker.get_orders(status="open")
    journal_path = project_root / "data" / "journal.jsonl"
    reports_dir = project_root / "data" / "reports"
    entries = load_entries(journal_path, limit=30)
    initial_cash = float(config.get("local_sim", {}).get("initial_cash", 100000.0))
    report_path, markdown = generate_review_report(
        account=account,
        positions=positions,
        open_orders=open_orders,
        recent_entries=entries,
        reports_dir=reports_dir,
        initial_cash=initial_cash,
    )
    print(markdown)
    print(f"Saved review report: {report_path}")
    return 0


def _cmd_orders(broker: Broker, status: str) -> int:
    orders = broker.get_orders(status=status)
    print(f"Orders ({status}, count={len(orders)}):")
    if not orders:
        print("  (None)")
        return 0
    for o in orders:
        px = f"filled=${o.filled_avg_price:.2f}" if o.filled_avg_price else (
            f"limit=${o.limit_price:.2f}" if o.limit_price else "market"
        )
        print(
            f"  {o.order_id} | {o.submitted_at[:19]} | {o.side.upper():<4} {o.qty:g} {o.symbol:<6} "
            f"| {o.order_type} {px} | status={o.status}"
        )
    return 0


def _cmd_cancel(broker: Broker, order_id: str) -> int:
    ok = broker.cancel_order(order_id)
    if ok:
        print(f"Canceled order {order_id}.")
        return 0
    print(f"Order {order_id} was not open or not found.", file=sys.stderr)
    return 1


def _cmd_sim_step(broker: Broker, config: Dict[str, Any]) -> int:
    if not isinstance(broker, LocalDrillBroker):
        print("Error: sim-step is only available in local drill mode (--broker local).", file=sys.stderr)
        return 1
    res = broker.step_day()
    if not res.get("advanced"):
        print(res.get("message", "No further days."))
        return 0
    print(
        f"Advanced local sim to day_index={res['day_index']} ({res['date']}) | "
        f"Equity=${res['equity']:,.2f} | Cash=${res['cash']:,.2f}"
    )
    watchlist = config.get("watchlist", [])
    prices = broker.get_latest_prices(watchlist)
    print("Latest prices:", " | ".join(f"{s}=${prices[s]:.2f}" for s in watchlist if s in prices))
    news = broker.get_news(watchlist, limit=3)
    if news:
        print("Top headlines:")
        for n in news:
            print(f"  [{n.created_at[:10]}] ({','.join(n.symbols)}) {n.headline}")
    return 0


def _cmd_reset_local(broker: Broker, project_root: Path) -> int:
    if not isinstance(broker, LocalDrillBroker):
        print("Error: reset-local is only available in local drill mode (--broker local).", file=sys.stderr)
        return 1
    broker.reset()
    journal_path = project_root / "data" / "journal.jsonl"
    if journal_path.exists():
        journal_path.unlink()
    acct = broker.get_account()
    print(f"Reset local drill account to ${acct.cash:,.2f} cash and cleared local journal.")
    return 0


def _cmd_options(broker: Broker, symbol: str, min_dte: int, max_dte: int) -> int:
    sym = symbol.strip().upper()
    quotes = broker.get_option_chain(sym, min_dte=min_dte, max_dte=max_dte)
    print(f"Option Chain for {sym} (broker={broker.name}, DTE {min_dte}..{max_dte}, count={len(quotes)}):")
    if not quotes:
        print("  (No matching option contracts)")
        return 0
    print("  OCC Symbol              Type  Exp         DTE  Strike    Bid    Ask    Mid     IV   Delta   Theta")
    for q in quotes:
        print(
            f"  {q.symbol:<22}  {q.option_type:<4}  {q.expiration}  {q.dte:>3}  "
            f"{q.strike:>6.1f}  {q.bid:>5.2f}  {q.ask:>5.2f}  {q.mid:>5.2f}  "
            f"{q.iv * 100:>5.1f}%  {q.delta:>+6.2f}  {q.theta:>+6.2f}"
        )
    return 0


def _cmd_news(broker: Broker, symbol: str, days: int, limit: int) -> int:
    raw_sym = symbol.strip().upper()
    parsed = parse_occ_symbol(raw_sym) if is_option_symbol(raw_sym) else None
    sym = parsed.underlying if parsed is not None else raw_sym

    broker_items = broker.get_news([sym], limit=limit)
    google_items: List[NewsItem] = []
    warn: Optional[str] = None
    if broker.name != "local":
        google_items, warn = fetch_google_stock_news([sym], days=days, per_symbol=limit)

    def _norm(s: str) -> str:
        return " ".join("".join(c.lower() if c.isalnum() else " " for c in (s or "")).split())

    deduped: Dict[str, NewsItem] = {}
    for item in [*broker_items, *google_items]:
        headline = clean_text(item.headline)
        if not headline:
            continue
        key = _norm(headline)
        norm_item = NewsItem(
            id=item.id,
            headline=headline,
            summary=clean_text(item.summary),
            source=item.source,
            created_at=item.created_at,
            symbols=item.symbols,
            url=item.url,
            content=clean_text(item.content),
        )
        prev = deduped.get(key)
        if prev is None or (len(norm_item.summary) + len(norm_item.content)) > (len(prev.summary) + len(prev.content)):
            deduped[key] = norm_item

    ranked = sorted(deduped.values(), key=lambda n: n.created_at, reverse=True)[:limit]
    src_label = "local" if broker.name == "local" else "alpaca+google"
    print(f"News for {sym} (broker={broker.name}, sources={src_label}, days={days}, count={len(ranked)}):")
    if not ranked:
        print("  (No recent news found)")
    for item in ranked:
        ts = item.created_at[:16].replace("T", " ")
        print(f"  [{ts}] {item.headline} [{item.source}]")
        if item.summary:
            print(f"    Summary: {item.summary}")
        if item.content and item.content != item.summary:
            print(f"    Detail : {smart_truncate(item.content, 600)}")
        if item.url:
            print(f"    URL    : {item.url}")
    if warn:
        print(f"Warning: {warn}")
    return 0


def _cmd_fundamentals(
    broker: Broker,
    config: Dict[str, Any],
    project_root: Path,
    symbols: List[str],
    as_json: bool = False,
) -> int:
    held_underlyings: List[str] = []
    try:
        for p in broker.get_positions():
            und = parse_occ_symbol(p.symbol).underlying if is_option_symbol(p.symbol) else p.symbol.upper()
            if und not in held_underlyings:
                held_underlyings.append(und)
    except Exception:
        pass

    target_syms = [s.strip().upper() for s in symbols if s.strip()]
    is_watchlist_scan = not target_syms
    if is_watchlist_scan:
        target_syms = sorted(set(config.get("watchlist", [])) | set(held_underlyings))

    norm_price_syms = [
        parse_occ_symbol(s).underlying if is_option_symbol(s) else s
        for s in target_syms
    ]
    latest_prices: Dict[str, float] = {}
    try:
        latest_prices = broker.get_latest_prices(norm_price_syms)
    except Exception:
        pass

    cache_path = project_root / "data" / "fundamentals_cache.json"
    warn: Optional[str] = None
    if broker.name == "local":
        snapshots = build_local_mock_fundamentals(target_syms, latest_prices=latest_prices)
    else:
        snapshots, warn = fetch_fundamentals(
            target_syms,
            latest_prices=latest_prices,
            cache_path=cache_path,
        )

    if as_json:
        print(
            json.dumps(
                {
                    "broker": broker.name,
                    "count": len(snapshots),
                    "fundamentals": [f.to_dict() for f in snapshots],
                    "warning": warn,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    if not snapshots:
        print("No fundamental data returned.")
        if warn:
            print(f"Warning: {warn}")
        return 0

    if is_watchlist_scan or len(snapshots) > 5:
        print(f"Fundamentals Summary (broker={broker.name}, count={len(snapshots)}):")
        for line in format_fundamentals_table(snapshots, held_symbols=held_underlyings):
            print(line)
    else:
        for line in format_fundamentals_detail(snapshots):
            print(line)

    if warn:
        print(f"Warning: {warn}")
    return 0


def _cmd_refresh_cache(
    config: Dict[str, Any],
    project_root: Path,
    symbols: List[str],
    calendar_days: int = 45,
    strict: bool = False,
) -> int:
    """Refresh repo-tracked fundamentals and calendar caches without requiring broker credentials."""
    target_syms = [s.strip().upper() for s in symbols if s.strip()]
    if not target_syms:
        target_syms = sorted(set(config.get("watchlist", [])))

    today_et = resolve_et_date("")
    fund_cache = project_root / "data" / "fundamentals_cache.json"
    cal_cache = project_root / "data" / "calendar_cache.json"

    fundamentals, warn_f = fetch_fundamentals(target_syms, cache_path=fund_cache)
    earn_in, earn_next, warn_e = fetch_upcoming_earnings(
        target_syms,
        as_of_date=today_et,
        days=calendar_days,
        cache_path=cal_cache,
    )
    macro_events, warn_m = fetch_upcoming_macro_events(
        as_of_date=today_et,
        days=calendar_days,
        cache_path=cal_cache,
        cache_horizon_days=calendar_days,
    )

    live_fund = sum(1 for f in fundamentals if "(cached)" not in f.source)
    live_earn = sum(1 for e in (*earn_in, *earn_next) if "(cached)" not in e.source)
    live_macro = sum(1 for m in macro_events if "(cached)" not in m.source and m.source != "federalreserve.gov")

    print(f"Cache refresh complete (as_of={today_et.isoformat()}, horizon={calendar_days}d):")
    print(f"  Fundamentals : {len(fundamentals)} total ({live_fund} live) -> {fund_cache}")
    print(f"  Earnings     : {len(earn_in) + len(earn_next)} in view ({live_earn} live) -> {cal_cache}")
    print(f"  Macro events : {len(macro_events)} in view ({live_macro} live) -> {cal_cache}")
    for label, warn in (("Fundamentals", warn_f), ("Earnings", warn_e), ("Macro", warn_m)):
        if warn:
            print(f"  ! {label}: {warn}")

    if strict and (live_fund == 0 or (warn_e and "unavailable" in warn_e.lower())):
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="US Stock AI Paper Trader (Local Drill & Alpaca Paper)")
    parser.add_argument(
        "--broker",
        choices=["local", "alpaca"],
        default=None,
        help="Override broker from config.json ('local' or 'alpaca').",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Show account balance, positions, open orders, and clock.")
    sub.add_parser("brief", help="Generate and print market + news + fundamentals + portfolio briefing.")

    p_exec = sub.add_parser("execute", help="Validate and execute an AI decision plan JSON.")
    p_exec.add_argument("--plan", required=True, help="Path to DecisionPlan JSON file.")
    p_exec.add_argument("--dry-run", action="store_true", help="Run risk checks without submitting orders.")
    p_exec.add_argument(
        "--allow-after-hours",
        action="store_true",
        help="Allow submitting orders even when market clock reports closed.",
    )

    sub.add_parser("review", help="Generate a Markdown portfolio review report.")

    p_orders = sub.add_parser("orders", help="List broker orders.")
    p_orders.add_argument("--status", choices=["open", "closed", "all"], default="open")

    p_cancel = sub.add_parser("cancel", help="Cancel an open order.")
    p_cancel.add_argument("order_id", help="Order ID to cancel.")

    sub.add_parser("sim-step", help="Advance local drill simulation by 1 trading day.")
    sub.add_parser("reset-local", help="Reset local drill account and journal.")

    p_opts = sub.add_parser("options", help="Inspect option chain & Greeks for an underlying symbol.")
    p_opts.add_argument("symbol", help="Underlying ticker symbol (e.g. NVDA).")
    p_opts.add_argument("--min-dte", type=int, default=7, help="Minimum days to expiration.")
    p_opts.add_argument("--max-dte", type=int, default=60, help="Maximum days to expiration.")

    p_news = sub.add_parser("news", help="Fetch full Alpaca & Google News catalysts for a symbol.")
    p_news.add_argument("symbol", help="Ticker symbol (e.g. MU, NVDA).")
    p_news.add_argument("--days", type=int, default=5, help="Lookback window in days for Google News.")
    p_news.add_argument("--limit", type=int, default=10, help="Maximum news items to show.")

    p_fund = sub.add_parser(
        "fundamentals",
        help="Inspect valuation, growth, margins, cash flow, and balance sheet fundamentals.",
    )
    p_fund.add_argument(
        "symbols",
        nargs="*",
        help="Optional ticker symbol(s) to inspect/compare (e.g. GOOG AMZN). Omit to scan full watchlist.",
    )
    p_fund.add_argument("--json", action="store_true", help="Output fundamentals as raw JSON.")

    p_cache = sub.add_parser(
        "refresh-cache",
        help="Refresh data/fundamentals_cache.json and data/calendar_cache.json (no Alpaca credentials required).",
    )
    p_cache.add_argument(
        "symbols",
        nargs="*",
        help="Optional ticker symbol(s). Omit to refresh full watchlist from config.json.",
    )
    p_cache.add_argument(
        "--calendar-days",
        type=int,
        default=45,
        help="Forward horizon in days for cached earnings and macro calendars (default: 45).",
    )
    p_cache.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if live fundamentals or earnings refresh fails.",
    )
    return parser


def main(argv: Optional[List[str]] = None, project_root: Optional[Path] = None) -> int:
    _configure_stdio()
    root = project_root or Path(__file__).resolve().parent
    config = load_config(root)
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "refresh-cache":
            return _cmd_refresh_cache(
                config=config,
                project_root=root,
                symbols=list(args.symbols),
                calendar_days=int(args.calendar_days),
                strict=bool(args.strict),
            )

        broker = _create_broker(config, root, args.broker)
        if args.command == "status":
            return _cmd_status(broker)
        if args.command == "brief":
            return _cmd_brief(broker, config, root)
        if args.command == "execute":
            return _cmd_execute(
                broker=broker,
                config=config,
                project_root=root,
                plan_path=Path(args.plan),
                dry_run=bool(args.dry_run),
                allow_after_hours=bool(args.allow_after_hours),
            )
        if args.command == "review":
            return _cmd_review(broker, config, root)
        if args.command == "orders":
            return _cmd_orders(broker, args.status)
        if args.command == "cancel":
            return _cmd_cancel(broker, args.order_id)
        if args.command == "sim-step":
            return _cmd_sim_step(broker, config)
        if args.command == "reset-local":
            return _cmd_reset_local(broker, root)
        if args.command == "options":
            return _cmd_options(broker, args.symbol, args.min_dte, args.max_dte)
        if args.command == "news":
            return _cmd_news(broker, args.symbol, args.days, args.limit)
        if args.command == "fundamentals":
            return _cmd_fundamentals(broker, config, root, args.symbols, as_json=bool(args.json))
    except (AlpacaAPIError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

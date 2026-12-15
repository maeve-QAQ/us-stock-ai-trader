"""Builds structured market + news + portfolio briefings for AI trade decisions."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

from src.brokers.base import Broker
from src.indicators import summarize_bars
from src.journal import load_entries
from src.models import NewsItem, OptionQuote
from src.options import is_option_symbol, parse_occ_symbol


def build_briefing(
    broker: Broker,
    config: Dict[str, Any],
    journal_path: Path,
    briefs_dir: Path,
) -> Tuple[Path, Dict[str, Any], str]:
    """Collect account, watchlist bars, indicators, news, and recent journal entries."""
    briefs_dir.mkdir(parents=True, exist_ok=True)

    watchlist: List[str] = list(config.get("watchlist", []))
    account = broker.get_account()
    positions = broker.get_positions()
    open_orders = broker.get_orders(status="open")
    clock = broker.get_clock()

    all_symbols = sorted(set(watchlist) | {p.symbol.upper() for p in positions})
    equity_symbols = sorted(
        set(watchlist)
        | {
            (parse_occ_symbol(p.symbol).underlying if is_option_symbol(p.symbol) else p.symbol.upper())
            for p in positions
        }
    )
    bars_map = broker.get_bars(equity_symbols, limit=30)
    latest_prices = broker.get_latest_prices(all_symbols)
    news_items: List[NewsItem] = broker.get_news(equity_symbols, limit=25)
    recent_journal = load_entries(journal_path, limit=5)

    summaries: List[Dict[str, Any]] = []
    for sym in equity_symbols:
        summaries.append(summarize_bars(sym, bars_map.get(sym, []), latest_prices.get(sym)))

    options_cfg = config.get("options", {})
    options_candidates: List[OptionQuote] = []
    if options_cfg.get("enabled", False):
        min_dte = int(options_cfg.get("min_dte", 7))
        max_dte = int(options_cfg.get("max_dte", 60))
        held_underlyings = [
            (parse_occ_symbol(p.symbol).underlying if is_option_symbol(p.symbol) else p.symbol.upper())
            for p in positions
        ]
        movers = sorted(
            [s for s in summaries if s.get("ret_1d_pct") is not None and s["symbol"] in watchlist],
            key=lambda s: abs(float(s["ret_1d_pct"])),
            reverse=True,
        )
        mover_syms = [s["symbol"] for s in movers[:3]] if movers else list(watchlist[:3])
        candidate_underlyings: List[str] = []
        for sym in held_underlyings + mover_syms:
            if sym not in candidate_underlyings:
                candidate_underlyings.append(sym)
            if len(candidate_underlyings) >= 4:
                break
        for sym in candidate_underlyings:
            spot = latest_prices.get(sym)
            try:
                chain = broker.get_option_chain(sym, min_dte=min_dte, max_dte=max_dte)
            except Exception:
                chain = []
            if not chain:
                continue
            nearest_exp = min(q.expiration for q in chain)
            exp_quotes = [q for q in chain if q.expiration == nearest_exp]
            for opt_type in ("call", "put"):
                typed = [q for q in exp_quotes if q.option_type == opt_type]
                if not typed:
                    continue
                if spot and spot > 0:
                    best = min(typed, key=lambda q: abs(q.strike - spot))
                else:
                    best = typed[len(typed) // 2]
                options_candidates.append(best)

    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%d_%H%M%S")
    brief_path = briefs_dir / f"brief_{stamp}.json"

    brief_data: Dict[str, Any] = {
        "generated_at_utc": now.isoformat(),
        "broker": broker.name,
        "clock": clock.to_dict(),
        "account": account.to_dict(),
        "positions": [p.to_dict() for p in positions],
        "open_orders": [o.to_dict() for o in open_orders],
        "risk_limits": config.get("risk", {}),
        "options_limits": options_cfg,
        "market_summaries": summaries,
        "options_candidates": [q.to_dict() for q in options_candidates],
        "recent_news": [n.to_dict() for n in news_items],
        "recent_journal": recent_journal,
    }
    brief_path.write_text(json.dumps(brief_data, indent=2, ensure_ascii=False), encoding="utf-8")

    # Build concise Markdown summary for terminal / AI reading
    cash_pct = (account.cash / account.equity * 100.0) if account.equity > 0 else 0.0
    lines: List[str] = [
        f"=== US Stock AI Trading Brief ({broker.name}) ===",
        f"Clock: {clock.timestamp} | Market Open: {clock.is_open}",
        f"Account: Equity=${account.equity:,.2f} | Cash=${account.cash:,.2f} ({cash_pct:.1f}%) | Buying Power=${account.buying_power:,.2f}",
        "",
        "--- Positions ---",
    ]
    if not positions:
        lines.append("(None)")
    else:
        for p in positions:
            w = (p.market_value / account.equity * 100.0) if account.equity > 0 else 0.0
            lines.append(
                f"  {p.symbol:<6} qty={p.qty:g} avg=${p.avg_entry_price:.2f} cur=${p.current_price:.2f} "
                f"val=${p.market_value:,.2f} ({w:.1f}%) uPL=${p.unrealized_pl:+,.2f} ({p.unrealized_plpc:+.2f}%)"
            )

    lines.extend(["", "--- Watchlist Technicals ---"])
    lines.append("  Symbol  Price     1D%     5D%    20D%   SMA20   vsSMA20   RSI14   Vol20%  VolRatio")
    for s in summaries:
        def _fmt(v: Any, suffix: str = "") -> str:
            return f"{v:.2f}{suffix}" if v is not None else "n/a"

        lines.append(
            f"  {s['symbol']:<6} "
            f"{_fmt(s['latest_price']):>7} "
            f"{_fmt(s['ret_1d_pct'], '%'):>7} "
            f"{_fmt(s['ret_5d_pct'], '%'):>7} "
            f"{_fmt(s['ret_20d_pct'], '%'):>7} "
            f"{_fmt(s['sma20']):>7} "
            f"{_fmt(s['price_vs_sma20_pct'], '%'):>8} "
            f"{_fmt(s['rsi14']):>7} "
            f"{_fmt(s['vol_20d_ann_pct'], '%'):>8} "
            f"{_fmt(s['volume_ratio_20d'], 'x'):>8}"
        )

    if options_candidates:
        lines.extend(["", "--- Near-ATM Options Candidates (Level 2 Enabled) ---"])
        lines.append("  OCC Symbol              Type  Exp         DTE  Strike    Bid    Ask    Mid     IV   Delta")
        for q in options_candidates:
            lines.append(
                f"  {q.symbol:<22}  {q.option_type:<4}  {q.expiration}  {q.dte:>3}  "
                f"{q.strike:>6.1f}  {q.bid:>5.2f}  {q.ask:>5.2f}  {q.mid:>5.2f}  "
                f"{q.iv * 100:>5.1f}%  {q.delta:>+6.2f}"
            )

    lines.extend(["", "--- Recent News Catalysts ---"])
    if not news_items:
        lines.append("(No recent news returned)")
    else:
        for n in news_items[:15]:
            syms_tag = ",".join(n.symbols) if n.symbols else "MARKET"
            lines.append(f"  [{n.created_at[:10]}] ({syms_tag}) {n.headline} [{n.source}]")
            if n.summary:
                lines.append(f"      {n.summary[:180]}")

    lines.extend(["", f"Saved JSON brief: {brief_path}"])
    return brief_path, brief_data, "\n".join(lines)

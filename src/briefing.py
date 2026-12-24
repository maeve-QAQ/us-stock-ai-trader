"""Builds structured market + news + calendar + portfolio briefings for AI trade decisions."""

from __future__ import annotations

import concurrent.futures
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.brokers.base import Broker
from src.fundamentals import (
    build_local_mock_fundamentals,
    fetch_fundamentals,
    format_fundamentals_table,
)
from src.indicators import summarize_bars
from src.journal import load_entries
from src.market_intel import (
    BENCHMARK_LABELS,
    ETF_NOISE_TICKERS,
    build_local_mock_intel,
    clean_text,
    fetch_google_stock_news,
    fetch_market_headlines,
    fetch_upcoming_earnings,
    fetch_upcoming_macro_events,
    format_large_usd,
    resolve_et_date,
    smart_truncate,
)
from src.models import EarningsEvent, FundamentalSnapshot, MacroEvent, NewsItem, OptionQuote
from src.options import is_option_symbol, parse_occ_symbol


def _norm_key(text: str) -> str:
    return " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in (text or "")).split())


def _dedupe_and_rank_news(
    items: Sequence[NewsItem],
    equity_symbols: Sequence[str],
    held_symbols: Sequence[str],
    max_items: int = 25,
    max_per_symbol: int = 3,
) -> List[NewsItem]:
    """Deduplicate multi-source stock news, prioritize held tickers, and cap per-ticker spam."""
    equity_set = {s.upper() for s in equity_symbols}
    held_set = {s.upper() for s in held_symbols}

    by_id: Dict[str, NewsItem] = {}
    by_title: Dict[str, NewsItem] = {}
    ordered_unique: List[NewsItem] = []

    for raw in items:
        clean_syms = sorted({s.upper() for s in raw.symbols if s.strip()})
        # Drop pure ETF noise items unless ETF is an explicitly held underlying
        if clean_syms and all(s in ETF_NOISE_TICKERS and s not in held_set for s in clean_syms):
            continue

        item = NewsItem(
            id=raw.id,
            headline=clean_text(raw.headline),
            summary=clean_text(raw.summary),
            source=raw.source,
            created_at=raw.created_at,
            symbols=clean_syms,
            url=raw.url,
            content=clean_text(raw.content),
        )
        if not item.headline:
            continue

        title_key = _norm_key(item.headline)
        existing: Optional[NewsItem] = None
        if item.id and item.id in by_id:
            existing = by_id[item.id]
        elif title_key and title_key in by_title:
            existing = by_title[title_key]

        if existing is not None:
            existing.symbols = sorted(set(existing.symbols) | set(item.symbols))
            existing_score = len(existing.summary) + len(existing.content)
            new_score = len(item.summary) + len(item.content)
            if new_score > existing_score:
                existing.summary = item.summary or existing.summary
                existing.content = item.content or existing.content
                if item.source and existing.source != item.source:
                    existing.source = f"{item.source}"
                if item.url and not existing.url:
                    existing.url = item.url
            continue

        if item.id:
            by_id[item.id] = item
        if title_key:
            by_title[title_key] = item
        ordered_unique.append(item)

    # Sort newest-first, then stable-partition held positions ahead of watchlist
    ordered_unique.sort(key=lambda n: n.created_at, reverse=True)
    held_news = [n for n in ordered_unique if set(n.symbols) & held_set]
    other_news = [n for n in ordered_unique if not (set(n.symbols) & held_set)]
    prioritized = held_news + other_news

    per_sym_count: Dict[str, int] = {}
    capped: List[NewsItem] = []
    for item in prioritized:
        relevant = [s for s in item.symbols if s in equity_set] or list(item.symbols)
        if relevant and all(per_sym_count.get(s, 0) >= max_per_symbol for s in relevant):
            continue
        capped.append(item)
        for s in relevant:
            per_sym_count[s] = per_sym_count.get(s, 0) + 1
        if len(capped) >= max_items:
            break
    return capped


def _select_news_body(item: NewsItem) -> str:
    """Return full summary or richer article content without choppy 180-char cutoff."""
    summary_txt = clean_text(item.summary)
    content_txt = clean_text(item.content)
    if summary_txt:
        if len(summary_txt) < 160 and len(content_txt) > len(summary_txt) + 80:
            return smart_truncate(content_txt, 420)
        if len(summary_txt) > 420:
            return smart_truncate(summary_txt, 420)
        return summary_txt
    if content_txt:
        return smart_truncate(content_txt, 380)
    return ""


def build_briefing(
    broker: Broker,
    config: Dict[str, Any],
    journal_path: Path,
    briefs_dir: Path,
) -> Tuple[Path, Dict[str, Any], str]:
    """Collect account, benchmarks, calendars, market headlines, watchlist bars, news, and journal."""
    briefs_dir.mkdir(parents=True, exist_ok=True)

    watchlist: List[str] = list(config.get("watchlist", []))
    benchmarks: List[str] = list(config.get("benchmarks", []))
    brief_cfg: Dict[str, Any] = dict(config.get("briefing", {}))
    cal_days = int(brief_cfg.get("calendar_days", 7))
    mkt_hl_limit = int(brief_cfg.get("market_headlines_limit", 8))
    stock_news_limit = int(brief_cfg.get("stock_news_limit", 20))
    google_stock_news_enabled = bool(brief_cfg.get("google_stock_news_enabled", True))
    fundamentals_enabled = bool(brief_cfg.get("fundamentals_enabled", True))
    enable_external_intel = bool(brief_cfg.get("enable_external_intel", True))

    account = broker.get_account()
    positions = broker.get_positions()
    open_orders = broker.get_orders(status="open")
    clock = broker.get_clock()

    held_underlyings: List[str] = []
    for p in positions:
        und = parse_occ_symbol(p.symbol).underlying if is_option_symbol(p.symbol) else p.symbol.upper()
        if und not in held_underlyings:
            held_underlyings.append(und)
    held_set = set(held_underlyings)

    equity_symbols = sorted(set(watchlist) | held_set)
    bar_symbols = sorted(set(equity_symbols) | set(benchmarks))
    all_price_symbols = sorted(set(bar_symbols) | {p.symbol.upper() for p in positions})

    bars_map = broker.get_bars(bar_symbols, limit=30)
    latest_prices = broker.get_latest_prices(all_price_symbols)
    recent_journal = load_entries(journal_path, limit=5)

    summaries: List[Dict[str, Any]] = [
        summarize_bars(sym, bars_map.get(sym, []), latest_prices.get(sym))
        for sym in equity_symbols
    ]
    benchmark_summaries: List[Dict[str, Any]] = []
    for sym in benchmarks:
        b_sum = summarize_bars(sym, bars_map.get(sym, []), latest_prices.get(sym))
        b_sum["label"] = BENCHMARK_LABELS.get(sym, sym)
        benchmark_summaries.append(b_sum)

    movers = sorted(
        [
            s
            for s in summaries
            if s.get("ret_1d_pct") is not None
            and s["symbol"] in watchlist
            and s["symbol"] not in ETF_NOISE_TICKERS
        ],
        key=lambda s: abs(float(s["ret_1d_pct"])),
        reverse=True,
    )
    mover_syms = (
        [s["symbol"] for s in movers[:3]]
        if movers
        else [s for s in watchlist if s not in ETF_NOISE_TICKERS][:3]
    )

    as_of_date = resolve_et_date(clock.timestamp)
    intel_warnings: List[str] = []
    market_headlines: List[NewsItem] = []
    earnings_7d: List[EarningsEvent] = []
    earnings_next: List[EarningsEvent] = []
    macro_7d: List[MacroEvent] = []
    fundamentals: List[FundamentalSnapshot] = []
    news_items: List[NewsItem] = []
    fundamentals_cache_path = briefs_dir.parent / "fundamentals_cache.json"
    calendar_cache_path = briefs_dir.parent / "calendar_cache.json"

    if broker.name == "local" or not enable_external_intel:
        market_headlines, earnings_7d, earnings_next, macro_7d = build_local_mock_intel(
            as_of_date=as_of_date,
            equity_symbols=equity_symbols,
            held_symbols=held_underlyings,
        )
        if fundamentals_enabled:
            fundamentals = build_local_mock_fundamentals(
                equity_symbols=equity_symbols,
                latest_prices=latest_prices,
            )
        raw_local_news = broker.get_news(equity_symbols, limit=25)
        news_items = _dedupe_and_rank_news(
            raw_local_news,
            equity_symbols=equity_symbols,
            held_symbols=held_underlyings,
            max_items=max(stock_news_limit, 25),
            max_per_symbol=4,
        )
    else:
        non_etf_held = [s for s in held_underlyings if s not in ETF_NOISE_TICKERS]
        non_etf_watch = [s for s in equity_symbols if s not in ETF_NOISE_TICKERS]
        google_focus: List[str] = []
        for sym in non_etf_held + mover_syms:
            if sym not in google_focus and sym not in ETF_NOISE_TICKERS:
                google_focus.append(sym)
            if len(google_focus) >= 8:
                break

        raw_alpaca_held: List[NewsItem] = []
        raw_alpaca_watch: List[NewsItem] = []
        raw_google_stock: List[NewsItem] = []

        with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
            fut_earn = pool.submit(
                fetch_upcoming_earnings,
                equity_symbols,
                as_of_date,
                cal_days,
                held_underlyings,
                10,
                calendar_cache_path,
            )
            fut_macro = pool.submit(
                fetch_upcoming_macro_events,
                as_of_date,
                cal_days,
                10,
                calendar_cache_path,
            )
            fut_mkt = pool.submit(fetch_market_headlines, mkt_hl_limit)
            fut_fund = (
                pool.submit(
                    fetch_fundamentals,
                    equity_symbols,
                    latest_prices,
                    10,
                    fundamentals_cache_path,
                )
                if fundamentals_enabled
                else None
            )
            fut_alp_held = (
                pool.submit(broker.get_news, non_etf_held, 15)
                if non_etf_held
                else None
            )
            fut_alp_watch = (
                pool.submit(broker.get_news, non_etf_watch, 30)
                if non_etf_watch
                else None
            )
            fut_goog_stock = (
                pool.submit(fetch_google_stock_news, google_focus, 3, 2)
                if (google_stock_news_enabled and google_focus)
                else None
            )

            try:
                earnings_7d, earnings_next, warn_e = fut_earn.result()
                if warn_e:
                    intel_warnings.append(warn_e)
            except Exception as exc:
                intel_warnings.append(f"Earnings calendar failed: {exc}")

            try:
                macro_7d, warn_m = fut_macro.result()
                if warn_m:
                    intel_warnings.append(warn_m)
            except Exception as exc:
                intel_warnings.append(f"Macro calendar failed: {exc}")

            try:
                market_headlines, warn_h = fut_mkt.result()
                if warn_h:
                    intel_warnings.append(warn_h)
            except Exception as exc:
                intel_warnings.append(f"Market headlines failed: {exc}")

            if fut_fund is not None:
                try:
                    fundamentals, warn_f = fut_fund.result()
                    if warn_f:
                        intel_warnings.append(warn_f)
                except Exception as exc:
                    intel_warnings.append(f"Fundamentals fetch failed: {exc}")

            if fut_alp_held is not None:
                try:
                    raw_alpaca_held = fut_alp_held.result()
                except Exception as exc:
                    intel_warnings.append(f"Held-position Alpaca news failed: {exc}")

            if fut_alp_watch is not None:
                try:
                    raw_alpaca_watch = fut_alp_watch.result()
                except Exception as exc:
                    intel_warnings.append(f"Watchlist Alpaca news failed: {exc}")

            if fut_goog_stock is not None:
                try:
                    raw_google_stock, warn_g = fut_goog_stock.result()
                    if warn_g:
                        intel_warnings.append(warn_g)
                except Exception as exc:
                    intel_warnings.append(f"Google stock news failed: {exc}")

        news_items = _dedupe_and_rank_news(
            [*raw_alpaca_held, *raw_alpaca_watch, *raw_google_stock],
            equity_symbols=equity_symbols,
            held_symbols=held_underlyings,
            max_items=max(stock_news_limit, 25),
            max_per_symbol=3,
        )

    options_cfg = config.get("options", {})
    options_candidates: List[OptionQuote] = []
    if options_cfg.get("enabled", False):
        min_dte = int(options_cfg.get("min_dte", 7))
        max_dte = int(options_cfg.get("max_dte", 60))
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
        "market_benchmarks": benchmark_summaries,
        "market_summaries": summaries,
        "fundamentals": [f.to_dict() for f in fundamentals],
        "upcoming_earnings_7d": [e.to_dict() for e in earnings_7d],
        "upcoming_earnings_next": [e.to_dict() for e in earnings_next],
        "upcoming_macro_7d": [m.to_dict() for m in macro_7d],
        "market_headlines": [n.to_dict() for n in market_headlines],
        "options_candidates": [q.to_dict() for q in options_candidates],
        "recent_news": [n.to_dict() for n in news_items],
        "recent_journal": recent_journal,
        "intel_warnings": intel_warnings,
    }
    brief_path.write_text(json.dumps(brief_data, indent=2, ensure_ascii=False), encoding="utf-8")

    def _fmt(v: Any, suffix: str = "", signed: bool = False) -> str:
        if v is None:
            return "n/a"
        fmt_spec = "+.2f" if signed else ".2f"
        return f"{float(v):{fmt_spec}}{suffix}"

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

    if benchmark_summaries:
        lines.extend(["", "--- Market & Sector Benchmarks ---"])
        lines.append("  Symbol  Label          Price     1D%     5D%    20D%   vsSMA20   RSI14")
        for b in benchmark_summaries:
            lines.append(
                f"  {b['symbol']:<6} "
                f"{str(b.get('label', b['symbol'])):<12} "
                f"{_fmt(b['latest_price']):>7} "
                f"{_fmt(b['ret_1d_pct'], '%', signed=True):>7} "
                f"{_fmt(b['ret_5d_pct'], '%', signed=True):>7} "
                f"{_fmt(b['ret_20d_pct'], '%', signed=True):>7} "
                f"{_fmt(b['price_vs_sma20_pct'], '%', signed=True):>8} "
                f"{_fmt(b['rsi14']):>7}"
            )

    lines.extend(["", f"--- Upcoming Earnings (Next {cal_days} Days) ---"])
    if not earnings_7d:
        lines.append(f"  (None in next {cal_days} days)")
    else:
        for ev in earnings_7d:
            dday = "TODAY" if ev.days_until == 0 else f"D+{ev.days_until}"
            held_tag = "[HELD]" if ev.is_held else "[WATCH]"
            eps_part = f"EPS Est: ${ev.eps_forecast:.2f}" if ev.eps_forecast is not None else "EPS Est: n/a"
            rev_str = format_large_usd(ev.revenue_forecast)
            rev_part = f"Rev Est: {rev_str}" if rev_str else "Rev Est: n/a"
            lines.append(
                f"  {ev.date} ({dday:<5})  {ev.symbol:<6} {held_tag:<7} {ev.session:<8} {eps_part} | {rev_part}"
            )
    if earnings_next:
        preview = ", ".join(
            f"{ev.symbol}{'[HELD]' if ev.is_held else ''} {ev.date}" for ev in earnings_next
        )
        lines.append(f"  Next upcoming: {preview}")

    lines.extend(["", f"--- Upcoming Macro Calendar (Next {cal_days} Days) ---"])
    if not macro_7d:
        lines.append(f"  (No major US macro releases in next {cal_days} days)")
    else:
        for m in macro_7d:
            tag = f"[{m.impact}/{m.category}]"
            stats: List[str] = []
            if m.forecast:
                stats.append(f"Fcst: {m.forecast}")
            if m.previous:
                stats.append(f"Prev: {m.previous}")
            if m.actual:
                stats.append(f"Act: {m.actual}")
            stat_str = f" | {' | '.join(stats)}" if stats else ""
            lines.append(f"  {m.date} {m.time_et:<8} {tag:<14} {m.title}{stat_str}")

    lines.extend(["", "--- Market Headlines (Google News / CNBC) ---"])
    if not market_headlines:
        lines.append("  (No market headlines returned)")
    else:
        for n in market_headlines:
            ts = n.created_at[:16].replace("T", " ")
            lines.append(f"  [{ts}] {n.headline} [{n.source}]")
            if n.summary:
                lines.append(f"      {smart_truncate(n.summary, 320)}")

    lines.extend(["", "--- Watchlist Technicals ---"])
    lines.append("  Symbol  Price     1D%     5D%    20D%   SMA20   vsSMA20   RSI14   Vol20%  VolRatio")
    for s in summaries:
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

    if fundamentals_enabled:
        lines.extend(["", "--- Watchlist Fundamentals (Valuation, Growth, Margins & Cash Flow) ---"])
        if not fundamentals:
            lines.append("  (No fundamental snapshots returned)")
        else:
            lines.extend(format_fundamentals_table(fundamentals, held_symbols=held_underlyings))

    if options_candidates:
        lines.extend(["", "--- Near-ATM Options Candidates (Level 2 Enabled) ---"])
        lines.append("  OCC Symbol              Type  Exp         DTE  Strike    Bid    Ask    Mid     IV   Delta")
        for q in options_candidates:
            lines.append(
                f"  {q.symbol:<22}  {q.option_type:<4}  {q.expiration}  {q.dte:>3}  "
                f"{q.strike:>6.1f}  {q.bid:>5.2f}  {q.ask:>5.2f}  {q.mid:>5.2f}  "
                f"{q.iv * 100:>5.1f}%  {q.delta:>+6.2f}"
            )

    lines.extend(["", "--- Recent News Catalysts (Holdings & Watchlist) ---"])
    if not news_items:
        lines.append("(No recent news returned)")
    else:
        for n in news_items[:stock_news_limit]:
            syms_tag = ",".join(n.symbols) if n.symbols else "MARKET"
            held_prefix = "[HELD] " if (set(n.symbols) & held_set) else ""
            ts = n.created_at[:16].replace("T", " ")
            lines.append(f"  [{ts}] ({syms_tag}) {held_prefix}{n.headline} [{n.source}]")
            body = _select_news_body(n)
            if body:
                lines.append(f"      {body}")

    if intel_warnings:
        lines.extend(["", "--- Intel Warnings ---"])
        for w in intel_warnings:
            lines.append(f"  ! {w}")

    lines.extend(["", f"Saved JSON brief: {brief_path}"])
    return brief_path, brief_data, "\n".join(lines)

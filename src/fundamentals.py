"""Fundamental data fetching (TradingView primary, SEC EDGAR & cache fallback) and formatting."""

from __future__ import annotations

import json
import time
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.market_intel import ETF_NOISE_TICKERS, format_large_usd
from src.models import FundamentalSnapshot
from src.options import is_option_symbol, parse_occ_symbol

_BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
_SEC_UA = "us-stock-ai-trader/1.0 (paper-trading-research@example.com)"

_TV_FUNDAMENTAL_COLUMNS: List[str] = [
    "name",
    "exchange",
    "type",
    "description",
    "sector",
    "industry",
    "close",
    "market_cap_basic",
    "enterprise_value_current",
    "price_earnings_ttm",
    "price_earnings_growth_ttm",
    "price_sales_current",
    "enterprise_value_ebitda_ttm",
    "price_book_fq",
    "price_free_cash_flow_ttm",
    "dividends_yield_current",
    "total_revenue_ttm",
    "total_revenue_yoy_growth_ttm",
    "total_revenue_yoy_growth_fq",
    "earnings_per_share_diluted_ttm",
    "earnings_per_share_diluted_yoy_growth_ttm",
    "earnings_per_share_forecast_next_fq",
    "revenue_forecast_next_fq",
    "gross_margin_ttm",
    "operating_margin_ttm",
    "net_margin_ttm",
    "return_on_equity_fq",
    "return_on_invested_capital_fq",
    "cash_f_operating_activities_ttm",
    "capital_expenditures_ttm",
    "free_cash_flow_ttm",
    "cash_n_short_term_invest_fq",
    "total_debt_fq",
    "debt_to_equity_fq",
    "current_ratio_fq",
    "price_target_average",
]

_SEC_CIK_CACHE: Dict[str, str] = {}


def _to_float(val: Any, ndigits: Optional[int] = None) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if num != num:  # NaN check
        return None
    return round(num, ndigits) if ndigits is not None else num


def _normalize_equity_symbols(symbols: Sequence[str]) -> List[str]:
    clean: List[str] = []
    seen = set()
    for raw in symbols:
        sym = str(raw or "").strip().upper()
        if not sym:
            continue
        if is_option_symbol(sym):
            sym = parse_occ_symbol(sym).underlying
        if sym in ETF_NOISE_TICKERS or sym in seen:
            continue
        seen.add(sym)
        clean.append(sym)
    return clean


def _apply_live_price_adjustments(
    snap: FundamentalSnapshot,
    live_price: Optional[float],
) -> FundamentalSnapshot:
    prev_price = snap.as_of_price
    ref_price = live_price if (live_price is not None and live_price > 0) else snap.as_of_price
    if ref_price is not None and ref_price > 0:
        if prev_price is not None and prev_price > 0 and abs(ref_price - prev_price) / prev_price > 1e-4:
            ratio = float(ref_price) / float(prev_price)
            if snap.market_cap is not None and snap.market_cap > 0:
                snap.market_cap = round(snap.market_cap * ratio, 2)
            if snap.eps_diluted_ttm is not None and snap.eps_diluted_ttm > 0:
                snap.pe_ttm = round(ref_price / snap.eps_diluted_ttm, 2)
            elif snap.pe_ttm is not None and snap.pe_ttm > 0:
                snap.pe_ttm = round(snap.pe_ttm * ratio, 2)
            if snap.ps_ttm is not None and snap.ps_ttm > 0:
                snap.ps_ttm = round(snap.ps_ttm * ratio, 2)
            if snap.pb_fq is not None and snap.pb_fq > 0:
                snap.pb_fq = round(snap.pb_fq * ratio, 2)
            if snap.price_fcf_ttm is not None and snap.price_fcf_ttm > 0:
                snap.price_fcf_ttm = round(snap.price_fcf_ttm * ratio, 2)
            if (
                snap.market_cap is not None
                and snap.total_debt_fq is not None
                and snap.cash_and_st_inv_fq is not None
            ):
                new_ev = snap.market_cap + snap.total_debt_fq - snap.cash_and_st_inv_fq
                if snap.enterprise_value is not None and snap.enterprise_value > 0 and snap.ev_ebitda_ttm is not None:
                    snap.ev_ebitda_ttm = round(snap.ev_ebitda_ttm * (new_ev / snap.enterprise_value), 2)
                snap.enterprise_value = round(new_ev, 2)

        snap.as_of_price = round(float(ref_price), 2)
        if snap.price_target_avg is not None and snap.price_target_avg > 0:
            snap.price_target_upside_pct = round(((snap.price_target_avg / ref_price) - 1.0) * 100.0, 2)
        if snap.pe_ttm is None and snap.eps_diluted_ttm is not None and snap.eps_diluted_ttm > 0:
            snap.pe_ttm = round(ref_price / snap.eps_diluted_ttm, 2)
    if snap.net_cash_fq is None and snap.cash_and_st_inv_fq is not None and snap.total_debt_fq is not None:
        snap.net_cash_fq = snap.cash_and_st_inv_fq - snap.total_debt_fq
    return snap


def _load_cache(cache_path: Optional[Path]) -> Tuple[Dict[str, FundamentalSnapshot], str]:
    if cache_path is None or not cache_path.exists():
        return {}, ""
    try:
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
        updated_at = str(raw.get("updated_at_utc") or "")
        items = raw.get("items") or {}
        result: Dict[str, FundamentalSnapshot] = {}
        for sym, rec in items.items():
            if isinstance(rec, dict):
                snap = FundamentalSnapshot.from_dict(rec)
                if snap.symbol:
                    result[snap.symbol] = snap
        return result, updated_at
    except Exception:
        return {}, ""


def _save_cache(cache_path: Optional[Path], snapshots: Sequence[FundamentalSnapshot]) -> None:
    if cache_path is None or not snapshots:
        return
    try:
        existing, _ = _load_cache(cache_path)
        for snap in snapshots:
            existing[snap.symbol] = snap
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "items": {sym: snap.to_dict() for sym, snap in sorted(existing.items())},
        }
        cache_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def parse_tradingview_fundamentals(
    raw_json: Dict[str, Any],
    latest_prices: Optional[Dict[str, float]] = None,
) -> List[FundamentalSnapshot]:
    """Parse TradingView Scanner response into FundamentalSnapshot objects."""
    price_map = {k.upper(): float(v) for k, v in (latest_prices or {}).items() if v is not None}
    best_rows: Dict[str, Tuple[Tuple[int, int], Dict[str, Any]]] = {}

    for row in raw_json.get("data") or []:
        cols = row.get("d") or []
        if len(cols) < len(_TV_FUNDAMENTAL_COLUMNS):
            continue
        rec = dict(zip(_TV_FUNDAMENTAL_COLUMNS, cols))
        sym = str(rec.get("name") or "").strip().upper()
        sec_type = str(rec.get("type") or "").strip().lower()
        if not sym or sec_type == "fund":
            continue
        # Prefer primary stocks/DRs with populated market cap & revenue
        rank = (
            0 if sec_type in ("stock", "dr") else 1,
            0 if rec.get("market_cap_basic") is not None else 1,
        )
        prev = best_rows.get(sym)
        if prev is None or rank < prev[0]:
            best_rows[sym] = (rank, rec)

    snapshots: List[FundamentalSnapshot] = []
    for sym in sorted(best_rows.keys()):
        _, rec = best_rows[sym]
        capex_raw = _to_float(rec.get("capital_expenditures_ttm"))
        capex_pos = abs(capex_raw) if capex_raw is not None else None
        cash_val = _to_float(rec.get("cash_n_short_term_invest_fq"))
        debt_val = _to_float(rec.get("total_debt_fq"))
        net_cash = (cash_val - debt_val) if (cash_val is not None and debt_val is not None) else None

        snap = FundamentalSnapshot(
            symbol=sym,
            name=str(rec.get("description") or "").strip(),
            sector=str(rec.get("sector") or "").strip(),
            industry=str(rec.get("industry") or "").strip(),
            source="tradingview",
            as_of_price=_to_float(rec.get("close"), 2),
            market_cap=_to_float(rec.get("market_cap_basic")),
            enterprise_value=_to_float(rec.get("enterprise_value_current")),
            pe_ttm=_to_float(rec.get("price_earnings_ttm"), 2),
            peg_ttm=_to_float(rec.get("price_earnings_growth_ttm"), 2),
            ps_ttm=_to_float(rec.get("price_sales_current"), 2),
            ev_ebitda_ttm=_to_float(rec.get("enterprise_value_ebitda_ttm"), 2),
            pb_fq=_to_float(rec.get("price_book_fq"), 2),
            price_fcf_ttm=_to_float(rec.get("price_free_cash_flow_ttm"), 2),
            dividend_yield_pct=_to_float(rec.get("dividends_yield_current"), 2),
            revenue_ttm=_to_float(rec.get("total_revenue_ttm")),
            revenue_yoy_ttm_pct=_to_float(rec.get("total_revenue_yoy_growth_ttm"), 2),
            revenue_yoy_fq_pct=_to_float(rec.get("total_revenue_yoy_growth_fq"), 2),
            eps_diluted_ttm=_to_float(rec.get("earnings_per_share_diluted_ttm"), 2),
            eps_yoy_ttm_pct=_to_float(rec.get("earnings_per_share_diluted_yoy_growth_ttm"), 2),
            eps_forecast_next_fq=_to_float(rec.get("earnings_per_share_forecast_next_fq"), 2),
            revenue_forecast_next_fq=_to_float(rec.get("revenue_forecast_next_fq")),
            gross_margin_ttm_pct=_to_float(rec.get("gross_margin_ttm"), 2),
            operating_margin_ttm_pct=_to_float(rec.get("operating_margin_ttm"), 2),
            net_margin_ttm_pct=_to_float(rec.get("net_margin_ttm"), 2),
            roe_pct=_to_float(rec.get("return_on_equity_fq"), 2),
            roic_pct=_to_float(rec.get("return_on_invested_capital_fq"), 2),
            operating_cash_flow_ttm=_to_float(rec.get("cash_f_operating_activities_ttm")),
            capex_ttm=capex_pos,
            free_cash_flow_ttm=_to_float(rec.get("free_cash_flow_ttm")),
            cash_and_st_inv_fq=cash_val,
            total_debt_fq=debt_val,
            net_cash_fq=net_cash,
            debt_to_equity_fq=_to_float(rec.get("debt_to_equity_fq"), 2),
            current_ratio_fq=_to_float(rec.get("current_ratio_fq"), 2),
            price_target_avg=_to_float(rec.get("price_target_average"), 2),
        )
        _apply_live_price_adjustments(snap, price_map.get(sym))
        snapshots.append(snap)
    return snapshots


def _fetch_tradingview_fundamentals(
    clean_syms: Sequence[str],
    latest_prices: Optional[Dict[str, float]] = None,
    timeout: int = 10,
) -> List[FundamentalSnapshot]:
    payload = {
        "filter": [
            {"left": "name", "operation": "in_range", "right": list(clean_syms)},
            {"left": "exchange", "operation": "in_range", "right": ["NASDAQ", "NYSE", "AMEX"]},
        ],
        "options": {"lang": "en"},
        "markets": ["america"],
        "columns": list(_TV_FUNDAMENTAL_COLUMNS),
        "range": [0, max(100, len(clean_syms) * 3)],
    }

    last_exc: Optional[Exception] = None
    for attempt in range(2):
        try:
            req = urllib.request.Request(
                "https://scanner.tradingview.com/america/scan",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": _BROWSER_UA,
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw_json = json.loads(resp.read().decode("utf-8"))
            return parse_tradingview_fundamentals(raw_json, latest_prices=latest_prices)
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                time.sleep(0.35)
    raise RuntimeError(f"TradingView fundamentals error: {last_exc}")


def _extract_sec_instant(
    gaap: Dict[str, Any],
    tags: Sequence[str],
    unit: str = "USD",
) -> Optional[float]:
    """Return the latest 10-K/10-Q balance-sheet instant value across candidate XBRL tags."""
    candidates: List[Tuple[str, str, float]] = []
    for tag in tags:
        node = gaap.get(tag)
        if not isinstance(node, dict):
            continue
        items = (node.get("units") or {}).get(unit) or []
        for it in items:
            if it.get("form") not in ("10-K", "10-Q"):
                continue
            val = _to_float(it.get("val"))
            end = str(it.get("end") or "")
            filed = str(it.get("filed") or "")
            if val is not None and end:
                candidates.append((end, filed, val))
    if not candidates:
        return None
    candidates.sort(key=lambda x: (x[0], x[1]))
    return candidates[-1][2]


def _extract_sec_ttm(
    gaap: Dict[str, Any],
    tags: Sequence[str],
    unit: str = "USD",
) -> Tuple[Optional[float], Optional[float]]:
    """Compute (ttm_value, prior_year_value) from SEC EDGAR duration facts (10-K / 10-Q)."""
    entries: List[Dict[str, Any]] = []
    for tag in tags:
        node = gaap.get(tag)
        if not isinstance(node, dict):
            continue
        items = (node.get("units") or {}).get(unit) or []
        for it in items:
            if it.get("form") not in ("10-K", "10-Q"):
                continue
            start = str(it.get("start") or "")
            end = str(it.get("end") or "")
            val = _to_float(it.get("val"))
            if not start or not end or val is None:
                continue
            try:
                days = (date.fromisoformat(end) - date.fromisoformat(start)).days
            except ValueError:
                continue
            entries.append(
                {
                    "start": start,
                    "end": end,
                    "days": days,
                    "val": val,
                    "filed": str(it.get("filed") or ""),
                    "form": str(it.get("form") or ""),
                }
            )
    if not entries:
        return None, None

    # Deduplicate by (start, end), keeping the latest filed revision
    dedup: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for e in entries:
        key = (e["start"], e["end"])
        prev = dedup.get(key)
        if prev is None or e["filed"] >= prev["filed"]:
            dedup[key] = e

    all_periods = list(dedup.values())
    annuals = sorted(
        [e for e in all_periods if 330 <= e["days"] <= 390],
        key=lambda e: (e["end"], e["filed"]),
    )
    quarters = sorted(
        [e for e in all_periods if 75 <= e["days"] <= 105],
        key=lambda e: (e["end"], e["filed"]),
    )

    # Deduplicate quarters by end date (latest filed wins)
    q_by_end: Dict[str, Dict[str, Any]] = {}
    for q in quarters:
        prev = q_by_end.get(q["end"])
        if prev is None or q["filed"] >= prev["filed"]:
            q_by_end[q["end"]] = q
    uniq_q = sorted(q_by_end.values(), key=lambda e: e["end"])

    ttm: Optional[float] = None
    prior_ttm: Optional[float] = None

    if len(uniq_q) >= 4:
        last4 = uniq_q[-4:]
        span_days = (date.fromisoformat(last4[-1]["end"]) - date.fromisoformat(last4[0]["start"])).days
        if 330 <= span_days <= 390:
            ttm = sum(q["val"] for q in last4)
            if len(uniq_q) >= 8:
                prev4 = uniq_q[-8:-4]
                prev_span = (date.fromisoformat(prev4[-1]["end"]) - date.fromisoformat(prev4[0]["start"])).days
                if 330 <= prev_span <= 390:
                    prior_ttm = sum(q["val"] for q in prev4)

    # Fallback / cross-check via latest 10-K + latest YTD - prior-year YTD
    if ttm is None and annuals:
        latest_fy = annuals[-1]
        prior_fy = annuals[-2] if len(annuals) >= 2 else None
        ytds = sorted(
            [e for e in all_periods if e["end"] > latest_fy["end"] and 75 <= e["days"] <= 300],
            key=lambda e: (e["end"], e["days"]),
        )
        if ytds:
            cur_ytd = ytds[-1]
            # Find matching prior-year YTD (~365d earlier with similar duration)
            cur_end_dt = date.fromisoformat(cur_ytd["end"])
            matching_prev = [
                e
                for e in all_periods
                if abs(e["days"] - cur_ytd["days"]) <= 15
                and 350 <= (cur_end_dt - date.fromisoformat(e["end"])).days <= 380
            ]
            if matching_prev:
                matching_prev.sort(key=lambda e: e["filed"])
                ttm = latest_fy["val"] + cur_ytd["val"] - matching_prev[-1]["val"]
                prior_ttm = latest_fy["val"]
        if ttm is None:
            ttm = latest_fy["val"]
            prior_ttm = prior_fy["val"] if prior_fy else None

    return ttm, prior_ttm


def parse_sec_companyfacts(
    symbol: str,
    raw_json: Dict[str, Any],
    latest_price: Optional[float] = None,
) -> FundamentalSnapshot:
    """Parse SEC EDGAR companyfacts JSON into a FundamentalSnapshot."""
    sym = symbol.strip().upper()
    gaap = (raw_json.get("facts") or {}).get("us-gaap") or {}
    dei = (raw_json.get("facts") or {}).get("dei") or {}
    entity_name = str(raw_json.get("entityName") or "").strip()

    rev_ttm, rev_prior = _extract_sec_ttm(
        gaap,
        [
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "Revenues",
            "SalesRevenueNet",
        ],
    )
    gp_ttm, _ = _extract_sec_ttm(gaap, ["GrossProfit"])
    opinc_ttm, _ = _extract_sec_ttm(gaap, ["OperatingIncomeLoss"])
    netinc_ttm, _ = _extract_sec_ttm(gaap, ["NetIncomeLoss"])
    eps_ttm, eps_prior = _extract_sec_ttm(gaap, ["EarningsPerShareDiluted"], unit="USD/shares")
    ocf_ttm, _ = _extract_sec_ttm(gaap, ["NetCashProvidedByUsedInOperatingActivities"])
    capex_raw, _ = _extract_sec_ttm(
        gaap,
        [
            "PaymentsToAcquirePropertyPlantAndEquipment",
            "CapitalExpendituresIncurredButNotYetPaid",
        ],
    )
    capex_ttm = abs(capex_raw) if capex_raw is not None else None
    fcf_ttm = (ocf_ttm - capex_ttm) if (ocf_ttm is not None and capex_ttm is not None) else None

    cash_val = _extract_sec_instant(
        gaap,
        [
            "CashCashEquivalentsAndShortTermInvestments",
            "CashAndCashEquivalentsAtCarryingValue",
        ],
    )
    lt_debt = _extract_sec_instant(gaap, ["LongTermDebtNoncurrent", "LongTermDebt"])
    st_debt = _extract_sec_instant(gaap, ["LongTermDebtCurrent", "ShortTermBorrowings", "DebtCurrent"])
    total_debt: Optional[float] = None
    if lt_debt is not None or st_debt is not None:
        total_debt = (lt_debt or 0.0) + (st_debt or 0.0)
    net_cash = (cash_val - total_debt) if (cash_val is not None and total_debt is not None) else None

    equity_val = _extract_sec_instant(gaap, ["StockholdersEquity"])
    curr_assets = _extract_sec_instant(gaap, ["AssetsCurrent"])
    curr_liab = _extract_sec_instant(gaap, ["LiabilitiesCurrent"])
    shares = _extract_sec_instant(dei, ["EntityCommonStockSharesOutstanding"], unit="shares")
    if shares is None:
        shares = _extract_sec_instant(gaap, ["CommonStockSharesOutstanding"], unit="shares")

    rev_yoy = (
        round(((rev_ttm - rev_prior) / abs(rev_prior)) * 100.0, 2)
        if (rev_ttm is not None and rev_prior is not None and abs(rev_prior) > 0)
        else None
    )
    eps_yoy = (
        round(((eps_ttm - eps_prior) / abs(eps_prior)) * 100.0, 2)
        if (eps_ttm is not None and eps_prior is not None and abs(eps_prior) > 0)
        else None
    )
    gross_m = round((gp_ttm / rev_ttm) * 100.0, 2) if (gp_ttm is not None and rev_ttm and rev_ttm > 0) else None
    op_m = round((opinc_ttm / rev_ttm) * 100.0, 2) if (opinc_ttm is not None and rev_ttm and rev_ttm > 0) else None
    net_m = round((netinc_ttm / rev_ttm) * 100.0, 2) if (netinc_ttm is not None and rev_ttm and rev_ttm > 0) else None
    roe = (
        round((netinc_ttm / equity_val) * 100.0, 2)
        if (netinc_ttm is not None and equity_val is not None and equity_val > 0)
        else None
    )
    d2e = (
        round(total_debt / equity_val, 2)
        if (total_debt is not None and equity_val is not None and equity_val > 0)
        else None
    )
    curr_ratio = (
        round(curr_assets / curr_liab, 2)
        if (curr_assets is not None and curr_liab is not None and curr_liab > 0)
        else None
    )

    mcap = (latest_price * shares) if (latest_price and latest_price > 0 and shares and shares > 0) else None
    pe = round(latest_price / eps_ttm, 2) if (latest_price and latest_price > 0 and eps_ttm and eps_ttm > 0) else None
    ps = round(mcap / rev_ttm, 2) if (mcap and rev_ttm and rev_ttm > 0) else None
    pb = round(mcap / equity_val, 2) if (mcap and equity_val and equity_val > 0) else None
    pfcf = round(mcap / fcf_ttm, 2) if (mcap and fcf_ttm and fcf_ttm > 0) else None

    return FundamentalSnapshot(
        symbol=sym,
        name=entity_name,
        source="sec-edgar",
        as_of_price=round(float(latest_price), 2) if (latest_price and latest_price > 0) else None,
        market_cap=mcap,
        pe_ttm=pe,
        ps_ttm=ps,
        pb_fq=pb,
        price_fcf_ttm=pfcf,
        revenue_ttm=rev_ttm,
        revenue_yoy_ttm_pct=rev_yoy,
        eps_diluted_ttm=round(eps_ttm, 2) if eps_ttm is not None else None,
        eps_yoy_ttm_pct=eps_yoy,
        gross_margin_ttm_pct=gross_m,
        operating_margin_ttm_pct=op_m,
        net_margin_ttm_pct=net_m,
        roe_pct=roe,
        operating_cash_flow_ttm=ocf_ttm,
        capex_ttm=capex_ttm,
        free_cash_flow_ttm=fcf_ttm,
        cash_and_st_inv_fq=cash_val,
        total_debt_fq=total_debt,
        net_cash_fq=net_cash,
        debt_to_equity_fq=d2e,
        current_ratio_fq=curr_ratio,
    )


def _lookup_sec_ciks(timeout: int = 10) -> Dict[str, str]:
    if _SEC_CIK_CACHE:
        return _SEC_CIK_CACHE
    req = urllib.request.Request(
        "https://www.sec.gov/files/company_tickers.json",
        headers={"User-Agent": _SEC_UA, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    for item in (data or {}).values():
        ticker = str(item.get("ticker") or "").strip().upper()
        cik_raw = item.get("cik_str")
        if ticker and cik_raw is not None:
            _SEC_CIK_CACHE[ticker] = f"{int(cik_raw):010d}"
    return _SEC_CIK_CACHE


def fetch_sec_edgar_fundamentals(
    symbols: Sequence[str],
    latest_prices: Optional[Dict[str, float]] = None,
    timeout: int = 10,
) -> Tuple[List[FundamentalSnapshot], Optional[str]]:
    """Fetch SEC EDGAR XBRL fundamentals for a small set of US equities."""
    clean_syms = _normalize_equity_symbols(symbols)
    if not clean_syms:
        return [], None
    price_map = {k.upper(): float(v) for k, v in (latest_prices or {}).items() if v is not None}

    try:
        cik_map = _lookup_sec_ciks(timeout=timeout)
    except Exception as exc:
        return [], f"SEC EDGAR ticker map unavailable: {exc}"

    snapshots: List[FundamentalSnapshot] = []
    errors: List[str] = []
    for sym in clean_syms:
        cik = cik_map.get(sym)
        if not cik:
            errors.append(f"{sym}: CIK not found")
            continue
        try:
            req = urllib.request.Request(
                f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
                headers={"User-Agent": _SEC_UA, "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw_json = json.loads(resp.read().decode("utf-8"))
            snapshots.append(parse_sec_companyfacts(sym, raw_json, latest_price=price_map.get(sym)))
        except Exception as exc:
            errors.append(f"{sym}: {exc}")

    warn = f"SEC EDGAR partial error: {'; '.join(errors)}" if errors else None
    return snapshots, warn


def fetch_fundamentals(
    symbols: Sequence[str],
    latest_prices: Optional[Dict[str, float]] = None,
    timeout: int = 10,
    cache_path: Optional[Path] = None,
) -> Tuple[List[FundamentalSnapshot], Optional[str]]:
    """Fetch fundamentals via TradingView batch API, with SEC EDGAR (small queries) & local cache fallback."""
    clean_syms = _normalize_equity_symbols(symbols)
    if not clean_syms:
        return [], None

    price_map = {k.upper(): float(v) for k, v in (latest_prices or {}).items() if v is not None}
    warnings: List[str] = []
    by_sym: Dict[str, FundamentalSnapshot] = {}

    try:
        tv_snaps = _fetch_tradingview_fundamentals(clean_syms, latest_prices=price_map, timeout=timeout)
        for snap in tv_snaps:
            by_sym[snap.symbol] = snap
        _save_cache(cache_path, tv_snaps)
    except Exception as tv_exc:
        warnings.append(str(tv_exc))
        # For targeted queries (e.g., `trader.py fundamentals GOOG AMZN`), try SEC EDGAR fallback
        if len(clean_syms) <= 5:
            sec_snaps, sec_warn = fetch_sec_edgar_fundamentals(
                clean_syms,
                latest_prices=price_map,
                timeout=timeout,
            )
            for snap in sec_snaps:
                by_sym[snap.symbol] = snap
            if sec_snaps:
                warnings.append("Using SEC EDGAR XBRL fallback")
            elif sec_warn:
                warnings.append(sec_warn)

    missing = [s for s in clean_syms if s not in by_sym]
    if missing and cache_path is not None:
        cached_map, cached_ts = _load_cache(cache_path)
        restored = 0
        for sym in missing:
            snap = cached_map.get(sym)
            if snap is not None:
                if "(cached)" not in snap.source:
                    snap.source = f"{snap.source}(cached)"
                _apply_live_price_adjustments(snap, price_map.get(sym))
                by_sym[sym] = snap
                restored += 1
        if restored > 0:
            ts_tag = cached_ts[:16].replace("T", " ") if cached_ts else "unknown"
            warnings.append(f"Loaded {restored} cached fundamental snapshot(s) from {ts_tag} UTC")

    ordered = [by_sym[s] for s in clean_syms if s in by_sym]
    warn_str = "; ".join(warnings) if warnings else None
    return ordered, warn_str


def build_local_mock_fundamentals(
    equity_symbols: Sequence[str],
    latest_prices: Optional[Dict[str, float]] = None,
) -> List[FundamentalSnapshot]:
    """Deterministic offline fundamentals for LocalDrillBroker runs and unit tests."""
    clean_syms = _normalize_equity_symbols(equity_symbols)
    price_map = {k.upper(): float(v) for k, v in (latest_prices or {}).items() if v is not None}

    presets: Dict[str, Dict[str, Any]] = {
        "AAPL": dict(name="Apple Inc.", sector="Electronic Technology", market_cap=3.45e12, pe=31.2, peg=2.4, ps=8.6, ev_ebitda=24.1, rev=401e9, rev_g=6.8, op_m=31.5, gm=46.2, nm=25.4, roe=145.0, ocf=118e9, capex=10e9, fcf=108e9, cash=65e9, debt=101e9, d2e=1.52, pt=255.0),
        "MSFT": dict(name="Microsoft Corp.", sector="Technology Services", market_cap=3.15e12, pe=30.5, peg=1.9, ps=12.1, ev_ebitda=21.8, rev=262e9, rev_g=15.4, op_m=44.6, gm=69.5, nm=35.8, roe=35.2, ocf=122e9, capex=52e9, fcf=70e9, cash=78e9, debt=64e9, d2e=0.28, pt=510.0),
        "NVDA": dict(name="NVIDIA Corp.", sector="Electronic Technology", market_cap=3.20e12, pe=28.4, peg=0.65, ps=18.5, ev_ebitda=23.0, rev=172e9, rev_g=78.5, op_m=63.2, gm=74.8, nm=55.1, roe=110.0, ocf=85e9, capex=4.5e9, fcf=80.5e9, cash=44e9, debt=10e9, d2e=0.14, pt=195.0),
        "AMZN": dict(name="Amazon.com Inc.", sector="Retail Trade", market_cap=2.40e12, pe=32.5, peg=1.1, ps=3.6, ev_ebitda=17.5, rev=655e9, rev_g=11.8, op_m=10.9, gm=48.8, nm=9.4, roe=24.1, ocf=115e9, capex=85e9, fcf=30e9, cash=90e9, debt=132e9, d2e=0.52, pt=265.0),
        "GOOG": dict(name="Alphabet Inc.", sector="Technology Services", market_cap=2.35e12, pe=20.4, peg=0.95, ps=6.5, ev_ebitda=15.8, rev=362e9, rev_g=15.2, op_m=32.8, gm=58.4, nm=28.5, roe=33.0, ocf=125e9, capex=58e9, fcf=67e9, cash=110e9, debt=29e9, d2e=0.11, pt=245.0),
        "GOOGL": dict(name="Alphabet Inc.", sector="Technology Services", market_cap=2.35e12, pe=20.4, peg=0.95, ps=6.5, ev_ebitda=15.8, rev=362e9, rev_g=15.2, op_m=32.8, gm=58.4, nm=28.5, roe=33.0, ocf=125e9, capex=58e9, fcf=67e9, cash=110e9, debt=29e9, d2e=0.11, pt=245.0),
        "META": dict(name="Meta Platforms Inc.", sector="Technology Services", market_cap=1.55e12, pe=24.8, peg=1.05, ps=9.4, ev_ebitda=16.2, rev=165e9, rev_g=21.0, op_m=41.5, gm=81.2, nm=35.2, roe=36.5, ocf=88e9, capex=38e9, fcf=50e9, cash=70e9, debt=38e9, d2e=0.22, pt=680.0),
        "TSLA": dict(name="Tesla Inc.", sector="Consumer Durables", market_cap=1.15e12, pe=72.0, peg=3.2, ps=11.5, ev_ebitda=52.0, rev=99e9, rev_g=4.5, op_m=8.2, gm=18.1, nm=12.0, roe=18.5, ocf=15e9, capex=11e9, fcf=4e9, cash=34e9, debt=13e9, d2e=0.18, pt=390.0),
    }

    snapshots: List[FundamentalSnapshot] = []
    for idx, sym in enumerate(clean_syms):
        p = presets.get(sym)
        live_px = price_map.get(sym)
        if p:
            snap = FundamentalSnapshot(
                symbol=sym,
                name=p["name"],
                sector=p["sector"],
                source="local-sim",
                as_of_price=round(live_px, 2) if live_px else None,
                market_cap=p["market_cap"],
                pe_ttm=p["pe"],
                peg_ttm=p["peg"],
                ps_ttm=p["ps"],
                ev_ebitda_ttm=p["ev_ebitda"],
                revenue_ttm=p["rev"],
                revenue_yoy_ttm_pct=p["rev_g"],
                gross_margin_ttm_pct=p["gm"],
                operating_margin_ttm_pct=p["op_m"],
                net_margin_ttm_pct=p["nm"],
                roe_pct=p["roe"],
                operating_cash_flow_ttm=p["ocf"],
                capex_ttm=p["capex"],
                free_cash_flow_ttm=p["fcf"],
                cash_and_st_inv_fq=p["cash"],
                total_debt_fq=p["debt"],
                net_cash_fq=p["cash"] - p["debt"],
                debt_to_equity_fq=p["d2e"],
                price_target_avg=p["pt"],
            )
        else:
            base_rev = (20.0 + (idx % 7) * 15.0) * 1e9
            snap = FundamentalSnapshot(
                symbol=sym,
                name=f"{sym} Holdings Inc.",
                sector="Technology",
                source="local-sim",
                as_of_price=round(live_px, 2) if live_px else 100.0,
                market_cap=base_rev * 4.5,
                pe_ttm=round(18.0 + (idx % 9) * 2.5, 2),
                ps_ttm=4.5,
                ev_ebitda_ttm=14.2,
                revenue_ttm=base_rev,
                revenue_yoy_ttm_pct=round(8.0 + (idx % 5) * 3.0, 2),
                gross_margin_ttm_pct=52.0,
                operating_margin_ttm_pct=21.5,
                net_margin_ttm_pct=16.8,
                roe_pct=22.0,
                operating_cash_flow_ttm=base_rev * 0.24,
                capex_ttm=base_rev * 0.06,
                free_cash_flow_ttm=base_rev * 0.18,
                cash_and_st_inv_fq=base_rev * 0.35,
                total_debt_fq=base_rev * 0.25,
                net_cash_fq=base_rev * 0.10,
                debt_to_equity_fq=0.35,
                price_target_avg=round((live_px or 100.0) * 1.15, 2),
            )
        _apply_live_price_adjustments(snap, live_px)
        snapshots.append(snap)
    return snapshots


def _fmt_num(val: Optional[float], suffix: str = "", signed: bool = False, ndigits: int = 1) -> str:
    if val is None:
        return "n/a"
    spec = f"+.{ndigits}f" if signed else f".{ndigits}f"
    return f"{float(val):{spec}}{suffix}"


def _fmt_multiple(val: Optional[float]) -> str:
    if val is None:
        return "n/a"
    v = float(val)
    if v > 999.9:
        return ">999x"
    if v < -999.9:
        return "<-999x"
    return f"{v:.1f}x"


def _fmt_usd_compact(val: Optional[float], signed: bool = False) -> str:
    if val is None:
        return "n/a"
    raw = format_large_usd(abs(val))
    if val < 0:
        return f"-{raw}"
    if signed and val > 0:
        return f"+{raw}"
    return raw


def format_fundamentals_table(
    snapshots: Sequence[FundamentalSnapshot],
    held_symbols: Optional[Sequence[str]] = None,
) -> List[str]:
    """Format a compact horizontal fundamentals table suitable for brief and watchlist scans."""
    held_set = {s.strip().upper() for s in (held_symbols or []) if s.strip()}
    lines = [
        "  Symbol      MCap     P/E   EV/EB    RevTTM  RevYoY   OpMgn    ROE%    FCF_TTM    NetCash   PT_Up"
    ]
    for f in snapshots:
        sym_label = f"{f.symbol}{'*' if f.symbol in held_set else ''}"
        lines.append(
            f"  {sym_label:<7} "
            f"{_fmt_usd_compact(f.market_cap):>8} "
            f"{_fmt_multiple(f.pe_ttm):>7} "
            f"{_fmt_multiple(f.ev_ebitda_ttm):>7} "
            f"{_fmt_usd_compact(f.revenue_ttm):>9} "
            f"{_fmt_num(f.revenue_yoy_ttm_pct, '%', signed=True):>7} "
            f"{_fmt_num(f.operating_margin_ttm_pct, '%'):>7} "
            f"{_fmt_num(f.roe_pct, '%'):>7} "
            f"{_fmt_usd_compact(f.free_cash_flow_ttm, signed=True):>10} "
            f"{_fmt_usd_compact(f.net_cash_fq, signed=True):>10} "
            f"{_fmt_num(f.price_target_upside_pct, '%', signed=True):>7}"
        )
    if held_set:
        lines.append("  (* = held position/underlying)")
    return lines


def format_fundamentals_detail(snapshots: Sequence[FundamentalSnapshot]) -> List[str]:
    """Format detailed multi-section fundamental cards (and side-by-side table if multiple symbols)."""
    lines: List[str] = []
    if len(snapshots) > 1:
        lines.append("--- Side-by-Side Comparison ---")
        lines.extend(format_fundamentals_table(snapshots))
        lines.append("")

    for f in snapshots:
        title = f"{f.symbol} — {f.name}" if f.name else f.symbol
        meta = " / ".join(x for x in (f.sector, f.industry) if x)
        meta_str = f" [{meta}]" if meta else ""
        lines.append(f"=== {title}{meta_str} (source={f.source}) ===")
        px_str = f"${f.as_of_price:,.2f}" if f.as_of_price is not None else "n/a"
        pt_str = (
            f"${f.price_target_avg:,.2f} ({_fmt_num(f.price_target_upside_pct, '%', signed=True)})"
            if f.price_target_avg is not None
            else "n/a"
        )
        lines.append(
            f"  Valuation     : Price={px_str} | MCap={_fmt_usd_compact(f.market_cap)} | "
            f"EV={_fmt_usd_compact(f.enterprise_value)} | P/E={_fmt_num(f.pe_ttm, 'x', ndigits=2)} | "
            f"PEG={_fmt_num(f.peg_ttm, '', ndigits=2)} | P/S={_fmt_num(f.ps_ttm, 'x', ndigits=2)} | "
            f"EV/EBITDA={_fmt_num(f.ev_ebitda_ttm, 'x', ndigits=2)} | P/B={_fmt_num(f.pb_fq, 'x', ndigits=2)}"
        )
        lines.append(
            f"  Growth        : Rev(TTM)={_fmt_usd_compact(f.revenue_ttm)} "
            f"(YoY {_fmt_num(f.revenue_yoy_ttm_pct, '%', signed=True)}, FQ YoY {_fmt_num(f.revenue_yoy_fq_pct, '%', signed=True)}) | "
            f"EPS(TTM)={f'${f.eps_diluted_ttm:.2f}' if f.eps_diluted_ttm is not None else 'n/a'} "
            f"(YoY {_fmt_num(f.eps_yoy_ttm_pct, '%', signed=True)})"
        )
        lines.append(
            f"  Profitability : GrossMgn={_fmt_num(f.gross_margin_ttm_pct, '%')} | "
            f"OpMgn={_fmt_num(f.operating_margin_ttm_pct, '%')} | "
            f"NetMgn={_fmt_num(f.net_margin_ttm_pct, '%')} | "
            f"ROE={_fmt_num(f.roe_pct, '%')} | ROIC={_fmt_num(f.roic_pct, '%')}"
        )
        lines.append(
            f"  Cash Flow     : OCF(TTM)={_fmt_usd_compact(f.operating_cash_flow_ttm, signed=True)} | "
            f"CapEx(TTM)={_fmt_usd_compact(f.capex_ttm)} | "
            f"FCF(TTM)={_fmt_usd_compact(f.free_cash_flow_ttm, signed=True)} | "
            f"P/FCF={_fmt_num(f.price_fcf_ttm, 'x')}"
        )
        lines.append(
            f"  Balance Sheet : Cash&ST={_fmt_usd_compact(f.cash_and_st_inv_fq)} | "
            f"Debt={_fmt_usd_compact(f.total_debt_fq)} | "
            f"NetCash={_fmt_usd_compact(f.net_cash_fq, signed=True)} | "
            f"Debt/Eq={_fmt_num(f.debt_to_equity_fq, 'x', ndigits=2)} | "
            f"CurrRatio={_fmt_num(f.current_ratio_fq, 'x', ndigits=2)}"
        )
        lines.append(
            f"  Consensus     : Street PT={pt_str} | "
            f"NextQ EPS Est={f'${f.eps_forecast_next_fq:.2f}' if f.eps_forecast_next_fq is not None else 'n/a'} | "
            f"NextQ Rev Est={_fmt_usd_compact(f.revenue_forecast_next_fq)} | "
            f"DivYield={_fmt_num(f.dividend_yield_pct, '%', ndigits=2)}"
        )
        lines.append("")
    return lines

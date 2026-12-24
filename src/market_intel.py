"""External & offline market intelligence: benchmarks, calendars, and multi-source news."""

from __future__ import annotations

import concurrent.futures
import email.utils
import html
import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from src.models import EarningsEvent, MacroEvent, NewsItem

_CALENDAR_CACHE_LOCK = threading.Lock()

ET_ZONE = ZoneInfo("America/New_York")

BENCHMARK_LABELS: Dict[str, str] = {
    "SPY": "S&P 500",
    "QQQ": "Nasdaq 100",
    "DIA": "Dow 30",
    "IWM": "Russell 2000",
    "SMH": "Semis",
    "XLK": "Tech",
    "XLV": "Healthcare",
    "XLF": "Financials",
    "TLT": "20Y Treasury",
    "GLD": "Gold",
    "VIXY": "Volatility",
}

COMPANY_QUERY_NAMES: Dict[str, str] = {
    "MU": "Micron",
    "ARM": "Arm Holdings",
    "ANT": "Anthropic",
    "UNH": "UnitedHealth",
    "ORCL": "Oracle",
    "AVGO": "Broadcom",
    "LLY": "Eli Lilly",
    "NVO": "Novo Nordisk",
    "SMCI": "Super Micro",
    "CRWV": "CoreWeave",
    "SPCX": "SpaceX",
    "CRCL": "Circle",
    "WMT": "Walmart",
    "DELL": "Dell",
    "QCOM": "Qualcomm",
    "INTC": "Intel",
    "ADBE": "Adobe",
    "SONY": "Sony",
    "AMZN": "Amazon",
    "GOOG": "Alphabet Google",
    "GOOGL": "Alphabet Google",
    "MSFT": "Microsoft",
    "AAPL": "Apple",
    "TSLA": "Tesla",
    "NVDA": "Nvidia",
    "AMD": "AMD",
    "MSTR": "Strategy MicroStrategy",
    "IBM": "IBM",
}

# Official Federal Reserve FOMC scheduled meeting decision dates (YYYY-MM-DD, has_sep_dot_plot)
FALLBACK_FOMC_DECISIONS: List[Tuple[str, bool]] = [
    ("2026-01-28", False),
    ("2026-03-18", True),
    ("2026-04-29", False),
    ("2026-06-17", True),
    ("2026-07-29", False),
    ("2026-09-16", True),
    ("2026-10-28", False),
    ("2026-12-09", True),
    ("2027-01-27", False),
    ("2027-03-17", True),
    ("2027-04-28", False),
    ("2027-06-09", True),
    ("2027-07-28", False),
    ("2027-09-15", True),
    ("2027-10-27", False),
    ("2027-11-17", True),
]

ETF_NOISE_TICKERS = {
    "SPY",
    "QQQ",
    "DIA",
    "IWM",
    "SMH",
    "XLK",
    "XLV",
    "XLF",
    "TLT",
    "GLD",
    "VIXY",
    "XLE",
    "XLI",
    "XLY",
    "XLP",
    "XLU",
    "ARKK",
}

_MONTH_MAP: Dict[str, int] = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}

_NOISE_MACRO_KEYWORDS = (
    "usda ",
    "pork",
    "beef",
    "grain",
    "bill auction",
    "note auction",
    "bond auction",
    "tips auction",
    "frn auction",
    "baker hughes",
    "mba ",
    "redbook",
    "api crude",
    "api weekly",
    "eia ",
    "natural gas storage",
    "payroll benchmark",
    "cpi-w",
    "cpi seasonally",
    "cpi index",
    "cleveland fed",
    "machinery manufacturing",
    "ex food energy and trade",
    "4-week average",
    "continuing jobless",
    "truck sales",
    "interest rate projection",
    "interest rate on reserve",
    "fed balance sheet",
    "tic ",
    "current account",
    "wholesale inventories",
    "business inventories",
    "export prices",
    "import prices",
    "pending home sales",
    "pce prices ex food, energy & housing",
    "pce services prices",
)

_BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def clean_text(raw: str) -> str:
    """Decode HTML entities, strip tags, and collapse redundant whitespace."""
    if not raw:
        return ""
    unescaped = html.unescape(str(raw))
    no_tags = re.sub(r"<[^>]+>", " ", unescaped)
    return re.sub(r"\s+", " ", no_tags).strip()


def smart_truncate(text: str, max_len: int) -> str:
    """Truncate text without chopping mid-word or mid-number."""
    cleaned = clean_text(text)
    if max_len <= 0 or len(cleaned) <= max_len:
        return cleaned
    if max_len <= 4:
        return cleaned[:max_len]

    candidate = cleaned[:max_len]
    min_sent_idx = int(max_len * 0.55)
    best_end = -1
    for sep in (". ", "; ", "。"):
        idx = candidate.rfind(sep)
        if idx >= min_sent_idx:
            pos = idx + 1 if sep in (". ", "。") else idx
            if pos > best_end:
                best_end = pos

    if best_end > 0:
        piece = candidate[:best_end].rstrip()
        if piece.endswith((".", "。")):
            return piece
        return (piece + "...") if len(piece) + 3 <= max_len else piece[: max_len - 3].rstrip() + "..."

    budget = max_len - 3
    sub = cleaned[: budget + 1]
    ws_idx = sub.rfind(" ")
    if ws_idx >= int(budget * 0.4):
        return sub[:ws_idx].rstrip() + "..."
    return cleaned[:budget].rstrip() + "..."


def format_large_usd(val: Optional[float]) -> str:
    """Format large dollar amounts concisely (e.g. $62.28B, $128.96M)."""
    if val is None:
        return ""
    abs_v = abs(val)
    if abs_v >= 1e12:
        return f"${val / 1e12:.2f}T"
    if abs_v >= 1e9:
        return f"${val / 1e9:.2f}B"
    if abs_v >= 1e6:
        return f"${val / 1e6:.2f}M"
    if abs_v >= 1e3:
        return f"${val / 1e3:.1f}K"
    return f"${val:,.0f}"


def resolve_et_date(clock_timestamp: str) -> date:
    """Convert an ISO timestamp (or YYYY-MM-DD) to an America/New_York date."""
    raw = (clock_timestamp or "").strip()
    if raw:
        try:
            if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
                return date.fromisoformat(raw)
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(ET_ZONE).date()
        except Exception:
            pass
    return datetime.now(ET_ZONE).date()


def _norm_headline_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def _load_calendar_cache(cache_path: Optional[Path]) -> Dict[str, Any]:
    if cache_path is None or not cache_path.exists():
        return {}
    try:
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _save_calendar_cache(
    cache_path: Optional[Path],
    earnings: Optional[Sequence[EarningsEvent]] = None,
    macro: Optional[Sequence[MacroEvent]] = None,
) -> None:
    if cache_path is None:
        return
    if earnings is None and macro is None:
        return
    with _CALENDAR_CACHE_LOCK:
        try:
            payload = _load_calendar_cache(cache_path)
            now_iso = datetime.now(timezone.utc).isoformat()
            payload["updated_at_utc"] = now_iso
            if earnings is not None:
                # Merge by symbol while preserving fresher dates
                merged_earn: Dict[str, Dict[str, Any]] = {}
                for raw in payload.get("earnings") or []:
                    if isinstance(raw, dict) and raw.get("symbol"):
                        merged_earn[str(raw["symbol"]).upper()] = raw
                for ev in earnings:
                    rec = ev.to_dict()
                    rec["is_held"] = False
                    if "(cached)" in str(rec.get("source", "")):
                        rec["source"] = str(rec["source"]).replace("(cached)", "")
                    merged_earn[ev.symbol.upper()] = rec
                payload["earnings"] = sorted(
                    merged_earn.values(),
                    key=lambda r: (str(r.get("date", "")), str(r.get("symbol", ""))),
                )
                payload["earnings_updated_at_utc"] = now_iso
            if macro is not None:
                clean_macro: List[Dict[str, Any]] = []
                for ev in macro:
                    rec = ev.to_dict()
                    if "(cached)" in str(rec.get("source", "")):
                        rec["source"] = str(rec["source"]).replace("(cached)", "")
                    clean_macro.append(rec)
                clean_macro.sort(
                    key=lambda r: (
                        str(r.get("date", "")),
                        str(r.get("time_et", "")),
                        0 if r.get("impact") == "HIGH" else 1,
                        str(r.get("title", "")),
                    )
                )
                payload["macro"] = clean_macro
                payload["macro_updated_at_utc"] = now_iso
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = cache_path.with_suffix(cache_path.suffix + ".tmp")
            tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp_path.replace(cache_path)
        except Exception:
            pass


def fetch_upcoming_earnings(
    symbols: Sequence[str],
    as_of_date: date,
    days: int = 7,
    held_symbols: Optional[Sequence[str]] = None,
    timeout: int = 10,
    cache_path: Optional[Path] = None,
) -> Tuple[List[EarningsEvent], List[EarningsEvent], Optional[str]]:
    """Fetch upcoming earnings dates via TradingView Scanner API, with local/repo cache fallback."""
    held_set = {s.strip().upper() for s in (held_symbols or []) if s.strip()}
    clean_syms = sorted(
        {
            s.strip().upper()
            for s in symbols
            if s.strip() and s.strip().upper() not in ETF_NOISE_TICKERS
        }
    )
    if not clean_syms:
        return [], [], None

    payload = {
        "filter": [
            {"left": "name", "operation": "in_range", "right": clean_syms},
            {"left": "exchange", "operation": "in_range", "right": ["NASDAQ", "NYSE", "AMEX"]},
        ],
        "options": {"lang": "en"},
        "markets": ["america"],
        "columns": [
            "name",
            "exchange",
            "type",
            "earnings_release_next_date",
            "earnings_release_next_trading_date_fq",
            "earnings_per_share_forecast_next_fq",
            "revenue_forecast_next_fq",
        ],
        "sort": {"sortBy": "earnings_release_next_date", "sortOrder": "asc"},
        "range": [0, max(100, len(clean_syms) * 3)],
    }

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
    except Exception as exc:
        if cache_path is not None:
            cached = _load_calendar_cache(cache_path)
            raw_items = cached.get("earnings") or []
            ts = str(cached.get("earnings_updated_at_utc") or cached.get("updated_at_utc") or "")
            sym_set = set(clean_syms)
            within_c: List[EarningsEvent] = []
            beyond_c: List[EarningsEvent] = []
            for rec in raw_items:
                if not isinstance(rec, dict):
                    continue
                ev = EarningsEvent.from_dict(rec)
                if not ev.symbol or ev.symbol not in sym_set or not ev.date:
                    continue
                try:
                    ev_date = date.fromisoformat(ev.date)
                except ValueError:
                    continue
                days_until = (ev_date - as_of_date).days
                if days_until < 0:
                    continue
                ev.days_until = days_until
                ev.is_held = ev.symbol in held_set
                if "(cached)" not in ev.source:
                    ev.source = f"{ev.source}(cached)"
                if days_until <= days:
                    within_c.append(ev)
                else:
                    beyond_c.append(ev)
            within_c.sort(key=lambda e: (e.date, e.symbol))
            beyond_c.sort(key=lambda e: (e.date, e.symbol))
            total_restored = len(within_c) + len(beyond_c)
            if total_restored > 0:
                ts_tag = ts[:16].replace("T", " ") if ts else "unknown"
                warn = (
                    f"Earnings calendar live fetch unavailable ({exc}); "
                    f"loaded {total_restored} cached event(s) from {ts_tag} UTC"
                )
                return within_c, beyond_c[:5], warn
        return [], [], f"Earnings calendar unavailable: {exc}"

    best_rows: Dict[str, Tuple[Tuple[int, int], List[Any]]] = {}
    for row in raw_json.get("data") or []:
        cols = row.get("d") or []
        if len(cols) < 7:
            continue
        sym = str(cols[0] or "").strip().upper()
        sec_type = str(cols[2] or "").strip().lower()
        if not sym or sec_type == "fund":
            continue
        nxt_epoch = cols[3]
        nxt_td_epoch = cols[4]
        if nxt_epoch is None and nxt_td_epoch is None:
            continue
        rank = (0 if sec_type in ("stock", "dr") else 1, 0 if nxt_epoch is not None else 1)
        prev = best_rows.get(sym)
        if prev is None or rank < prev[0]:
            best_rows[sym] = (rank, cols)

    within_window: List[EarningsEvent] = []
    beyond_window: List[EarningsEvent] = []
    all_upcoming: List[EarningsEvent] = []
    for sym, (_, cols) in best_rows.items():
        nxt_epoch = cols[3]
        nxt_td_epoch = cols[4]
        eps_fcst = float(cols[5]) if cols[5] is not None else None
        rev_fcst = float(cols[6]) if cols[6] is not None else None

        session = "TBD"
        ev_date: Optional[date] = None
        if nxt_epoch is not None:
            dt_utc = datetime.fromtimestamp(float(nxt_epoch), tz=timezone.utc)
            dt_et = dt_utc.astimezone(ET_ZONE)
            ev_date = dt_et.date()
            if (dt_utc.hour, dt_utc.minute) == (12, 0):
                session = "TBD"
            elif (dt_et.hour, dt_et.minute) < (9, 30):
                session = "BMO"
            elif dt_et.hour >= 16:
                session = "AMC"
            else:
                session = "INTRADAY"
        elif nxt_td_epoch is not None:
            ev_date = datetime.fromtimestamp(float(nxt_td_epoch), tz=timezone.utc).date()

        if ev_date is None:
            continue

        days_until = (ev_date - as_of_date).days
        if days_until < 0:
            continue

        ev = EarningsEvent(
            symbol=sym,
            date=ev_date.isoformat(),
            session=session,
            days_until=days_until,
            eps_forecast=round(eps_fcst, 2) if eps_fcst is not None else None,
            revenue_forecast=rev_fcst,
            is_held=sym in held_set,
            source="tradingview",
        )
        all_upcoming.append(ev)
        if days_until <= days:
            within_window.append(ev)
        else:
            beyond_window.append(ev)

    if all_upcoming and cache_path is not None:
        _save_calendar_cache(cache_path, earnings=all_upcoming)

    within_window.sort(key=lambda e: (e.date, e.symbol))
    beyond_window.sort(key=lambda e: (e.date, e.symbol))
    return within_window, beyond_window[:5], None


def parse_fomc_calendar_html(html_text: str) -> List[Tuple[str, bool]]:
    """Parse FOMC decision dates and SEP/dot-plot indicators from federalreserve.gov HTML."""
    headers = list(re.finditer(r"(\d{4})\s+FOMC\s+Meetings", html_text))
    if not headers:
        return []

    parsed: List[Tuple[str, bool]] = []
    seen = set()
    pair_re = re.compile(
        r'fomc-meeting__month[^>]*>(.*?)</div>.*?fomc-meeting__date[^>]*>(.*?)</div>',
        re.S | re.I,
    )
    for idx, hdr in enumerate(headers):
        year = int(hdr.group(1))
        start = hdr.end()
        end = headers[idx + 1].start() if idx + 1 < len(headers) else len(html_text)
        block = html_text[start:end]
        for mo_raw, dt_raw in pair_re.findall(block):
            mo_clean = clean_text(mo_raw)
            dt_clean = clean_text(dt_raw)
            if not mo_clean or not re.search(r"\d", dt_clean):
                continue
            has_sep = "*" in dt_clean
            mo_parts = [p.strip().lower() for p in mo_clean.split("/") if p.strip()]
            month_num = None
            for part in reversed(mo_parts):
                if part in _MONTH_MAP:
                    month_num = _MONTH_MAP[part]
                    break
            if month_num is None:
                continue
            day_nums = re.findall(r"\d+", dt_clean)
            if not day_nums:
                continue
            day_num = int(day_nums[-1])
            try:
                iso = date(year, month_num, day_num).isoformat()
            except ValueError:
                continue
            if iso not in seen:
                seen.add(iso)
                parsed.append((iso, has_sep))

    parsed.sort(key=lambda item: item[0])
    return parsed


def _fetch_fomc_decisions(timeout: int = 8) -> List[Tuple[str, bool]]:
    try:
        req = urllib.request.Request(
            "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
            headers={"User-Agent": "us-stock-ai-trader/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            html_text = resp.read().decode("utf-8", errors="replace")
        parsed = parse_fomc_calendar_html(html_text)
        if parsed:
            return parsed
    except Exception:
        pass
    return list(FALLBACK_FOMC_DECISIONS)


def classify_macro_event(
    title: str,
    indicator: str = "",
    raw_importance: int = 0,
) -> Optional[Tuple[str, str, str]]:
    """Filter low-signal releases and classify US macro events into (category, impact, display_title)."""
    disp = clean_text(title)
    if not disp:
        return None
    t = disp.lower()
    ind = clean_text(indicator).lower()
    combined = f"{t} {ind}".strip()

    if any(noise in combined for noise in _NOISE_MACRO_KEYWORDS):
        return None

    # Exclude sub-components of NFP when not the headline report
    if any(sub in t for sub in ("government payrolls", "manufacturing payrolls", "nonfarm payrolls private")):
        return None

    # Tier-1 HIGH impact events
    if (
        "fomc" in t
        or "fed interest rate" in t
        or "federal funds rate" in t
        or (t == "interest rate" and raw_importance >= 1)
    ):
        norm_title = "FOMC Interest Rate Decision" if t == "interest rate" else disp
        return ("FOMC", "HIGH", norm_title)

    if "expectation" not in t and (
        "core inflation rate" in t
        or "inflation rate" in t
        or "core cpi" in t
        or "cpi m/m" in t
        or "cpi y/y" in t
    ):
        return ("CPI", "HIGH", disp)

    if any(k in t for k in ("core ppi mom", "core ppi yoy", "ppi mom", "ppi yoy", "core ppi m/m", "ppi m/m")):
        return ("PPI", "HIGH", disp)

    if (
        ("non farm payrolls" in t or "non-farm payrolls" in t or "nonfarm payrolls" in t)
        or ("unemployment rate" in t and "u6" not in t)
        or "average hourly earnings" in t
    ):
        return ("NFP", "HIGH", disp)

    if any(k in t for k in ("core pce price index", "pce price index")):
        return ("PCE", "HIGH", disp)

    if "gdp growth rate" in t:
        return ("GDP", "HIGH", disp)

    if any(k in t for k in ("core retail sales", "retail sales mom", "retail sales m/m")):
        return ("RETAIL", "HIGH", disp)

    if any(k in t for k in ("ism manufacturing pmi", "ism services pmi", "ism non-manufacturing")):
        return ("ISM", "HIGH", disp)

    if "jolts job openings" in t or ("adp employment change" in t and "weekly" not in t):
        return ("JOBS", "HIGH", disp)

    if "initial jobless claims" in t or "unemployment claims" in t:
        return ("JOBS", "MEDIUM", disp)

    # Tier-2 MEDIUM impact events
    explicit_tier2 = (
        "philadelphia fed manufacturing",
        "philly fed manufacturing",
        "michigan consumer sentiment",
        "uom consumer sentiment",
        "cb consumer confidence",
    )
    if raw_importance >= 1 or any(k in t for k in explicit_tier2):
        return ("MACRO", "MEDIUM", disp)

    return None


def _format_macro_value(val: Any, unit: Optional[str] = None, scale: Optional[str] = None) -> str:
    if val is None or val == "":
        return ""
    if isinstance(val, str):
        return val.strip()
    try:
        num = float(val)
    except (TypeError, ValueError):
        return str(val)
    num_str = f"{num:g}"
    suffix = ""
    if unit:
        suffix += str(unit)
    elif scale:
        suffix += str(scale)
    return f"{num_str}{suffix}"


def _fetch_tv_macro_events(as_of_date: date, days: int, timeout: int) -> List[MacroEvent]:
    start_dt = datetime.combine(as_of_date, datetime.min.time(), tzinfo=ET_ZONE).astimezone(timezone.utc)
    end_dt = datetime.combine(
        as_of_date + timedelta(days=days),
        datetime.max.time(),
        tzinfo=ET_ZONE,
    ).astimezone(timezone.utc)
    url = "https://economic-calendar.tradingview.com/events?" + urllib.parse.urlencode(
        {
            "from": start_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "to": end_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "countries": "US",
        }
    )
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": _BROWSER_UA,
            "Accept": "application/json",
            "Origin": "https://www.tradingview.com",
            "Referer": "https://www.tradingview.com/",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    events: List[MacroEvent] = []
    for raw in payload.get("result") or []:
        raw_imp = int(raw.get("importance") or 0)
        classified = classify_macro_event(
            title=str(raw.get("title") or ""),
            indicator=str(raw.get("indicator") or ""),
            raw_importance=raw_imp,
        )
        if classified is None:
            continue
        category, impact, disp_title = classified
        raw_date = str(raw.get("date") or "").strip()
        if not raw_date:
            continue
        try:
            dt_utc = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            if dt_utc.tzinfo is None:
                dt_utc = dt_utc.replace(tzinfo=timezone.utc)
            dt_et = dt_utc.astimezone(ET_ZONE)
        except Exception:
            continue

        ev_date = dt_et.date()
        days_until = (ev_date - as_of_date).days
        if not (0 <= days_until <= days):
            continue

        unit = raw.get("unit")
        scale = raw.get("scale")
        events.append(
            MacroEvent(
                date=ev_date.isoformat(),
                time_et=dt_et.strftime("%H:%M ET"),
                title=disp_title,
                category=category,
                impact=impact,
                days_until=days_until,
                forecast=_format_macro_value(raw.get("forecast"), unit=unit, scale=scale),
                previous=_format_macro_value(raw.get("previous"), unit=unit, scale=scale),
                actual=_format_macro_value(raw.get("actual"), unit=unit, scale=scale),
                source="tradingview",
            )
        )
    return events


def _fetch_ff_macro_events(as_of_date: date, days: int, timeout: int) -> List[MacroEvent]:
    req = urllib.request.Request(
        "https://nfs.faireconomy.media/ff_calendar_thisweek.json",
        headers={"User-Agent": "us-stock-ai-trader/1.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        items = json.loads(resp.read().decode("utf-8"))

    events: List[MacroEvent] = []
    for raw in items or []:
        if str(raw.get("country") or "").upper() != "USD":
            continue
        ff_imp = str(raw.get("impact") or "").strip().lower()
        raw_imp = 1 if ff_imp in ("high", "medium") else 0
        classified = classify_macro_event(title=str(raw.get("title") or ""), raw_importance=raw_imp)
        if classified is None:
            continue
        category, impact, disp_title = classified
        raw_date = str(raw.get("date") or "").strip()
        if not raw_date:
            continue
        try:
            dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=ET_ZONE)
            dt_et = dt.astimezone(ET_ZONE)
        except Exception:
            continue

        ev_date = dt_et.date()
        days_until = (ev_date - as_of_date).days
        if not (0 <= days_until <= days):
            continue

        events.append(
            MacroEvent(
                date=ev_date.isoformat(),
                time_et=dt_et.strftime("%H:%M ET"),
                title=disp_title,
                category=category,
                impact=impact,
                days_until=days_until,
                forecast=str(raw.get("forecast") or "").strip(),
                previous=str(raw.get("previous") or "").strip(),
                actual=str(raw.get("actual") or "").strip(),
                source="faireconomy",
            )
        )
    return events


def fetch_upcoming_macro_events(
    as_of_date: date,
    days: int = 7,
    timeout: int = 10,
    cache_path: Optional[Path] = None,
    cache_horizon_days: int = 30,
) -> Tuple[List[MacroEvent], Optional[str]]:
    """Fetch upcoming US macro releases (TradingView primary, ForexFactory & cache fallback, + Fed FOMC)."""
    warning: Optional[str] = None
    events: List[MacroEvent] = []
    fetch_days = max(days, cache_horizon_days) if cache_path is not None else days
    live_ok = False

    try:
        events = _fetch_tv_macro_events(as_of_date=as_of_date, days=fetch_days, timeout=timeout)
        live_ok = True
    except Exception as tv_exc:
        try:
            events = _fetch_ff_macro_events(as_of_date=as_of_date, days=fetch_days, timeout=timeout)
            live_ok = True
            warning = f"Macro calendar using fallback source (TradingView error: {tv_exc})"
        except Exception as ff_exc:
            warning = f"Macro calendar unavailable: {tv_exc}; fallback error: {ff_exc}"
            events = []
            if cache_path is not None:
                cached = _load_calendar_cache(cache_path)
                raw_items = cached.get("macro") or []
                ts = str(cached.get("macro_updated_at_utc") or cached.get("updated_at_utc") or "")
                restored_all: List[MacroEvent] = []
                for rec in raw_items:
                    if not isinstance(rec, dict):
                        continue
                    ev = MacroEvent.from_dict(rec)
                    if not ev.date or not ev.title:
                        continue
                    try:
                        ev_dt = date.fromisoformat(ev.date)
                    except ValueError:
                        continue
                    days_until = (ev_dt - as_of_date).days
                    if days_until < 0:
                        continue
                    ev.days_until = days_until
                    if ev.source and "(cached)" not in ev.source:
                        ev.source = f"{ev.source}(cached)"
                    elif not ev.source:
                        ev.source = "cache"
                    restored_all.append(ev)
                if restored_all:
                    events = restored_all
                    in_win_count = sum(1 for e in restored_all if e.days_until <= days)
                    ts_tag = ts[:16].replace("T", " ") if ts else "unknown"
                    warning = (
                        f"Macro calendar live fetch unavailable; "
                        f"loaded {in_win_count} cached event(s) in {days}d window "
                        f"({len(restored_all)} total cached) from {ts_tag} UTC"
                    )

    # Merge official FOMC dates so rate decisions are never missed
    fomc_dates = _fetch_fomc_decisions(timeout=min(timeout, 8))
    existing_fomc_dates = {e.date for e in events if e.category == "FOMC"}
    for iso_dt, has_sep in fomc_dates:
        try:
            ev_dt = date.fromisoformat(iso_dt)
        except ValueError:
            continue
        days_until = (ev_dt - as_of_date).days
        if 0 <= days_until <= fetch_days and iso_dt not in existing_fomc_dates:
            events.append(
                MacroEvent(
                    date=iso_dt,
                    time_et="14:00 ET",
                    title="FOMC Rate Decision" + (" & SEP/Dot Plot" if has_sep else ""),
                    category="FOMC",
                    impact="HIGH",
                    days_until=days_until,
                    source="federalreserve.gov",
                )
            )
            existing_fomc_dates.add(iso_dt)

    # Deduplicate by (date, normalized_title)
    deduped: Dict[Tuple[str, str], MacroEvent] = {}
    for ev in events:
        key = (ev.date, _norm_headline_key(ev.title))
        prev = deduped.get(key)
        if prev is None:
            deduped[key] = ev
        else:
            # Prefer richer entry (more forecast/previous fields)
            prev_score = int(bool(prev.forecast)) + int(bool(prev.previous))
            new_score = int(bool(ev.forecast)) + int(bool(ev.previous))
            if new_score > prev_score:
                deduped[key] = ev

    all_deduped = list(deduped.values())
    all_deduped.sort(key=lambda e: (e.date, e.time_et, 0 if e.impact == "HIGH" else 1, e.title))

    if live_ok and cache_path is not None and all_deduped:
        _save_calendar_cache(cache_path, macro=all_deduped)

    result = [e for e in all_deduped if 0 <= e.days_until <= days]
    return result, warning


def parse_rss_items(
    xml_bytes: bytes,
    default_source: str,
    symbols: Optional[List[str]] = None,
    limit: int = 10,
) -> List[NewsItem]:
    """Parse RSS XML bytes into normalized NewsItem objects."""
    if not xml_bytes:
        return []
    root = ET.fromstring(xml_bytes)
    items: List[NewsItem] = []
    sym_list = [s.upper() for s in (symbols or []) if s.strip()]

    for idx, el in enumerate(root.findall(".//item")):
        raw_title = clean_text(el.findtext("title") or "")
        if not raw_title:
            continue
        source_tag = clean_text(el.findtext("source") or "")
        publisher = source_tag or default_source

        headline = raw_title
        if source_tag and headline.endswith(f" - {source_tag}"):
            headline = headline[: -len(f" - {source_tag}")].strip()

        if default_source == "Google" and source_tag:
            full_source = f"Google/{source_tag}"
        elif default_source == "Google":
            full_source = "Google"
        else:
            full_source = publisher

        raw_desc = el.findtext("description") or ""
        desc_clean = clean_text(raw_desc)
        if desc_clean:
            norm_h = _norm_headline_key(headline)
            norm_d = _norm_headline_key(desc_clean)
            if norm_h and norm_h in norm_d and len(desc_clean) <= len(headline) + len(publisher) + 20:
                desc_clean = ""

        pub_raw = (el.findtext("pubDate") or "").strip()
        created_at = ""
        if pub_raw:
            try:
                dt = email.utils.parsedate_to_datetime(pub_raw)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                created_at = dt.astimezone(timezone.utc).isoformat()
            except Exception:
                created_at = ""
        if not created_at:
            created_at = datetime.now(timezone.utc).isoformat()

        link = (el.findtext("link") or "").strip()
        guid = (el.findtext("guid") or link or f"rss-{idx}-{headline[:24]}").strip()

        items.append(
            NewsItem(
                id=guid,
                headline=headline,
                summary=desc_clean,
                source=full_source,
                created_at=created_at,
                symbols=list(sym_list),
                url=link,
                content="",
            )
        )
        if len(items) >= limit:
            break
    return items


def _fetch_rss(url: str, default_source: str, symbols: List[str], limit: int, timeout: int) -> List[NewsItem]:
    req = urllib.request.Request(url, headers={"User-Agent": _BROWSER_UA, "Accept": "application/rss+xml, application/xml, text/xml"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_bytes = resp.read()
    return parse_rss_items(xml_bytes, default_source=default_source, symbols=symbols, limit=limit)


def fetch_market_headlines(limit: int = 8, timeout: int = 8) -> Tuple[List[NewsItem], Optional[str]]:
    """Aggregate and deduplicate broad US market & macro headlines from Google News & CNBC RSS."""
    feeds = [
        (
            "https://news.google.com/rss/search?q="
            + urllib.parse.quote("US stock market S&P 500 Nasdaq Fed when:2d")
            + "&hl=en-US&gl=US&ceid=US:en",
            "Google",
        ),
        (
            "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-US&gl=US&ceid=US:en",
            "Google",
        ),
        (
            "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114",
            "CNBC",
        ),
        (
            "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258",
            "CNBC",
        ),
    ]

    collected: List[NewsItem] = []
    errors: List[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(feeds)) as pool:
        fut_map = {
            pool.submit(_fetch_rss, url, src, ["MARKET"], max(limit, 8), timeout): (url, src)
            for url, src in feeds
        }
        for fut in concurrent.futures.as_completed(fut_map):
            _, src = fut_map[fut]
            try:
                collected.extend(fut.result())
            except Exception as exc:
                errors.append(f"{src}: {exc}")

    if not collected:
        return [], f"Market headlines unavailable: {'; '.join(errors) if errors else 'no items'}"

    deduped: Dict[str, NewsItem] = {}
    for item in collected:
        key = _norm_headline_key(item.headline)
        if not key:
            continue
        prev = deduped.get(key)
        if prev is None:
            deduped[key] = item
        else:
            # Prefer item that includes an informative summary (e.g. CNBC over Google bare title)
            if len(item.summary) > len(prev.summary) + 15:
                deduped[key] = item

    ranked = sorted(deduped.values(), key=lambda n: n.created_at, reverse=True)
    warn = None
    if errors and len(ranked) < limit:
        warn = f"Some headline feeds failed ({'; '.join(errors)})"
    return ranked[:limit], warn


def fetch_google_stock_news(
    symbols: Sequence[str],
    days: int = 3,
    per_symbol: int = 2,
    timeout: int = 8,
) -> Tuple[List[NewsItem], Optional[str]]:
    """Fetch recent stock news from Google News RSS for specified tickers."""
    clean_syms = []
    seen = set()
    for raw in symbols:
        sym = raw.strip().upper()
        if sym and sym not in ETF_NOISE_TICKERS and sym not in seen:
            seen.add(sym)
            clean_syms.append(sym)
    if not clean_syms:
        return [], None

    def _query_one(sym: str) -> List[NewsItem]:
        company = COMPANY_QUERY_NAMES.get(sym)
        if company:
            query = f'"{company}" OR "{sym}" stock when:{days}d'
        else:
            query = f'"{sym}" stock when:{days}d'
        url = (
            "https://news.google.com/rss/search?q="
            + urllib.parse.quote(query)
            + "&hl=en-US&gl=US&ceid=US:en"
        )
        return _fetch_rss(url, default_source="Google", symbols=[sym], limit=per_symbol, timeout=timeout)

    collected: List[NewsItem] = []
    errors: List[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(clean_syms))) as pool:
        fut_map = {pool.submit(_query_one, sym): sym for sym in clean_syms}
        for fut in concurrent.futures.as_completed(fut_map):
            sym = fut_map[fut]
            try:
                collected.extend(fut.result())
            except Exception as exc:
                errors.append(f"{sym}: {exc}")

    deduped: Dict[str, NewsItem] = {}
    for item in sorted(collected, key=lambda n: n.created_at, reverse=True):
        key = _norm_headline_key(item.headline)
        if not key:
            continue
        prev = deduped.get(key)
        if prev is None:
            deduped[key] = item
        else:
            merged_syms = sorted(set(prev.symbols) | set(item.symbols))
            prev.symbols = merged_syms

    ranked = sorted(deduped.values(), key=lambda n: n.created_at, reverse=True)
    warn = f"Google stock news partial error: {'; '.join(errors)}" if errors else None
    return ranked, warn


def build_local_mock_intel(
    as_of_date: date,
    equity_symbols: Sequence[str],
    held_symbols: Sequence[str],
) -> Tuple[List[NewsItem], List[EarningsEvent], List[EarningsEvent], List[MacroEvent]]:
    """Deterministic offline intelligence for LocalDrillBroker runs and unit tests."""
    held_set = {s.strip().upper() for s in held_symbols if s.strip()}
    non_etf = [s.strip().upper() for s in equity_symbols if s.strip() and s.strip().upper() not in ETF_NOISE_TICKERS]
    earn_sym = non_etf[0] if non_etf else "NVDA"
    next_sym = non_etf[1] if len(non_etf) > 1 else earn_sym

    earn_dt = (as_of_date + timedelta(days=3)).isoformat()
    next_dt = (as_of_date + timedelta(days=14)).isoformat()

    earnings_7d = [
        EarningsEvent(
            symbol=earn_sym,
            date=earn_dt,
            session="AMC",
            days_until=3,
            eps_forecast=2.45,
            revenue_forecast=38_500_000_000.0,
            is_held=earn_sym in held_set,
            source="local-sim",
        )
    ]
    earnings_next = [
        EarningsEvent(
            symbol=next_sym,
            date=next_dt,
            session="BMO",
            days_until=14,
            eps_forecast=1.80,
            revenue_forecast=21_200_000_000.0,
            is_held=next_sym in held_set,
            source="local-sim",
        )
    ]

    macro_7d = [
        MacroEvent(
            date=(as_of_date + timedelta(days=2)).isoformat(),
            time_et="08:30 ET",
            title="Core CPI m/m",
            category="CPI",
            impact="HIGH",
            days_until=2,
            forecast="0.2%",
            previous="0.3%",
            source="local-sim",
        ),
        MacroEvent(
            date=(as_of_date + timedelta(days=5)).isoformat(),
            time_et="14:00 ET",
            title="FOMC Interest Rate Decision",
            category="FOMC",
            impact="HIGH",
            days_until=5,
            forecast="4.25%",
            previous="4.25%",
            source="local-sim",
        ),
    ]

    iso_ts = f"{as_of_date.isoformat()}T13:30:00+00:00"
    market_headlines = [
        NewsItem(
            id="local-mkt-1",
            headline="US tech and semiconductor leaders pace broad market gains ahead of CPI print",
            summary="Equities advanced as investors balanced mega-cap AI capex strength against upcoming inflation data.",
            source="SimMacro",
            created_at=iso_ts,
            symbols=["MARKET"],
        ),
        NewsItem(
            id="local-mkt-2",
            headline="Treasury yields steady while traders await upcoming FOMC policy decision",
            summary="Long-duration yields held narrow ranges ahead of central bank commentary.",
            source="SimMacro",
            created_at=iso_ts,
            symbols=["MARKET"],
        ),
    ]
    return market_headlines, earnings_7d, earnings_next, macro_7d

"""Deterministic offline US-stock paper trading simulator for drills."""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from src.brokers.base import Broker
from src.models import (
    Account,
    Bar,
    MarketClock,
    NewsItem,
    OptionQuote,
    OrderRequest,
    OrderResult,
    Position,
)
from src.options import (
    black_scholes_price_and_greeks,
    days_to_expiration,
    format_occ_symbol,
    is_option_symbol,
    parse_occ_symbol,
)

# 35 simulated trading dates (Mon-Fri sequence)
def _generate_trading_dates(count: int = 35, start_date: date = date(2026, 10, 26)) -> List[str]:
    dates: List[str] = []
    cur = start_date
    while len(dates) < count:
        if cur.weekday() < 5:
            dates.append(cur.isoformat())
        cur += timedelta(days=1)
    return dates


_TRADING_DATES = _generate_trading_dates(35)

# Symbol parameters: (base_price, drift, volatility, base_volume)
_DEFAULT_SYMBOL_PROFILES: Dict[str, tuple[float, float, float, float]] = {
    "AAPL": (224.0, 0.0014, 0.013, 46_000_000),
    "MSFT": (428.0, 0.0012, 0.012, 22_000_000),
    "NVDA": (132.0, 0.0024, 0.026, 210_000_000),
    "AMZN": (205.0, 0.0016, 0.016, 38_000_000),
    "GOOGL": (176.0, 0.0011, 0.015, 25_000_000),
    "META": (582.0, 0.0018, 0.018, 15_000_000),
    "TSLA": (296.0, 0.0015, 0.032, 85_000_000),
    "SPY": (586.0, 0.0008, 0.008, 52_000_000),
    "QQQ": (508.0, 0.0010, 0.011, 34_000_000),
    "DIA": (438.0, 0.0006, 0.007, 4_500_000),
    "IWM": (232.0, 0.0007, 0.012, 28_000_000),
    "SMH": (254.0, 0.0018, 0.020, 8_000_000),
    "XLK": (235.0, 0.0012, 0.012, 6_000_000),
    "XLV": (148.0, 0.0005, 0.008, 9_500_000),
    "TLT": (92.0, 0.0001, 0.009, 32_000_000),
    "GLD": (244.0, 0.0006, 0.009, 7_500_000),
    "VIXY": (42.0, -0.0015, 0.035, 3_200_000),
}

# Curated catalyst shocks (day_index -> symbol -> return_shock) to create realistic narratives
_CATALYST_SHOCKS: Dict[int, Dict[str, float]] = {
    24: {"NVDA": 0.034, "SPY": 0.006, "AAPL": -0.008},
    25: {"NVDA": 0.028, "TSLA": -0.041, "META": 0.021},
    26: {"AAPL": 0.024, "MSFT": 0.019, "AMZN": 0.015},
    27: {"GOOGL": -0.033, "TSLA": 0.048, "SPY": -0.005},
    28: {"META": 0.029, "NVDA": -0.026, "MSFT": 0.011},
    29: {"AMZN": 0.031, "AAPL": 0.012, "SPY": 0.009},
    30: {"TSLA": -0.037, "GOOGL": 0.026, "NVDA": 0.022},
    31: {"MSFT": 0.024, "META": -0.019, "SPY": 0.007},
    32: {"AAPL": -0.018, "NVDA": 0.035, "AMZN": 0.014},
    33: {"TSLA": 0.052, "GOOGL": 0.017, "SPY": 0.010},
    34: {"NVDA": -0.015, "MSFT": 0.016, "AAPL": 0.021},
}

_CATALYST_NEWS: Dict[int, List[Dict[str, Any]]] = {
    24: [
        {
            "symbols": ["NVDA", "MSFT"],
            "headline": "Hyperscalers raise next-quarter AI server capex guidance",
            "summary": "Cloud infrastructure buyers signaled sustained GPU cluster demand through next year, lifting semiconductor sentiment.",
            "source": "SimWire",
        },
        {
            "symbols": ["AAPL"],
            "headline": "Supply chain note flags mixed smartphone lead times in Asia",
            "summary": "Channel checks indicate steady Pro demand alongside softer base-model shipping intervals.",
            "source": "MarketPulse",
        },
    ],
    25: [
        {
            "symbols": ["NVDA", "META"],
            "headline": "Next-gen data center accelerator shipments accelerate ahead of schedule",
            "summary": "Tier-1 cloud customers confirmed early rack-scale deployments with strong inference efficiency gains.",
            "source": "SimWire",
        },
        {
            "symbols": ["TSLA"],
            "headline": "EV price competition weighs on near-term margin expectations",
            "summary": "Regional financing incentives prompted analysts to trim Q4 automotive gross margin estimates.",
            "source": "AutoDesk",
        },
        {
            "symbols": ["SPY"],
            "headline": "Treasury yields steady ahead of upcoming CPI and Fed commentary",
            "summary": "Broad equity indices held narrow ranges as traders awaited inflation data and Fed governor remarks.",
            "source": "MacroBrief",
        },
    ],
    26: [
        {
            "symbols": ["AAPL", "MSFT"],
            "headline": "Enterprise device refresh cycle boosts software and services outlook",
            "summary": "CIO survey shows stronger desktop and productivity AI seat upgrades heading into year-end.",
            "source": "TechLedger",
        },
        {
            "symbols": ["AMZN"],
            "headline": "AWS expands custom silicon availability for enterprise inference workloads",
            "summary": "New instance families target lower latency and cost per token for production AI deployments.",
            "source": "CloudDaily",
        },
    ],
    27: [
        {
            "symbols": ["GOOGL"],
            "headline": "Antitrust remedy proposals spark debate over search distribution deals",
            "summary": "Investors weighed potential revenue-sharing changes despite resilient cloud growth.",
            "source": "PolicyWatch",
        },
        {
            "symbols": ["TSLA"],
            "headline": "Autonomous fleet software milestone lifts shares after demo event",
            "summary": "Updated driver-assistance metrics improved investor confidence in software recurring revenue.",
            "source": "AutoDesk",
        },
    ],
    28: [
        {
            "symbols": ["META"],
            "headline": "Ad-targeting AI lifts average price per ad in agency channel checks",
            "summary": "Performance advertisers reported higher return on ad spend across short-form video placements.",
            "source": "AdWeekSim",
        },
        {
            "symbols": ["NVDA"],
            "headline": "Semiconductor names consolidate after multi-day momentum rally",
            "summary": "Profit-taking emerged across high-beta chipmakers following strong monthly gains.",
            "source": "SimWire",
        },
    ],
    29: [
        {
            "symbols": ["AMZN", "SPY"],
            "headline": "Retail fulfillment automation and holiday volume beat early forecasts",
            "summary": "Faster regional delivery speeds supported retail operating leverage alongside steady consumer spending.",
            "source": "MacroBrief",
        },
    ],
    30: [
        {
            "symbols": ["GOOGL", "NVDA"],
            "headline": "Cloud AI backlog growth offsets macro caution in mega-cap tech",
            "summary": "Multi-year enterprise commitments supported software and compute names.",
            "source": "TechLedger",
        },
        {
            "symbols": ["TSLA"],
            "headline": "Delivery timing variance triggers intraday volatility in EV sector",
            "summary": "Traders rotated out of high-volatility auto names following mixed European registration figures.",
            "source": "AutoDesk",
        },
    ],
    31: [
        {
            "symbols": ["MSFT", "SPY"],
            "headline": "Software recurring revenue resilience anchors broad market gains",
            "summary": "Steady enterprise cloud renewals helped major indices recover earlier dips.",
            "source": "SimWire",
        },
    ],
    32: [
        {
            "symbols": ["NVDA", "AMZN"],
            "headline": "Data center power and cooling partnerships highlight AI buildout durability",
            "summary": "Infrastructure announcements pointed to multi-quarter visibility for compute demand.",
            "source": "CloudDaily",
        },
    ],
    33: [
        {
            "symbols": ["TSLA", "GOOGL", "SPY"],
            "headline": "Cooling inflation print sparks broad risk-on rally across growth equities",
            "summary": "Lower-than-feared core prices eased rate-cut worries and lifted cyclical and tech stocks.",
            "source": "MacroBrief",
        },
    ],
    34: [
        {
            "symbols": ["AAPL", "MSFT"],
            "headline": "Holiday hardware demand and services attach rates top Street expectations",
            "summary": "Analysts highlighted sticky ecosystem upgrades and expanding services gross margins.",
            "source": "TechLedger",
        },
    ],
}


def _build_symbol_series(symbol: str) -> List[Bar]:
    """Generate a deterministic 35-day daily OHLCV series for any symbol."""
    if symbol in _DEFAULT_SYMBOL_PROFILES:
        base_price, drift, vol, base_vol = _DEFAULT_SYMBOL_PROFILES[symbol]
    else:
        digest = int(hashlib.sha256(symbol.encode("utf-8")).hexdigest()[:8], 16)
        base_price = 60.0 + (digest % 340)
        drift = 0.0005 + ((digest >> 8) % 15) * 0.0001
        vol = 0.012 + ((digest >> 16) % 18) * 0.001
        base_vol = 5_000_000 + ((digest >> 20) % 40) * 1_000_000

    bars: List[Bar] = []
    prev_close = base_price
    seed_offset = sum(ord(c) * (idx + 1) for idx, c in enumerate(symbol))

    for day_idx, dt in enumerate(_TRADING_DATES):
        wave = math.sin((day_idx + 1) * 0.65 + seed_offset * 0.17) * 0.65
        wave += math.cos((day_idx + 2) * 1.35 + seed_offset * 0.31) * 0.35
        shock = _CATALYST_SHOCKS.get(day_idx, {}).get(symbol, 0.0)
        ret = drift + wave * vol + shock

        open_px = prev_close * (1.0 + math.sin(day_idx * 1.1 + seed_offset) * 0.0025)
        close_px = max(1.0, prev_close * (1.0 + ret))
        intraday_pad = max(abs(close_px - open_px) * 0.5, close_px * vol * 0.65)
        high_px = max(open_px, close_px) + intraday_pad
        low_px = max(0.5, min(open_px, close_px) - intraday_pad * 0.9)
        vol_mult = 1.0 + min(abs(ret) / max(vol, 0.005), 2.5) * 0.45
        volume = round(base_vol * vol_mult)

        bars.append(
            Bar(
                symbol=symbol,
                timestamp=f"{dt}T21:00:00Z",
                open=round(open_px, 2),
                high=round(high_px, 2),
                low=round(low_px, 2),
                close=round(close_px, 2),
                volume=float(volume),
            )
        )
        prev_close = close_px
    return bars


class LocalDrillBroker(Broker):
    """Offline simulated broker with persistent state in data/local_account.json."""

    def __init__(
        self,
        state_path: Path,
        initial_cash: float = 100000.0,
        slippage_bps: float = 5.0,
        start_day_index: int = 25,
    ) -> None:
        self.state_path = state_path
        self.initial_cash = float(initial_cash)
        self.slippage_bps = float(slippage_bps)
        self.start_day_index = max(20, min(int(start_day_index), len(_TRADING_DATES) - 1))
        self._series_cache: Dict[str, List[Bar]] = {}
        self._ensure_state()

    @property
    def name(self) -> str:
        return "local"

    def _get_series(self, symbol: str) -> List[Bar]:
        sym = symbol.upper()
        if sym not in self._series_cache:
            self._series_cache[sym] = _build_symbol_series(sym)
        return self._series_cache[sym]

    def _default_state(self) -> Dict[str, Any]:
        dt = _TRADING_DATES[self.start_day_index]
        return {
            "cash": round(self.initial_cash, 2),
            "realized_pnl": 0.0,
            "current_day_index": self.start_day_index,
            "positions": {},
            "orders": [],
            "equity_history": [
                {"date": dt, "equity": round(self.initial_cash, 2), "cash": round(self.initial_cash, 2)}
            ],
        }

    def _ensure_state(self) -> None:
        if not self.state_path.exists():
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self._save_state(self._default_state())

    def _load_state(self) -> Dict[str, Any]:
        self._ensure_state()
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def _save_state(self, state: Dict[str, Any]) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")

    def _current_date(self, state: Dict[str, Any]) -> str:
        idx = int(state.get("current_day_index", self.start_day_index))
        idx = max(0, min(idx, len(_TRADING_DATES) - 1))
        return _TRADING_DATES[idx]

    def _underlying_iv(self, underlying: str) -> float:
        sym = underlying.upper()
        if sym in _DEFAULT_SYMBOL_PROFILES:
            daily_vol = _DEFAULT_SYMBOL_PROFILES[sym][2]
        else:
            digest = int(hashlib.sha256(sym.encode("utf-8")).hexdigest()[:8], 16)
            daily_vol = 0.012 + ((digest >> 16) % 18) * 0.001
        ann_iv = daily_vol * math.sqrt(252.0)
        return max(0.18, min(0.75, round(ann_iv, 4)))

    def _option_quote_at(self, occ_symbol: str, day_index: int) -> OptionQuote:
        parsed = parse_occ_symbol(occ_symbol)
        if parsed is None:
            raise ValueError(f"Invalid OCC option symbol: {occ_symbol}")
        idx = max(0, min(day_index, len(_TRADING_DATES) - 1))
        as_of = _TRADING_DATES[idx]
        spot = self._price_at(parsed.underlying, idx)
        dte = days_to_expiration(parsed.expiration, as_of)
        t_years = max(dte, 0) / 365.0
        base_iv = self._underlying_iv(parsed.underlying)
        # Mild realistic volatility skew for OTM puts / calls
        moneyness = (parsed.strike / spot) if spot > 0 else 1.0
        skew = max(-0.04, min(0.08, (1.0 - moneyness) * 0.25))
        iv = max(0.15, round(base_iv + skew, 4))

        bs = black_scholes_price_and_greeks(
            spot=spot,
            strike=parsed.strike,
            t_years=t_years,
            r=0.045,
            iv=iv,
            option_type=parsed.option_type,
        )
        mid = max(0.05, round(bs["price"], 2))
        half_spread = max(0.01, round(mid * 0.0125, 2))
        bid = max(0.01, round(mid - half_spread, 2))
        ask = round(mid + half_spread, 2)
        mid_clean = round((bid + ask) / 2.0, 2)
        return OptionQuote(
            symbol=parsed.symbol,
            underlying=parsed.underlying,
            expiration=parsed.expiration,
            option_type=parsed.option_type,
            strike=parsed.strike,
            multiplier=100,
            bid=bid,
            ask=ask,
            mid=mid_clean,
            last=mid_clean,
            iv=iv,
            delta=bs["delta"],
            gamma=bs["gamma"],
            theta=bs["theta"],
            vega=bs["vega"],
            open_interest=500,
            dte=dte,
        )

    def _price_at(self, symbol: str, day_index: int) -> float:
        sym = symbol.upper()
        if is_option_symbol(sym):
            return self._option_quote_at(sym, day_index).mid
        series = self._get_series(sym)
        idx = max(0, min(day_index, len(series) - 1))
        return series[idx].close

    def get_option_chain(
        self,
        underlying: str,
        min_dte: int = 7,
        max_dte: int = 60,
    ) -> List[OptionQuote]:
        state = self._load_state()
        day_idx = int(state.get("current_day_index", self.start_day_index))
        as_of = _TRADING_DATES[max(0, min(day_idx, len(_TRADING_DATES) - 1))]
        as_of_date = date.fromisoformat(as_of)
        sym = underlying.strip().upper()
        spot = self._price_at(sym, day_idx)

        # Find upcoming Fridays within [min_dte, max_dte], pick up to 2 spaced expirations
        fridays: List[date] = []
        for offset in range(max(1, min_dte), max_dte + 1):
            cand = as_of_date + timedelta(days=offset)
            if cand.weekday() == 4:
                fridays.append(cand)
        if not fridays:
            return []
        selected_exps: List[date] = []
        for f in fridays:
            dte_val = (f - as_of_date).days
            if not selected_exps and dte_val >= max(min_dte, 12):
                selected_exps.append(f)
            elif selected_exps and (f - selected_exps[-1]).days >= 14:
                selected_exps.append(f)
                break
        if not selected_exps:
            selected_exps = [fridays[0]]
        if len(selected_exps) == 1 and len(fridays) > 1 and fridays[-1] != selected_exps[0]:
            selected_exps.append(fridays[-1])

        step = 5.0 if spot >= 100.0 else 2.5
        raw_strikes = [round((spot * mult) / step) * step for mult in (0.90, 0.95, 1.00, 1.05, 1.10)]
        strikes = sorted({round(max(step, s), 2) for s in raw_strikes})

        quotes: List[OptionQuote] = []
        for exp_dt in selected_exps:
            exp_iso = exp_dt.isoformat()
            for strike in strikes:
                for opt_type in ("call", "put"):
                    occ = format_occ_symbol(sym, exp_iso, opt_type, strike)
                    quotes.append(self._option_quote_at(occ, day_idx))
        return sorted(quotes, key=lambda q: (q.expiration, q.strike, q.option_type))

    def get_account(self) -> Account:
        state = self._load_state()
        positions = self.get_positions()
        market_value = sum(p.market_value for p in positions)
        unrealized = sum(p.unrealized_pl for p in positions)
        cash = float(state["cash"])
        equity = cash + market_value
        return Account(
            cash=round(cash, 2),
            equity=round(equity, 2),
            buying_power=round(cash, 2),
            portfolio_value=round(equity, 2),
            currency="USD",
            status="ACTIVE (LOCAL DRILL)",
            realized_pnl=round(float(state.get("realized_pnl", 0.0)), 2),
            unrealized_pnl=round(unrealized, 2),
            broker=self.name,
        )

    def get_positions(self) -> List[Position]:
        state = self._load_state()
        day_idx = int(state.get("current_day_index", self.start_day_index))
        result: List[Position] = []
        for sym, pos in sorted(state.get("positions", {}).items()):
            qty = float(pos["qty"])
            if abs(qty) <= 1e-6:
                continue
            avg_entry = float(pos["avg_entry_price"])
            is_opt = is_option_symbol(sym)
            multiplier = 100 if is_opt else 1
            asset_class = "us_option" if is_opt else "us_equity"
            cur_px = self._price_at(sym, day_idx)
            mkt_val = qty * cur_px * multiplier
            cost_basis = qty * avg_entry * multiplier
            upl = mkt_val - cost_basis
            upl_pct = (upl / abs(cost_basis) * 100.0) if abs(cost_basis) > 0 else 0.0
            result.append(
                Position(
                    symbol=sym,
                    qty=round(qty, 6),
                    avg_entry_price=round(avg_entry, 4),
                    current_price=round(cur_px, 2),
                    market_value=round(mkt_val, 2),
                    unrealized_pl=round(upl, 2),
                    unrealized_plpc=round(upl_pct, 2),
                    asset_class=asset_class,
                    multiplier=multiplier,
                )
            )
        return result

    def get_orders(self, status: str = "open") -> List[OrderResult]:
        state = self._load_state()
        orders = [OrderResult(**o) for o in state.get("orders", [])]
        if status == "open":
            return [o for o in orders if o.status in ("new", "accepted", "open", "partially_filled")]
        if status == "closed":
            return [o for o in orders if o.status in ("filled", "canceled", "rejected")]
        return orders

    def get_clock(self) -> MarketClock:
        state = self._load_state()
        dt = self._current_date(state)
        return MarketClock(
            timestamp=f"{dt}T15:30:00-05:00",
            is_open=True,
            next_open=f"{dt}T09:30:00-05:00",
            next_close=f"{dt}T16:00:00-05:00",
        )

    def get_bars(self, symbols: Sequence[str], limit: int = 30) -> Dict[str, List[Bar]]:
        state = self._load_state()
        day_idx = int(state.get("current_day_index", self.start_day_index))
        end_idx = day_idx + 1
        start_idx = max(0, end_idx - limit)
        out: Dict[str, List[Bar]] = {}
        for sym in symbols:
            s = sym.upper()
            out[s] = self._get_series(s)[start_idx:end_idx]
        return out

    def get_latest_prices(self, symbols: Sequence[str]) -> Dict[str, float]:
        state = self._load_state()
        day_idx = int(state.get("current_day_index", self.start_day_index))
        return {sym.upper(): self._price_at(sym.upper(), day_idx) for sym in symbols}

    def get_news(self, symbols: Sequence[str], limit: int = 15) -> List[NewsItem]:
        state = self._load_state()
        day_idx = int(state.get("current_day_index", self.start_day_index))
        sym_set = {s.upper() for s in symbols}
        items: List[NewsItem] = []

        for idx in range(day_idx, max(-1, day_idx - 7), -1):
            dt = _TRADING_DATES[idx]
            for j, entry in enumerate(_CATALYST_NEWS.get(idx, [])):
                news_syms = [s.upper() for s in entry.get("symbols", [])]
                if sym_set and not (set(news_syms) & sym_set):
                    continue
                items.append(
                    NewsItem(
                        id=f"local-{idx}-{j}",
                        headline=entry["headline"],
                        summary=entry["summary"],
                        source=entry.get("source", "SimWire"),
                        created_at=f"{dt}T13:30:00Z",
                        symbols=news_syms,
                    )
                )
                if len(items) >= limit:
                    return items
        return items

    def submit_order(self, order_req: OrderRequest) -> OrderResult:
        state = self._load_state()
        day_idx = int(state.get("current_day_index", self.start_day_index))
        dt = self._current_date(state)
        sym = order_req.symbol.upper()
        side = order_req.side.lower()
        qty = float(order_req.qty)
        is_opt = is_option_symbol(sym)
        multiplier = 100 if is_opt else 1
        raw_px = self._price_at(sym, day_idx)

        slip = self.slippage_bps / 10000.0
        fill_px = raw_px * (1.0 + slip) if side == "buy" else raw_px * (1.0 - slip)
        fill_px = round(fill_px, 4)

        order_id = f"local-{uuid.uuid4().hex[:10]}"
        submitted_at = f"{dt}T15:31:00Z"

        # If limit order doesn't cross market immediately, keep open
        if order_req.order_type == "limit" and order_req.limit_price is not None:
            if (side == "buy" and order_req.limit_price < raw_px) or (
                side == "sell" and order_req.limit_price > raw_px
            ):
                result = OrderResult(
                    order_id=order_id,
                    symbol=sym,
                    side=side,
                    qty=qty,
                    filled_qty=0.0,
                    filled_avg_price=None,
                    order_type="limit",
                    time_in_force=order_req.time_in_force,
                    status="accepted",
                    submitted_at=submitted_at,
                    limit_price=order_req.limit_price,
                    client_order_id=order_req.client_order_id,
                )
                state["orders"].append(result.to_dict())
                self._save_state(state)
                return result
            fill_px = round(
                min(fill_px, order_req.limit_price) if side == "buy" else max(fill_px, order_req.limit_price),
                4,
            )

        notional = qty * fill_px * multiplier
        positions = state.setdefault("positions", {})

        if side == "buy":
            existing = positions.get(sym)
            old_qty = float(existing["qty"]) if existing else 0.0
            if old_qty < 0:
                # Buy-to-close short option (e.g., covered call buyback)
                cover_qty = min(qty, abs(old_qty))
                avg_entry = float(existing["avg_entry_price"])
                realized = (avg_entry - fill_px) * cover_qty * multiplier
                state["realized_pnl"] = round(float(state.get("realized_pnl", 0.0)) + realized, 2)
                if notional > float(state["cash"]) + 1e-6:
                    raise ValueError(f"Insufficient local cash: need {notional:.2f}, have {state['cash']:.2f}")
                state["cash"] = round(float(state["cash"]) - notional, 2)
                new_qty = old_qty + qty
                if abs(new_qty) <= 1e-6:
                    positions.pop(sym, None)
                elif new_qty < 0:
                    positions[sym] = {"qty": round(new_qty, 6), "avg_entry_price": avg_entry}
                else:
                    positions[sym] = {"qty": round(new_qty, 6), "avg_entry_price": round(fill_px, 4)}
            else:
                if notional > float(state["cash"]) + 1e-6:
                    raise ValueError(f"Insufficient local cash: need {notional:.2f}, have {state['cash']:.2f}")
                state["cash"] = round(float(state["cash"]) - notional, 2)
                if existing:
                    old_avg = float(existing["avg_entry_price"])
                    new_qty = old_qty + qty
                    new_avg = ((old_qty * old_avg * multiplier) + notional) / (new_qty * multiplier)
                    positions[sym] = {"qty": round(new_qty, 6), "avg_entry_price": round(new_avg, 4)}
                else:
                    positions[sym] = {"qty": round(qty, 6), "avg_entry_price": round(fill_px, 4)}
        elif side == "sell":
            existing = positions.get(sym)
            held_qty = float(existing["qty"]) if existing else 0.0
            if held_qty > 0 and qty <= held_qty + 1e-6:
                avg_entry = float(existing["avg_entry_price"])
                realized = (fill_px - avg_entry) * qty * multiplier
                state["realized_pnl"] = round(float(state.get("realized_pnl", 0.0)) + realized, 2)
                state["cash"] = round(float(state["cash"]) + notional, 2)
                remaining = held_qty - qty
                if remaining <= 1e-6:
                    positions.pop(sym, None)
                else:
                    positions[sym] = {"qty": round(remaining, 6), "avg_entry_price": avg_entry}
            elif is_opt:
                # Selling option short (covered call validated by RiskEngine)
                state["cash"] = round(float(state["cash"]) + notional, 2)
                if existing and held_qty < 0:
                    abs_old = abs(held_qty)
                    old_avg = float(existing["avg_entry_price"])
                    new_abs = abs_old + qty
                    new_avg = ((abs_old * old_avg * multiplier) + notional) / (new_abs * multiplier)
                    positions[sym] = {"qty": round(-new_abs, 6), "avg_entry_price": round(new_avg, 4)}
                else:
                    positions[sym] = {"qty": round(-qty, 6), "avg_entry_price": round(fill_px, 4)}
            else:
                raise ValueError(f"Cannot sell {qty} {sym}; only holding {held_qty}")
        else:
            raise ValueError(f"Unsupported side: {side}")

        result = OrderResult(
            order_id=order_id,
            symbol=sym,
            side=side,
            qty=qty,
            filled_qty=qty,
            filled_avg_price=fill_px,
            order_type=order_req.order_type,
            time_in_force=order_req.time_in_force,
            status="filled",
            submitted_at=submitted_at,
            limit_price=order_req.limit_price,
            client_order_id=order_req.client_order_id,
        )
        state["orders"].append(result.to_dict())
        self._save_state(state)
        return result

    def cancel_order(self, order_id: str) -> bool:
        state = self._load_state()
        for order in state.get("orders", []):
            if order["order_id"] == order_id and order["status"] in ("new", "accepted", "open"):
                order["status"] = "canceled"
                self._save_state(state)
                return True
        return False

    def step_day(self) -> Dict[str, Any]:
        """Advance the local simulation by 1 trading day and fill eligible limit orders."""
        state = self._load_state()
        cur_idx = int(state.get("current_day_index", self.start_day_index))
        max_idx = len(_TRADING_DATES) - 1
        if cur_idx >= max_idx:
            return {
                "advanced": False,
                "day_index": cur_idx,
                "date": _TRADING_DATES[cur_idx],
                "message": "Already at final simulated trading day.",
            }

        new_idx = cur_idx + 1
        state["current_day_index"] = new_idx
        dt = _TRADING_DATES[new_idx]

        # Fill any open limit orders whose limit price is touched on the new day
        for order in state.get("orders", []):
            if order["status"] not in ("new", "accepted", "open"):
                continue
            sym = order["symbol"]
            if is_option_symbol(sym):
                opt_px = self._price_at(sym, new_idx)
                bar_open, bar_high, bar_low = opt_px, opt_px, opt_px
                multiplier = 100
            else:
                bar = self._get_series(sym)[new_idx]
                bar_open, bar_high, bar_low = bar.open, bar.high, bar.low
                multiplier = 1
            limit_px = order.get("limit_price")
            if limit_px is None:
                continue
            side = order["side"]
            qty = float(order["qty"])
            if side == "buy" and bar_low <= limit_px:
                fill_px = round(min(bar_open, limit_px), 4)
                notional = qty * fill_px * multiplier
                if notional <= float(state["cash"]) + 1e-6:
                    state["cash"] = round(float(state["cash"]) - notional, 2)
                    positions = state.setdefault("positions", {})
                    existing = positions.get(sym)
                    if existing:
                        old_qty = float(existing["qty"])
                        old_avg = float(existing["avg_entry_price"])
                        new_qty = old_qty + qty
                        new_avg = ((old_qty * old_avg * multiplier) + notional) / (new_qty * multiplier)
                        positions[sym] = {"qty": round(new_qty, 6), "avg_entry_price": round(new_avg, 4)}
                    else:
                        positions[sym] = {"qty": round(qty, 6), "avg_entry_price": fill_px}
                    order["status"] = "filled"
                    order["filled_qty"] = qty
                    order["filled_avg_price"] = fill_px
            elif side == "sell" and bar_high >= limit_px:
                positions = state.setdefault("positions", {})
                existing = positions.get(sym)
                held_qty = float(existing["qty"]) if existing else 0.0
                if qty <= held_qty + 1e-6:
                    fill_px = round(max(bar_open, limit_px), 4)
                    avg_entry = float(existing["avg_entry_price"])
                    state["realized_pnl"] = round(
                        float(state.get("realized_pnl", 0.0)) + (fill_px - avg_entry) * qty * multiplier,
                        2,
                    )
                    state["cash"] = round(float(state["cash"]) + qty * fill_px * multiplier, 2)
                    remaining = held_qty - qty
                    if remaining <= 1e-6:
                        positions.pop(sym, None)
                    else:
                        positions[sym] = {"qty": round(remaining, 6), "avg_entry_price": avg_entry}
                    order["status"] = "filled"
                    order["filled_qty"] = qty
                    order["filled_avg_price"] = fill_px

        # Auto-settle any expired option positions at intrinsic value
        positions = state.setdefault("positions", {})
        for sym in list(positions.keys()):
            parsed = parse_occ_symbol(sym)
            if parsed is None:
                continue
            if parsed.expiration < dt:
                pos = positions.pop(sym)
                qty = float(pos["qty"])
                avg_entry = float(pos["avg_entry_price"])
                spot = self._price_at(parsed.underlying, new_idx)
                intrinsic = (
                    max(0.0, spot - parsed.strike)
                    if parsed.option_type == "call"
                    else max(0.0, parsed.strike - spot)
                )
                settlement = intrinsic * qty * 100.0
                realized = (intrinsic - avg_entry) * qty * 100.0
                state["cash"] = round(float(state["cash"]) + settlement, 2)
                state["realized_pnl"] = round(float(state.get("realized_pnl", 0.0)) + realized, 2)

        self._save_state(state)
        acct = self.get_account()
        state = self._load_state()
        state.setdefault("equity_history", []).append(
            {"date": dt, "equity": acct.equity, "cash": acct.cash}
        )
        self._save_state(state)
        return {
            "advanced": True,
            "day_index": new_idx,
            "date": dt,
            "equity": acct.equity,
            "cash": acct.cash,
        }

    def reset(self) -> None:
        """Reset local drill account to initial cash and clear orders/positions."""
        self._save_state(self._default_state())

"""Pure-Python technical indicators for daily bar summaries."""

from __future__ import annotations

import math
import statistics
from typing import Any, Dict, List, Optional, Sequence

from src.models import Bar


def sma(values: Sequence[float], window: int) -> Optional[float]:
    """Simple moving average over the trailing `window` observations."""
    if window <= 0 or len(values) < window:
        return None
    slice_vals = values[-window:]
    return sum(slice_vals) / float(window)


def rsi(closes: Sequence[float], period: int = 14) -> Optional[float]:
    """Wilder-smoothed Relative Strength Index."""
    if period <= 0 or len(closes) < period + 1:
        return None

    deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(d, 0.0) for d in deltas]
    losses = [max(-d, 0.0) for d in deltas]

    avg_gain = sum(gains[:period]) / float(period)
    avg_loss = sum(losses[:period]) / float(period)

    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / float(period)
        avg_loss = (avg_loss * (period - 1) + losses[i]) / float(period)

    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0.0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def pct_return(closes: Sequence[float], lookback: int) -> Optional[float]:
    """Percentage return over `lookback` bars (returned in percent, e.g. 2.5 for +2.5%)."""
    if lookback <= 0 or len(closes) <= lookback:
        return None
    prev = closes[-(lookback + 1)]
    curr = closes[-1]
    if prev <= 0.0:
        return None
    return ((curr - prev) / prev) * 100.0


def annualized_volatility(closes: Sequence[float], window: int = 20) -> Optional[float]:
    """Annualized close-to-close return volatility in percent."""
    if window < 2 or len(closes) < window + 1:
        return None
    sub = closes[-(window + 1):]
    returns: List[float] = []
    for i in range(1, len(sub)):
        if sub[i - 1] <= 0.0:
            return None
        returns.append((sub[i] - sub[i - 1]) / sub[i - 1])
    if len(returns) < 2:
        return None
    stdev = statistics.stdev(returns)
    return stdev * math.sqrt(252.0) * 100.0


def volume_ratio(volumes: Sequence[float], window: int = 20) -> Optional[float]:
    """Latest volume divided by trailing `window`-day average volume."""
    if window <= 0 or len(volumes) < window:
        return None
    avg_vol = sum(volumes[-window:]) / float(window)
    if avg_vol <= 0.0:
        return None
    return volumes[-1] / avg_vol


def _round_opt(val: Optional[float], digits: int = 2) -> Optional[float]:
    return round(val, digits) if val is not None else None


def summarize_bars(
    symbol: str,
    bars: Sequence[Bar],
    latest_price: Optional[float] = None,
) -> Dict[str, Any]:
    """Compute a compact technical indicator summary for one symbol."""
    ordered = sorted(bars, key=lambda b: b.timestamp)
    closes = [b.close for b in ordered]
    volumes = [b.volume for b in ordered]
    highs = [b.high for b in ordered]
    lows = [b.low for b in ordered]

    last_close = closes[-1] if closes else None
    price = latest_price if latest_price is not None else last_close

    sma5_val = sma(closes, 5)
    sma20_val = sma(closes, 20)
    price_vs_sma20_pct: Optional[float] = None
    if price is not None and sma20_val is not None and sma20_val > 0:
        price_vs_sma20_pct = ((price - sma20_val) / sma20_val) * 100.0

    high_20d = max(highs[-20:]) if highs else None
    low_20d = min(lows[-20:]) if lows else None

    return {
        "symbol": symbol,
        "bar_count": len(ordered),
        "last_bar_date": ordered[-1].timestamp[:10] if ordered else None,
        "latest_price": _round_opt(price, 2),
        "ret_1d_pct": _round_opt(pct_return(closes, 1), 2),
        "ret_5d_pct": _round_opt(pct_return(closes, 5), 2),
        "ret_20d_pct": _round_opt(pct_return(closes, 20), 2),
        "sma5": _round_opt(sma5_val, 2),
        "sma20": _round_opt(sma20_val, 2),
        "price_vs_sma20_pct": _round_opt(price_vs_sma20_pct, 2),
        "rsi14": _round_opt(rsi(closes, 14), 2),
        "vol_20d_ann_pct": _round_opt(annualized_volatility(closes, 20), 2),
        "volume_ratio_20d": _round_opt(volume_ratio(volumes, 20), 2),
        "high_20d": _round_opt(high_20d, 2),
        "low_20d": _round_opt(low_20d, 2),
    }

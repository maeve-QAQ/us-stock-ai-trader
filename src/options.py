"""OCC option symbol parsing/formatting and Black-Scholes pricing + Greeks."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Dict, Optional

OCC_PATTERN = re.compile(r"^([A-Z]{1,6})(\d{6})([CP])(\d{8})$")


@dataclass(frozen=True)
class ParsedOption:
    """Decoded OCC option contract specification."""

    symbol: str
    underlying: str
    expiration: str  # YYYY-MM-DD
    option_type: str  # "call" or "put"
    strike: float
    multiplier: int = 100


def is_option_symbol(symbol: str) -> bool:
    """Return True if `symbol` matches standard OCC option format."""
    return bool(OCC_PATTERN.match(symbol.strip().upper()))


def parse_occ_symbol(symbol: str) -> Optional[ParsedOption]:
    """Parse an OCC option symbol like NVDA261218C00145000."""
    sym = symbol.strip().upper()
    match = OCC_PATTERN.match(sym)
    if not match:
        return None
    underlying, yymmdd, cp_flag, strike_raw = match.groups()
    yy = int(yymmdd[0:2])
    mm = int(yymmdd[2:4])
    dd = int(yymmdd[4:6])
    year = 2000 + yy
    try:
        exp_date = date(year, mm, dd).isoformat()
    except ValueError:
        return None
    strike = int(strike_raw) / 1000.0
    option_type = "call" if cp_flag == "C" else "put"
    return ParsedOption(
        symbol=sym,
        underlying=underlying,
        expiration=exp_date,
        option_type=option_type,
        strike=strike,
        multiplier=100,
    )


def format_occ_symbol(
    underlying: str,
    expiration: str,
    option_type: str,
    strike: float,
) -> str:
    """Build an OCC symbol from underlying, YYYY-MM-DD expiration, call/put, and strike."""
    dt = date.fromisoformat(expiration[:10])
    yymmdd = dt.strftime("%y%m%d")
    cp_flag = "C" if option_type.strip().lower().startswith("c") else "P"
    strike_int = int(round(float(strike) * 1000))
    return f"{underlying.strip().upper()}{yymmdd}{cp_flag}{strike_int:08d}"


def days_to_expiration(expiration: str, as_of_date: str) -> int:
    """Calendar days from `as_of_date` (YYYY-MM-DD) to `expiration` (YYYY-MM-DD)."""
    exp_d = date.fromisoformat(expiration[:10])
    cur_d = date.fromisoformat(as_of_date[:10])
    return (exp_d - cur_d).days


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def black_scholes_price_and_greeks(
    spot: float,
    strike: float,
    t_years: float,
    r: float,
    iv: float,
    option_type: str,
) -> Dict[str, float]:
    """Compute European Black-Scholes option price and Greeks.

    Returns dict with keys: price, delta, gamma, theta (per calendar day), vega (per 1% IV).
    """
    is_call = option_type.strip().lower().startswith("c")
    spot = max(float(spot), 1e-6)
    strike = max(float(strike), 1e-6)

    if t_years <= 0.0 or iv <= 0.0:
        intrinsic = max(0.0, spot - strike) if is_call else max(0.0, strike - spot)
        if is_call:
            delta = 1.0 if spot > strike else (0.5 if spot == strike else 0.0)
        else:
            delta = -1.0 if spot < strike else (-0.5 if spot == strike else 0.0)
        return {
            "price": round(intrinsic, 4),
            "delta": round(delta, 4),
            "gamma": 0.0,
            "theta": 0.0,
            "vega": 0.0,
        }

    sqrt_t = math.sqrt(t_years)
    vol_sqrt_t = iv * sqrt_t
    d1 = (math.log(spot / strike) + (r + 0.5 * iv * iv) * t_years) / vol_sqrt_t
    d2 = d1 - vol_sqrt_t

    nd1 = _norm_cdf(d1)
    nd2 = _norm_cdf(d2)
    n_neg_d1 = _norm_cdf(-d1)
    n_neg_d2 = _norm_cdf(-d2)
    pdf_d1 = _norm_pdf(d1)
    disc = math.exp(-r * t_years)

    if is_call:
        price = spot * nd1 - strike * disc * nd2
        delta = nd1
        theta_annual = (
            -(spot * pdf_d1 * iv) / (2.0 * sqrt_t)
            - r * strike * disc * nd2
        )
    else:
        price = strike * disc * n_neg_d2 - spot * n_neg_d1
        delta = nd1 - 1.0
        theta_annual = (
            -(spot * pdf_d1 * iv) / (2.0 * sqrt_t)
            + r * strike * disc * n_neg_d2
        )

    gamma = pdf_d1 / (spot * vol_sqrt_t)
    vega_per_1pct = (spot * pdf_d1 * sqrt_t) / 100.0
    theta_per_day = theta_annual / 365.0

    return {
        "price": round(max(price, 0.0), 4),
        "delta": round(delta, 4),
        "gamma": round(gamma, 6),
        "theta": round(theta_per_day, 4),
        "vega": round(vega_per_1pct, 4),
    }

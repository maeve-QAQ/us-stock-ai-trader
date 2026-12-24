"""Data models for accounts, market data, orders, and AI trade plans."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Account:
    """Brokerage account summary."""

    cash: float
    equity: float
    buying_power: float
    portfolio_value: float
    currency: str = "USD"
    status: str = "ACTIVE"
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    broker: str = "local"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Position:
    """Open equity or option position."""

    symbol: str
    qty: float
    avg_entry_price: float
    current_price: float
    market_value: float
    unrealized_pl: float
    unrealized_plpc: float
    asset_class: str = "us_equity"
    multiplier: int = 1

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class OptionQuote:
    """Option contract quote and Greeks."""

    symbol: str
    underlying: str
    expiration: str
    option_type: str  # "call" or "put"
    strike: float
    multiplier: int = 100
    bid: float = 0.0
    ask: float = 0.0
    mid: float = 0.0
    last: float = 0.0
    iv: float = 0.0
    delta: float = 0.0
    gamma: float = 0.0
    theta: float = 0.0
    vega: float = 0.0
    open_interest: int = 0
    dte: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Bar:
    """Daily OHLCV price bar."""

    symbol: str
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class NewsItem:
    """News headline and summary."""

    id: str
    headline: str
    summary: str
    source: str
    created_at: str
    symbols: List[str] = field(default_factory=list)
    url: str = ""
    content: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class EarningsEvent:
    """Upcoming corporate earnings release event."""

    symbol: str
    date: str  # YYYY-MM-DD
    session: str  # "BMO", "AMC", "INTRADAY", or "TBD"
    days_until: int
    eps_forecast: Optional[float] = None
    revenue_forecast: Optional[float] = None
    is_held: bool = False
    source: str = "tradingview"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EarningsEvent":
        eps_raw = data.get("eps_forecast")
        rev_raw = data.get("revenue_forecast")
        return cls(
            symbol=str(data.get("symbol", "")).strip().upper(),
            date=str(data.get("date", "")).strip(),
            session=str(data.get("session", "TBD")).strip() or "TBD",
            days_until=int(data.get("days_until", 0)),
            eps_forecast=float(eps_raw) if eps_raw is not None else None,
            revenue_forecast=float(rev_raw) if rev_raw is not None else None,
            is_held=bool(data.get("is_held", False)),
            source=str(data.get("source", "tradingview")).strip(),
        )


@dataclass
class MacroEvent:
    """Upcoming macroeconomic release or central bank event."""

    date: str  # YYYY-MM-DD
    time_et: str
    title: str
    category: str
    impact: str  # "HIGH" or "MEDIUM"
    days_until: int
    forecast: str = ""
    previous: str = ""
    actual: str = ""
    source: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MacroEvent":
        return cls(
            date=str(data.get("date", "")).strip(),
            time_et=str(data.get("time_et", "")).strip(),
            title=str(data.get("title", "")).strip(),
            category=str(data.get("category", "MACRO")).strip(),
            impact=str(data.get("impact", "MEDIUM")).strip(),
            days_until=int(data.get("days_until", 0)),
            forecast=str(data.get("forecast", "")).strip(),
            previous=str(data.get("previous", "")).strip(),
            actual=str(data.get("actual", "")).strip(),
            source=str(data.get("source", "")).strip(),
        )


@dataclass
class FundamentalSnapshot:
    """Structured company fundamental metrics (valuation, growth, margins, cash flow, balance sheet)."""

    symbol: str
    name: str = ""
    sector: str = ""
    industry: str = ""
    source: str = "tradingview"
    as_of_price: Optional[float] = None
    # Valuation
    market_cap: Optional[float] = None
    enterprise_value: Optional[float] = None
    pe_ttm: Optional[float] = None
    peg_ttm: Optional[float] = None
    ps_ttm: Optional[float] = None
    ev_ebitda_ttm: Optional[float] = None
    pb_fq: Optional[float] = None
    price_fcf_ttm: Optional[float] = None
    dividend_yield_pct: Optional[float] = None
    # Growth & Earnings
    revenue_ttm: Optional[float] = None
    revenue_yoy_ttm_pct: Optional[float] = None
    revenue_yoy_fq_pct: Optional[float] = None
    eps_diluted_ttm: Optional[float] = None
    eps_yoy_ttm_pct: Optional[float] = None
    eps_forecast_next_fq: Optional[float] = None
    revenue_forecast_next_fq: Optional[float] = None
    # Profitability & Returns
    gross_margin_ttm_pct: Optional[float] = None
    operating_margin_ttm_pct: Optional[float] = None
    net_margin_ttm_pct: Optional[float] = None
    roe_pct: Optional[float] = None
    roic_pct: Optional[float] = None
    # Cash Flow & Balance Sheet
    operating_cash_flow_ttm: Optional[float] = None
    capex_ttm: Optional[float] = None
    free_cash_flow_ttm: Optional[float] = None
    cash_and_st_inv_fq: Optional[float] = None
    total_debt_fq: Optional[float] = None
    net_cash_fq: Optional[float] = None
    debt_to_equity_fq: Optional[float] = None
    current_ratio_fq: Optional[float] = None
    # Street Consensus
    price_target_avg: Optional[float] = None
    price_target_upside_pct: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FundamentalSnapshot":
        known = cls.__dataclass_fields__.keys()
        filtered = {k: data.get(k) for k in known if k in data}
        filtered["symbol"] = str(filtered.get("symbol", "")).strip().upper()
        return cls(**filtered)


@dataclass
class MarketClock:
    """Market open/close status."""

    timestamp: str
    is_open: bool
    next_open: str = ""
    next_close: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class OrderRequest:
    """Normalized order request sent to a broker."""

    symbol: str
    side: str  # "buy" or "sell"
    qty: float
    order_type: str = "market"  # "market" or "limit"
    time_in_force: str = "day"  # "day" or "gtc"
    limit_price: Optional[float] = None
    client_order_id: Optional[str] = None
    asset_class: str = "us_equity"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class OrderResult:
    """Order status returned by a broker."""

    order_id: str
    symbol: str
    side: str
    qty: float
    filled_qty: float
    filled_avg_price: Optional[float]
    order_type: str
    time_in_force: str
    status: str
    submitted_at: str
    limit_price: Optional[float] = None
    client_order_id: Optional[str] = None
    asset_class: str = "us_equity"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TradeDecision:
    """Single AI decision item inside a DecisionPlan."""

    symbol: str
    action: str  # "buy", "sell", or "hold"
    order_type: str = "market"
    qty: Optional[float] = None
    notional_usd: Optional[float] = None
    limit_price: Optional[float] = None
    time_in_force: str = "day"
    confidence: Optional[float] = None
    thesis: str = ""
    invalidation: str = ""

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TradeDecision":
        symbol = str(data.get("symbol", "")).strip().upper()
        action = str(data.get("action", "hold")).strip().lower()
        order_type = str(data.get("order_type", "market")).strip().lower()
        time_in_force = str(data.get("time_in_force", "day")).strip().lower()
        qty_raw = data.get("qty")
        notional_raw = data.get("notional_usd")
        limit_raw = data.get("limit_price")
        conf_raw = data.get("confidence")
        return cls(
            symbol=symbol,
            action=action,
            order_type=order_type,
            qty=float(qty_raw) if qty_raw is not None else None,
            notional_usd=float(notional_raw) if notional_raw is not None else None,
            limit_price=float(limit_raw) if limit_raw is not None else None,
            time_in_force=time_in_force,
            confidence=float(conf_raw) if conf_raw is not None else None,
            thesis=str(data.get("thesis", "")).strip(),
            invalidation=str(data.get("invalidation", "")).strip(),
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DecisionPlan:
    """AI decision plan parsed from JSON."""

    as_of: str = ""
    market_view: str = ""
    decisions: List[TradeDecision] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DecisionPlan":
        raw_decisions = data.get("decisions", [])
        if not isinstance(raw_decisions, list):
            raise ValueError("'decisions' must be a JSON list.")
        return cls(
            as_of=str(data.get("as_of", "")).strip(),
            market_view=str(data.get("market_view", "")).strip(),
            decisions=[TradeDecision.from_dict(item) for item in raw_decisions],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "as_of": self.as_of,
            "market_view": self.market_view,
            "decisions": [d.to_dict() for d in self.decisions],
        }


@dataclass
class RiskCheckResult:
    """Result of evaluating a single TradeDecision against risk rules."""

    approved: bool
    reasons: List[str] = field(default_factory=list)
    estimated_notional: float = 0.0
    resolved_qty: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

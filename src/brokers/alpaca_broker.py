"""Alpaca Paper Trading REST API client using Python stdlib only."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

from src.brokers.base import Broker
from src.market_intel import clean_text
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
from src.options import days_to_expiration, is_option_symbol


class AlpacaAPIError(RuntimeError):
    """Raised when Alpaca returns an HTTP error or invalid response."""

    def __init__(self, status_code: int, message: str, endpoint: str = "") -> None:
        self.status_code = status_code
        self.message = message
        self.endpoint = endpoint
        super().__init__(f"Alpaca API error ({status_code}) on {endpoint}: {message}")


def _to_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    return float(val)


class AlpacaPaperBroker(Broker):
    """Broker backed by Alpaca's Paper Trading API (hard-locked to paper host)."""

    ALLOWED_PAPER_HOST = "paper-api.alpaca.markets"

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        paper_base_url: str = "https://paper-api.alpaca.markets",
        data_base_url: str = "https://data.alpaca.markets",
        data_feed: str = "iex",
        options_feed: str = "indicative",
        timeout: int = 20,
    ) -> None:
        parsed = urllib.parse.urlparse(paper_base_url.strip())
        if parsed.scheme != "https" or parsed.netloc.lower() != self.ALLOWED_PAPER_HOST:
            raise ValueError(
                f"Refusing non-paper Alpaca URL '{paper_base_url}'. "
                f"Only https://{self.ALLOWED_PAPER_HOST} is permitted."
            )
        if not api_key or not api_secret:
            raise ValueError(
                "Missing ALPACA_API_KEY or ALPACA_API_SECRET. "
                "Copy .env.example to .env and fill in your Alpaca Paper API keys."
            )
        self.api_key = api_key
        self.api_secret = api_secret
        self.paper_base_url = paper_base_url.rstrip("/")
        self.data_base_url = data_base_url.rstrip("/")
        self.data_feed = data_feed
        self.options_feed = options_feed
        self.timeout = timeout

    @property
    def name(self) -> str:
        return "alpaca-paper"

    def _request(
        self,
        method: str,
        base_url: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        body: Optional[Dict[str, Any]] = None,
    ) -> Any:
        url = f"{base_url}{path}"
        if params:
            cleaned = {k: v for k, v in params.items() if v is not None}
            if cleaned:
                url = f"{url}?{urllib.parse.urlencode(cleaned)}"

        data_bytes: Optional[bytes] = None
        headers = {
            "APCA-API-KEY-ID": self.api_key,
            "APCA-API-SECRET-KEY": self.api_secret,
            "Accept": "application/json",
            "User-Agent": "us-stock-ai-trader/1.0",
        }
        if body is not None:
            data_bytes = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url=url, data=data_bytes, headers=headers, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            msg = err_body
            try:
                parsed = json.loads(err_body)
                msg = parsed.get("message") or parsed.get("error") or err_body
            except json.JSONDecodeError:
                pass
            raise AlpacaAPIError(exc.code, str(msg), path) from exc
        except urllib.error.URLError as exc:
            raise AlpacaAPIError(0, f"Network error: {exc.reason}", path) from exc

    def get_account(self) -> Account:
        data = self._request("GET", self.paper_base_url, "/v2/account")
        return Account(
            cash=round(_to_float(data.get("cash")), 2),
            equity=round(_to_float(data.get("equity")), 2),
            buying_power=round(_to_float(data.get("buying_power")), 2),
            portfolio_value=round(_to_float(data.get("portfolio_value", data.get("equity"))), 2),
            currency=str(data.get("currency", "USD")),
            status=str(data.get("status", "UNKNOWN")),
            broker=self.name,
        )

    def get_positions(self) -> List[Position]:
        data = self._request("GET", self.paper_base_url, "/v2/positions")
        positions: List[Position] = []
        for item in data or []:
            sym = str(item.get("symbol", "")).upper()
            raw_asset = str(item.get("asset_class", "")).lower()
            asset_class = "us_option" if raw_asset == "us_option" or is_option_symbol(sym) else "us_equity"
            multiplier = 100 if asset_class == "us_option" else 1
            positions.append(
                Position(
                    symbol=sym,
                    qty=_to_float(item.get("qty")),
                    avg_entry_price=_to_float(item.get("avg_entry_price")),
                    current_price=_to_float(item.get("current_price")),
                    market_value=round(_to_float(item.get("market_value")), 2),
                    unrealized_pl=round(_to_float(item.get("unrealized_pl")), 2),
                    unrealized_plpc=round(_to_float(item.get("unrealized_plpc")) * 100.0, 2),
                    asset_class=asset_class,
                    multiplier=multiplier,
                )
            )
        return sorted(positions, key=lambda p: p.symbol)

    @staticmethod
    def _parse_order(item: Dict[str, Any]) -> OrderResult:
        filled_avg = item.get("filled_avg_price")
        limit_px = item.get("limit_price")
        return OrderResult(
            order_id=str(item.get("id", "")),
            symbol=str(item.get("symbol", "")).upper(),
            side=str(item.get("side", "")).lower(),
            qty=_to_float(item.get("qty")),
            filled_qty=_to_float(item.get("filled_qty")),
            filled_avg_price=float(filled_avg) if filled_avg is not None else None,
            order_type=str(item.get("type", "")).lower(),
            time_in_force=str(item.get("time_in_force", "")).lower(),
            status=str(item.get("status", "")).lower(),
            submitted_at=str(item.get("submitted_at", "")),
            limit_price=float(limit_px) if limit_px is not None else None,
            client_order_id=item.get("client_order_id"),
        )

    def get_orders(self, status: str = "open") -> List[OrderResult]:
        data = self._request(
            "GET",
            self.paper_base_url,
            "/v2/orders",
            params={"status": status, "limit": 50, "direction": "desc"},
        )
        return [self._parse_order(item) for item in (data or [])]

    def get_clock(self) -> MarketClock:
        data = self._request("GET", self.paper_base_url, "/v2/clock")
        return MarketClock(
            timestamp=str(data.get("timestamp", "")),
            is_open=bool(data.get("is_open", False)),
            next_open=str(data.get("next_open", "")),
            next_close=str(data.get("next_close", "")),
        )

    def get_bars(self, symbols: Sequence[str], limit: int = 30) -> Dict[str, List[Bar]]:
        syms = [s.upper() for s in symbols if s.strip()]
        if not syms:
            return {}
        # Pass an explicit start date so Alpaca returns historical bars outside market hours
        lookback_days = max(limit * 2 + 15, 50)
        start_iso = (datetime.now(timezone.utc) - timedelta(days=lookback_days)).strftime("%Y-%m-%dT00:00:00Z")
        out: Dict[str, List[Bar]] = {s: [] for s in syms}
        page_token: Optional[str] = None
        for _ in range(10):
            params: Dict[str, Any] = {
                "symbols": ",".join(syms),
                "timeframe": "1Day",
                "start": start_iso,
                "adjustment": "split",
                "feed": self.data_feed,
                "limit": 10000,
            }
            if page_token:
                params["page_token"] = page_token
            data = self._request(
                "GET",
                self.data_base_url,
                "/v2/stocks/bars",
                params=params,
            )
            raw_bars = data.get("bars", {}) if isinstance(data, dict) else {}
            for sym, items in raw_bars.items():
                sym_u = sym.upper()
                out.setdefault(sym_u, [])
                for b in (items or []):
                    out[sym_u].append(
                        Bar(
                            symbol=sym_u,
                            timestamp=str(b.get("t", "")),
                            open=float(b.get("o", 0.0)),
                            high=float(b.get("h", 0.0)),
                            low=float(b.get("l", 0.0)),
                            close=float(b.get("c", 0.0)),
                            volume=float(b.get("v", 0.0)),
                        )
                    )
            page_token = data.get("next_page_token") if isinstance(data, dict) else None
            if not page_token:
                break

        for sym_u in out:
            out[sym_u] = out[sym_u][-limit:]
        return out

    def get_latest_prices(self, symbols: Sequence[str]) -> Dict[str, float]:
        syms = [s.upper() for s in symbols if s.strip()]
        if not syms:
            return {}
        equity_syms = [s for s in syms if not is_option_symbol(s)]
        option_syms = [s for s in syms if is_option_symbol(s)]
        prices: Dict[str, float] = {}

        if equity_syms:
            try:
                data = self._request(
                    "GET",
                    self.data_base_url,
                    "/v2/stocks/snapshots",
                    params={"symbols": ",".join(equity_syms), "feed": self.data_feed},
                )
                if isinstance(data, dict):
                    for sym, snap in data.items():
                        if not isinstance(snap, dict):
                            continue
                        latest_trade = snap.get("latestTrade") or {}
                        daily_bar = snap.get("dailyBar") or {}
                        prev_bar = snap.get("prevDailyBar") or {}
                        px = latest_trade.get("p") or daily_bar.get("c") or prev_bar.get("c")
                        if px is not None:
                            prices[sym.upper()] = round(float(px), 4)
            except AlpacaAPIError:
                pass

            missing = [s for s in equity_syms if s not in prices]
            if missing:
                bars = self.get_bars(missing, limit=2)
                for sym in missing:
                    if bars.get(sym):
                        prices[sym] = round(bars[sym][-1].close, 4)

        if option_syms:
            try:
                opt_data = self._request(
                    "GET",
                    self.data_base_url,
                    "/v1beta1/options/snapshots",
                    params={"symbols": ",".join(option_syms), "feed": self.options_feed},
                )
                snaps = opt_data.get("snapshots", opt_data) if isinstance(opt_data, dict) else {}
                for sym, snap in (snaps or {}).items():
                    if not isinstance(snap, dict):
                        continue
                    quote = snap.get("latestQuote") or {}
                    trade = snap.get("latestTrade") or {}
                    bid = _to_float(quote.get("bp"), 0.0)
                    ask = _to_float(quote.get("ap"), 0.0)
                    mid = (bid + ask) / 2.0 if bid > 0 and ask > 0 else 0.0
                    px = mid if mid > 0 else _to_float(trade.get("p"), 0.0)
                    if px > 0:
                        prices[sym.upper()] = round(px, 4)
            except AlpacaAPIError:
                pass

        return prices

    def get_news(self, symbols: Sequence[str], limit: int = 15, include_content: bool = True) -> List[NewsItem]:
        syms = [s.upper() for s in symbols if s.strip()]
        if not syms:
            return []
        params: Dict[str, Any] = {"symbols": ",".join(syms), "limit": limit, "sort": "desc"}
        if include_content:
            params["include_content"] = "true"
        data = self._request(
            "GET",
            self.data_base_url,
            "/v1beta1/news",
            params=params,
        )
        items: List[NewsItem] = []
        for raw in (data.get("news") or []):
            items.append(
                NewsItem(
                    id=str(raw.get("id", "")),
                    headline=clean_text(str(raw.get("headline", ""))),
                    summary=clean_text(str(raw.get("summary", ""))),
                    source=str(raw.get("source", "")),
                    created_at=str(raw.get("created_at", "")),
                    symbols=[str(s).upper() for s in (raw.get("symbols") or [])],
                    url=str(raw.get("url", "")),
                    content=clean_text(str(raw.get("content", ""))),
                )
            )
        return items

    def submit_order(self, order_req: OrderRequest) -> OrderResult:
        sym = order_req.symbol.upper()
        is_opt = order_req.asset_class == "us_option" or is_option_symbol(sym)
        qty_val: Any = order_req.qty
        if is_opt:
            if abs(order_req.qty - round(order_req.qty)) > 1e-6 or order_req.qty < 1:
                raise ValueError(f"Option order qty must be a positive whole integer, got {order_req.qty}.")
            if order_req.time_in_force.lower() != "day":
                raise ValueError("Alpaca option orders require time_in_force='day'.")
            qty_val = int(round(order_req.qty))

        payload: Dict[str, Any] = {
            "symbol": sym,
            "qty": str(qty_val),
            "side": order_req.side.lower(),
            "type": order_req.order_type.lower(),
            "time_in_force": order_req.time_in_force.lower(),
        }
        if order_req.order_type.lower() == "limit" and order_req.limit_price is not None:
            payload["limit_price"] = str(round(order_req.limit_price, 2))
        if order_req.client_order_id:
            payload["client_order_id"] = order_req.client_order_id

        data = self._request("POST", self.paper_base_url, "/v2/orders", body=payload)
        return self._parse_order(data)

    def cancel_order(self, order_id: str) -> bool:
        try:
            self._request("DELETE", self.paper_base_url, f"/v2/orders/{order_id}")
            return True
        except AlpacaAPIError as exc:
            if exc.status_code in (404, 422):
                return False
            raise

    def get_option_chain(
        self,
        underlying: str,
        min_dte: int = 7,
        max_dte: int = 60,
    ) -> List[OptionQuote]:
        sym = underlying.strip().upper()
        today = datetime.now(timezone.utc).date()
        exp_gte = (today + timedelta(days=max(0, min_dte))).isoformat()
        exp_lte = (today + timedelta(days=max(min_dte, max_dte))).isoformat()

        strike_filters: Dict[str, Any] = {}
        try:
            spot_map = self.get_latest_prices([sym])
            spot = spot_map.get(sym, 0.0)
            if spot > 0:
                strike_filters["strike_price_gte"] = str(round(spot * 0.80, 2))
                strike_filters["strike_price_lte"] = str(round(spot * 1.20, 2))
        except AlpacaAPIError:
            pass

        contracts_resp = self._request(
            "GET",
            self.paper_base_url,
            "/v2/options/contracts",
            params={
                "underlying_symbols": sym,
                "status": "active",
                "expiration_date_gte": exp_gte,
                "expiration_date_lte": exp_lte,
                **strike_filters,
                "limit": 100,
            },
        )
        contracts = contracts_resp.get("option_contracts", []) if isinstance(contracts_resp, dict) else []

        snapshots: Dict[str, Any] = {}
        try:
            snap_resp = self._request(
                "GET",
                self.data_base_url,
                f"/v1beta1/options/snapshots/{sym}",
                params={
                    "feed": self.options_feed,
                    "expiration_date_gte": exp_gte,
                    "expiration_date_lte": exp_lte,
                    **strike_filters,
                    "limit": 100,
                },
            )
            if isinstance(snap_resp, dict):
                snapshots = snap_resp.get("snapshots", snap_resp) or {}
        except AlpacaAPIError:
            snapshots = {}

        # Fetch any remaining contract snapshots explicitly by OCC symbols if needed
        missing_occ = [
            str(c.get("symbol", "")).upper()
            for c in contracts
            if c.get("symbol") and str(c.get("symbol", "")).upper() not in snapshots
        ]
        for i in range(0, len(missing_occ), 50):
            chunk = missing_occ[i : i + 50]
            try:
                chunk_resp = self._request(
                    "GET",
                    self.data_base_url,
                    "/v1beta1/options/snapshots",
                    params={"symbols": ",".join(chunk), "feed": self.options_feed},
                )
                if isinstance(chunk_resp, dict):
                    snapshots.update(chunk_resp.get("snapshots", chunk_resp) or {})
            except AlpacaAPIError:
                break

        today_iso = today.isoformat()
        quotes: List[OptionQuote] = []
        for c in contracts:
            occ = str(c.get("symbol", "")).upper()
            if not occ:
                continue
            exp_date = str(c.get("expiration_date", ""))[:10]
            opt_type = str(c.get("type", "call")).lower()
            strike = _to_float(c.get("strike_price"), 0.0)
            close_px = _to_float(c.get("close_price"), 0.0)
            oi = int(_to_float(c.get("open_interest"), 0.0))

            snap = snapshots.get(occ, {}) if isinstance(snapshots, dict) else {}
            quote = snap.get("latestQuote") or {}
            trade = snap.get("latestTrade") or {}
            greeks = snap.get("greeks") or {}

            bid = _to_float(quote.get("bp"), 0.0)
            ask = _to_float(quote.get("ap"), 0.0)
            last_px = _to_float(trade.get("p"), close_px)
            mid = round((bid + ask) / 2.0, 2) if bid > 0 and ask > 0 else round(last_px, 2)
            dte = days_to_expiration(exp_date, today_iso) if exp_date else 0

            quotes.append(
                OptionQuote(
                    symbol=occ,
                    underlying=sym,
                    expiration=exp_date,
                    option_type=opt_type,
                    strike=strike,
                    multiplier=int(_to_float(c.get("size"), 100)),
                    bid=round(bid, 2),
                    ask=round(ask, 2),
                    mid=mid,
                    last=round(last_px, 2),
                    iv=round(_to_float(snap.get("impliedVolatility"), 0.0), 4),
                    delta=round(_to_float(greeks.get("delta"), 0.0), 4),
                    gamma=round(_to_float(greeks.get("gamma"), 0.0), 6),
                    theta=round(_to_float(greeks.get("theta"), 0.0), 4),
                    vega=round(_to_float(greeks.get("vega"), 0.0), 4),
                    open_interest=oi,
                    dte=dte,
                )
            )
        return sorted(quotes, key=lambda q: (q.expiration, q.strike, q.option_type))

"""Unit and integration tests for US Stock AI Paper Trader."""

from __future__ import annotations

import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import trader
from src.brokers.alpaca_broker import AlpacaAPIError, AlpacaPaperBroker
from src.brokers.local_broker import LocalDrillBroker
from src.config import DEFAULT_CONFIG
from src.indicators import annualized_volatility, pct_return, rsi, sma, summarize_bars, volume_ratio
from src.journal import count_broker_today_orders
from src.models import (
    Account,
    Bar,
    DecisionPlan,
    MarketClock,
    OptionQuote,
    OrderRequest,
    OrderResult,
    Position,
    TradeDecision,
)
from src.options import (
    black_scholes_price_and_greeks,
    days_to_expiration,
    format_occ_symbol,
    is_option_symbol,
    parse_occ_symbol,
)
from src.risk import RiskEngine


class IndicatorTests(unittest.TestCase):
    def test_sma_and_returns(self) -> None:
        closes = [100.0, 102.0, 104.0, 106.0, 108.0, 110.0]
        self.assertAlmostEqual(sma(closes, 3), 108.0)
        self.assertIsNone(sma(closes, 10))
        self.assertAlmostEqual(pct_return(closes, 1), ((110.0 - 108.0) / 108.0) * 100.0)
        self.assertAlmostEqual(pct_return(closes, 5), 10.0)
        self.assertIsNone(pct_return(closes, 6))

    def test_rsi_trending_up_and_down(self) -> None:
        up = [float(100 + i) for i in range(20)]
        self.assertAlmostEqual(rsi(up, 14), 100.0)
        down = [float(200 - i) for i in range(20)]
        self.assertAlmostEqual(rsi(down, 14), 0.0)
        self.assertIsNone(rsi([100.0, 101.0], 14))

    def test_volatility_and_volume_ratio(self) -> None:
        closes = [100.0 + (i % 3) * 2.0 for i in range(25)]
        vol = annualized_volatility(closes, window=20)
        self.assertIsNotNone(vol)
        self.assertGreater(vol, 0.0)

        volumes = [1000.0] * 19 + [2500.0]
        vr = volume_ratio(volumes, window=20)
        # avg is (19*1000 + 2500)/20 = 1075 -> 2500/1075 ~= 2.3256
        self.assertIsNotNone(vr)
        self.assertAlmostEqual(vr, 2500.0 / 1075.0, places=4)

    def test_summarize_bars(self) -> None:
        bars = [
            Bar("AAPL", f"2026-11-{i+1:02d}T21:00:00Z", 100 + i, 102 + i, 99 + i, 101 + i, 1_000_000)
            for i in range(25)
        ]
        summary = summarize_bars("AAPL", bars, latest_price=126.0)
        self.assertEqual(summary["symbol"], "AAPL")
        self.assertEqual(summary["latest_price"], 126.0)
        self.assertIsNotNone(summary["sma20"])
        self.assertIsNotNone(summary["rsi14"])


class RiskEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.risk_cfg = {
            "max_position_pct": 0.20,
            "min_cash_pct": 0.15,
            "max_order_notional_usd": 15000.0,
            "max_open_positions": 3,
            "max_daily_orders": 3,
            "allow_short": False,
            "enforce_watchlist": True,
        }
        self.watchlist = ["AAPL", "MSFT", "NVDA", "SPY"]
        self.engine = RiskEngine(self.risk_cfg, self.watchlist, require_market_open=True)
        self.account = Account(cash=100000.0, equity=100000.0, buying_power=100000.0, portfolio_value=100000.0)
        self.clock_open = MarketClock(timestamp="2026-12-15T15:00:00Z", is_open=True)
        self.prices = {"AAPL": 200.0, "MSFT": 400.0, "NVDA": 100.0, "SPY": 500.0, "GME": 25.0}

    def test_market_closed_and_after_hours_override(self) -> None:
        closed = MarketClock(timestamp="2026-12-15T22:00:00Z", is_open=False)
        plan = DecisionPlan(decisions=[TradeDecision(symbol="AAPL", action="buy", qty=10)])
        res = self.engine.evaluate_plan(plan, self.account, [], [], self.prices, closed, 0, allow_after_hours=False)
        self.assertFalse(res[0][2].approved)
        self.assertTrue(any("closed" in r.lower() for r in res[0][2].reasons))

        res_ok = self.engine.evaluate_plan(plan, self.account, [], [], self.prices, closed, 0, allow_after_hours=True)
        self.assertTrue(res_ok[0][2].approved)

    def test_watchlist_short_and_notional_limits(self) -> None:
        plan = DecisionPlan(
            decisions=[
                TradeDecision(symbol="GME", action="buy", qty=10),  # not in watchlist
                TradeDecision(symbol="AAPL", action="sell", qty=5),  # no position -> short rejected
                TradeDecision(symbol="AAPL", action="buy", qty=90),  # $18,000 > $15,000 max order
            ]
        )
        res = self.engine.evaluate_plan(plan, self.account, [], [], self.prices, self.clock_open, 0)
        self.assertFalse(res[0][2].approved)
        self.assertFalse(res[1][2].approved)
        self.assertFalse(res[2][2].approved)

    def test_max_position_weight_and_min_cash_and_batch_tracking(self) -> None:
        # Existing position in AAPL worth $16,000 (16%), plus 2 more positions (total 3 == max_open_positions)
        positions = [
            Position("AAPL", 80, 190.0, 200.0, 16000.0, 800.0, 5.26),
            Position("MSFT", 50, 390.0, 400.0, 20000.0, 500.0, 2.56),
            Position("SPY", 80, 490.0, 500.0, 40000.0, 800.0, 2.04),
        ]
        # Cash is 24,000, equity is 100,000
        acct = Account(cash=24000.0, equity=100000.0, buying_power=24000.0, portfolio_value=100000.0)
        plan = DecisionPlan(
            decisions=[
                # Adding 30 AAPL ($6,000) -> $22,000 = 22% > 20% max_position_pct -> rejected
                TradeDecision(symbol="AAPL", action="buy", qty=30),
                # Opening new NVDA -> 4th position > max_open_positions(3) -> rejected
                TradeDecision(symbol="NVDA", action="buy", qty=20),
                # Adding 20 AAPL ($4,000) -> AAPL becomes 20%, cash becomes $20,000 (20% >= 15%) -> approved
                TradeDecision(symbol="AAPL", action="buy", qty=20),
                # Adding 15 MSFT ($6,000) -> cash becomes $14,000 (14% < 15% min_cash_pct) -> rejected by batch state!
                TradeDecision(symbol="MSFT", action="buy", qty=15),
            ]
        )
        res = self.engine.evaluate_plan(plan, acct, positions, [], self.prices, self.clock_open, 0)
        self.assertFalse(res[0][2].approved)
        self.assertFalse(res[1][2].approved)
        self.assertTrue(res[2][2].approved)
        self.assertEqual(res[2][1].qty, 20)
        self.assertFalse(res[3][2].approved)
        self.assertTrue(any("cash reserve" in r.lower() for r in res[3][2].reasons))

    def test_daily_limit_and_duplicate_open_order(self) -> None:
        open_orders = [
            OrderResult("o1", "MSFT", "buy", 5, 0, None, "limit", "day", "accepted", "2026-12-15T14:00:00Z", 390.0)
        ]
        plan = DecisionPlan(
            decisions=[
                TradeDecision(symbol="MSFT", action="buy", qty=5),  # duplicate open buy
                TradeDecision(symbol="AAPL", action="buy", notional_usd=2000),  # daily_count=2 -> ok (becomes 3)
                TradeDecision(symbol="NVDA", action="buy", notional_usd=2000),  # daily_count=3 >= max 3 -> rejected
            ]
        )
        res = self.engine.evaluate_plan(plan, self.account, [], open_orders, self.prices, self.clock_open, 2)
        self.assertFalse(res[0][2].approved)
        self.assertTrue(res[1][2].approved)
        self.assertEqual(res[1][1].qty, 10.0)  # floor(2000 / 200)
        self.assertFalse(res[2][2].approved)

    def test_unlimited_daily_orders_when_none_or_zero(self) -> None:
        base_risk = {
            "max_position_pct": 0.20,
            "min_cash_pct": 0.15,
            "max_order_notional_usd": 15000.0,
            "max_open_positions": 6,
            "allow_short": False,
            "enforce_watchlist": True,
        }
        for val in (None, 0):
            eng = RiskEngine({**base_risk, "max_daily_orders": val}, ["AAPL", "NVDA"])
            plan = DecisionPlan(decisions=[TradeDecision(symbol="AAPL", action="buy", notional_usd=2000)])
            res = eng.evaluate_plan(plan, self.account, [], [], self.prices, self.clock_open, 20)
            self.assertTrue(res[0][2].approved)

    def test_unlimited_open_positions_when_none_or_zero(self) -> None:
        base_risk = {
            "max_position_pct": 0.20,
            "min_cash_pct": 0.15,
            "max_order_notional_usd": 15000.0,
            "max_daily_orders": None,
            "allow_short": False,
            "enforce_watchlist": True,
        }
        existing = [
            Position(f"S{i}", 10, 100.0, 100.0, 1000.0, 0.0, 0.0)
            for i in range(1, 7)
        ]
        prices = {**self.prices, **{f"S{i}": 100.0 for i in range(1, 7)}}
        watchlist = ["NVDA", *[f"S{i}" for i in range(1, 7)]]
        plan = DecisionPlan(decisions=[TradeDecision(symbol="NVDA", action="buy", notional_usd=2000)])
        for val in (None, 0):
            eng = RiskEngine({**base_risk, "max_open_positions": val}, watchlist)
            res = eng.evaluate_plan(plan, self.account, existing, [], prices, self.clock_open, 0)
            self.assertTrue(res[0][2].approved)


class LocalBrokerTests(unittest.TestCase):
    def test_buy_avg_cost_sell_step_and_reset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "local_account.json"
            broker = LocalDrillBroker(state_path=state_path, initial_cash=100000.0, slippage_bps=10.0, start_day_index=25)
            acct0 = broker.get_account()
            self.assertEqual(acct0.cash, 100000.0)
            self.assertEqual(acct0.equity, 100000.0)

            o1 = broker.submit_order(OrderRequest(symbol="NVDA", side="buy", qty=20))
            self.assertEqual(o1.status, "filled")
            self.assertGreater(o1.filled_avg_price, 0.0)

            o2 = broker.submit_order(OrderRequest(symbol="NVDA", side="buy", qty=10))
            self.assertEqual(o2.status, "filled")

            positions = broker.get_positions()
            self.assertEqual(len(positions), 1)
            self.assertEqual(positions[0].qty, 30.0)

            # Partial sell
            o3 = broker.submit_order(OrderRequest(symbol="NVDA", side="sell", qty=15))
            self.assertEqual(o3.status, "filled")
            self.assertEqual(broker.get_positions()[0].qty, 15.0)

            # Step forward 1 day
            step_res = broker.step_day()
            self.assertTrue(step_res["advanced"])
            self.assertEqual(step_res["day_index"], 26)

            # Reset
            broker.reset()
            self.assertEqual(broker.get_positions(), [])
            self.assertEqual(broker.get_account().cash, 100000.0)


class AlpacaBrokerTests(unittest.TestCase):
    def test_rejects_live_url(self) -> None:
        with self.assertRaises(ValueError):
            AlpacaPaperBroker(
                api_key="k",
                api_secret="s",
                paper_base_url="https://api.alpaca.markets",
            )

    def test_mocked_endpoints(self) -> None:
        broker = AlpacaPaperBroker(
            api_key="test_key",
            api_secret="test_secret",
            paper_base_url="https://paper-api.alpaca.markets",
        )

        def fake_request(method: str, base_url: str, path: str, params=None, body=None):
            if path == "/v2/account":
                return {"cash": "85000.5", "equity": "101200.0", "buying_power": "85000.5", "status": "ACTIVE"}
            if path == "/v2/positions":
                return [
                    {
                        "symbol": "NVDA",
                        "qty": "50",
                        "avg_entry_price": "130.0",
                        "current_price": "135.0",
                        "market_value": "6750.0",
                        "unrealized_pl": "250.0",
                        "unrealized_plpc": "0.03846",
                    }
                ]
            if path == "/v2/stocks/bars":
                return {
                    "bars": {
                        "NVDA": [
                            {"t": "2026-12-14T05:00:00Z", "o": 131.0, "h": 134.0, "l": 130.0, "c": 133.5, "v": 100000}
                        ]
                    }
                }
            if path == "/v1beta1/news":
                return {
                    "news": [
                        {
                            "id": 99,
                            "headline": "NVDA rallies",
                            "summary": "Strong demand",
                            "source": "benzinga",
                            "created_at": "2026-12-15T12:00:00Z",
                            "symbols": ["NVDA"],
                        }
                    ]
                }
            if path == "/v2/orders" and method == "POST":
                return {
                    "id": "alp-123",
                    "symbol": body["symbol"],
                    "side": body["side"],
                    "qty": body["qty"],
                    "filled_qty": "0",
                    "type": body["type"],
                    "time_in_force": body["time_in_force"],
                    "status": "accepted",
                    "submitted_at": "2026-12-15T15:00:00Z",
                }
            raise AssertionError(f"Unexpected call: {method} {path}")

        with patch.object(broker, "_request", side_effect=fake_request):
            acct = broker.get_account()
            self.assertEqual(acct.equity, 101200.0)
            pos = broker.get_positions()
            self.assertEqual(pos[0].symbol, "NVDA")
            self.assertAlmostEqual(pos[0].unrealized_plpc, 3.85)
            bars = broker.get_bars(["NVDA"], limit=5)
            self.assertEqual(bars["NVDA"][0].close, 133.5)
            news = broker.get_news(["NVDA"], limit=5)
            self.assertEqual(news[0].headline, "NVDA rallies")
            ord_res = broker.submit_order(OrderRequest(symbol="NVDA", side="buy", qty=10))
            self.assertEqual(ord_res.order_id, "alp-123")

    def test_mocked_options_chain_and_order(self) -> None:
        broker = AlpacaPaperBroker(
            api_key="test_key",
            api_secret="test_secret",
            paper_base_url="https://paper-api.alpaca.markets",
        )

        def fake_request(method: str, base_url: str, path: str, params=None, body=None):
            if path == "/v2/stocks/snapshots":
                return {"NVDA": {"latestTrade": {"p": 144.0}}}
            if path == "/v2/options/contracts":
                return {
                    "option_contracts": [
                        {
                            "symbol": "NVDA261218C00145000",
                            "expiration_date": "2026-12-18",
                            "type": "call",
                            "strike_price": "145",
                            "size": "100",
                            "open_interest": "1200",
                            "close_price": "5.2",
                        }
                    ]
                }
            if path == "/v1beta1/options/snapshots/NVDA":
                return {
                    "snapshots": {
                        "NVDA261218C00145000": {
                            "latestQuote": {"bp": 5.1, "ap": 5.3},
                            "latestTrade": {"p": 5.2},
                            "impliedVolatility": 0.42,
                            "greeks": {"delta": 0.52, "gamma": 0.04, "theta": -0.08, "vega": 0.14},
                        }
                    }
                }
            if path == "/v2/orders" and method == "POST":
                return {
                    "id": "alp-opt-1",
                    "symbol": body["symbol"],
                    "side": body["side"],
                    "qty": body["qty"],
                    "filled_qty": "0",
                    "type": body["type"],
                    "time_in_force": body["time_in_force"],
                    "status": "accepted",
                    "submitted_at": "2026-12-15T15:00:00Z",
                }
            raise AssertionError(f"Unexpected call: {method} {path}")

        with patch.object(broker, "_request", side_effect=fake_request):
            chain = broker.get_option_chain("NVDA", min_dte=1, max_dte=60)
            self.assertEqual(len(chain), 1)
            self.assertEqual(chain[0].mid, 5.2)
            self.assertAlmostEqual(chain[0].delta, 0.52)
            ord_res = broker.submit_order(
                OrderRequest(symbol="NVDA261218C00145000", side="buy", qty=2, asset_class="us_option")
            )
            self.assertEqual(ord_res.order_id, "alp-opt-1")
            with self.assertRaises(ValueError):
                broker.submit_order(
                    OrderRequest(
                        symbol="NVDA261218C00145000",
                        side="buy",
                        qty=1,
                        time_in_force="gtc",
                        asset_class="us_option",
                    )
                )

    def test_bars_pagination(self) -> None:
        broker = AlpacaPaperBroker(
            api_key="test_key",
            api_secret="test_secret",
            paper_base_url="https://paper-api.alpaca.markets",
        )

        def fake_request(method: str, base_url: str, path: str, params=None, body=None):
            if path != "/v2/stocks/bars":
                raise AssertionError(f"Unexpected path {path}")
            token = (params or {}).get("page_token")
            if token is None:
                return {
                    "bars": {
                        "AAPL": [{"t": "2026-12-11T05:00:00Z", "o": 100, "h": 101, "l": 99, "c": 100.5, "v": 10}],
                    },
                    "next_page_token": "page2",
                }
            return {
                "bars": {
                    "AAPL": [{"t": "2026-12-14T05:00:00Z", "o": 101, "h": 102, "l": 100, "c": 101.5, "v": 20}],
                    "TSLA": [{"t": "2026-12-14T05:00:00Z", "o": 300, "h": 305, "l": 298, "c": 304.0, "v": 50}],
                },
                "next_page_token": None,
            }

        with patch.object(broker, "_request", side_effect=fake_request):
            bars = broker.get_bars(["AAPL", "TSLA"], limit=30)
            self.assertEqual(len(bars["AAPL"]), 2)
            self.assertEqual(bars["AAPL"][1].close, 101.5)
            self.assertEqual(len(bars["TSLA"]), 1)
            self.assertEqual(bars["TSLA"][0].close, 304.0)


class OptionsMathTests(unittest.TestCase):
    def test_occ_parsing_and_formatting(self) -> None:
        sym = format_occ_symbol("nvda", "2026-12-18", "call", 145.0)
        self.assertEqual(sym, "NVDA261218C00145000")
        self.assertTrue(is_option_symbol(sym))
        self.assertFalse(is_option_symbol("NVDA"))
        parsed = parse_occ_symbol(sym)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed.underlying, "NVDA")
        self.assertEqual(parsed.expiration, "2026-12-18")
        self.assertEqual(parsed.option_type, "call")
        self.assertAlmostEqual(parsed.strike, 145.0)
        self.assertEqual(days_to_expiration("2026-12-18", "2026-11-30"), 18)

    def test_black_scholes_put_call_parity_and_greeks(self) -> None:
        s, k, t, r, iv = 150.0, 145.0, 30.0 / 365.0, 0.045, 0.35
        c = black_scholes_price_and_greeks(s, k, t, r, iv, "call")
        p = black_scholes_price_and_greeks(s, k, t, r, iv, "put")
        lhs = c["price"] - p["price"]
        rhs = s - k * math.exp(-r * t)
        self.assertAlmostEqual(lhs, rhs, places=3)
        self.assertGreater(c["delta"], 0.5)
        self.assertLess(p["delta"], 0.0)
        self.assertGreater(c["vega"], 0.0)


class OptionsRiskAndLocalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.risk_cfg = {
            "max_position_pct": 0.20,
            "min_cash_pct": 0.15,
            "max_order_notional_usd": 15000.0,
            "max_open_positions": 6,
            "max_daily_orders": 5,
            "allow_short": False,
            "enforce_watchlist": True,
        }
        self.opt_cfg = {
            "enabled": True,
            "max_level": 2,
            "allow_naked_short": False,
            "max_option_order_usd": 3500.0,
            "max_total_options_pct": 0.15,
            "max_single_option_pct": 0.05,
            "min_dte": 7,
            "max_dte": 60,
            "max_bid_ask_spread_pct": 0.12,
        }
        self.watchlist = ["NVDA", "AAPL", "SPY"]
        self.clock = MarketClock(timestamp="2026-11-30T15:00:00Z", is_open=True)
        self.account = Account(cash=100000.0, equity=100000.0, buying_power=100000.0, portfolio_value=100000.0)

    def test_options_risk_rules_and_covered_call(self) -> None:
        call_sym = "NVDA261218C00145000"  # 18 DTE from 2026-11-30
        bad_dte_sym = "NVDA261204C00145000"  # 4 DTE < min_dte 7
        put_sym = "NVDA261218P00140000"
        prices = {call_sym: 5.0, bad_dte_sym: 2.0, put_sym: 4.0, "NVDA": 144.0}
        quotes = {
            call_sym: OptionQuote(call_sym, "NVDA", "2026-12-18", "call", 145.0, 100, 4.9, 5.1, 5.0, dte=18),
            bad_dte_sym: OptionQuote(bad_dte_sym, "NVDA", "2026-12-04", "call", 145.0, 100, 1.9, 2.1, 2.0, dte=4),
        }

        # Disabled engine rejects options
        disabled_engine = RiskEngine(self.risk_cfg, self.watchlist, options_config={"enabled": False})
        res_dis = disabled_engine.evaluate_plan(
            DecisionPlan(decisions=[TradeDecision(symbol=call_sym, action="buy", qty=1)]),
            self.account,
            [],
            [],
            prices,
            self.clock,
            0,
            option_quotes=quotes,
        )
        self.assertFalse(res_dis[0][2].approved)

        engine = RiskEngine(self.risk_cfg, self.watchlist, options_config=self.opt_cfg)
        plan = DecisionPlan(
            decisions=[
                # gtc rejected for options
                TradeDecision(symbol=call_sym, action="buy", qty=1, time_in_force="gtc"),
                # non-integer qty rejected
                TradeDecision(symbol=call_sym, action="buy", qty=1.5),
                # DTE < 7 rejected
                TradeDecision(symbol=bad_dte_sym, action="buy", qty=1),
                # 8 contracts * $5 * 100 = $4,000 > $3,500 max_option_order_usd -> rejected
                TradeDecision(symbol=call_sym, action="buy", qty=8),
                # Naked short put rejected
                TradeDecision(symbol=put_sym, action="sell", qty=1),
                # Valid 5 contracts * $5 * 100 = $2,500 (2.5% <= 5% single cap) -> approved
                TradeDecision(symbol=call_sym, action="buy", qty=5),
                # Closing 2 of those 5 contracts -> approved
                TradeDecision(symbol=call_sym, action="sell", qty=2),
            ]
        )
        res = engine.evaluate_plan(plan, self.account, [], [], prices, self.clock, 0, option_quotes=quotes)
        self.assertFalse(res[0][2].approved)
        self.assertFalse(res[1][2].approved)
        self.assertFalse(res[2][2].approved)
        self.assertFalse(res[3][2].approved)
        self.assertFalse(res[4][2].approved)
        self.assertTrue(res[5][2].approved)
        self.assertEqual(res[5][2].estimated_notional, 2500.0)
        self.assertTrue(res[6][2].approved)

        # Covered call: allowed when holding >= 100 shares of NVDA
        nvda_shares = [Position("NVDA", 100, 140.0, 144.0, 14400.0, 400.0, 2.86)]
        cc_plan = DecisionPlan(
            decisions=[
                TradeDecision(symbol=call_sym, action="sell", qty=1),  # covered by 100 shares -> OK
                TradeDecision(symbol="NVDA261218C00150000", action="sell", qty=1),  # 2nd call needs 200 shares -> reject
            ]
        )
        prices["NVDA261218C00150000"] = 3.0
        cc_res = engine.evaluate_plan(cc_plan, self.account, nvda_shares, [], prices, self.clock, 0)
        self.assertTrue(cc_res[0][2].approved)
        self.assertFalse(cc_res[1][2].approved)

    def test_local_broker_options_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            broker = LocalDrillBroker(state_path=Path(tmp) / "local_account.json", initial_cash=100000.0)
            chain = broker.get_option_chain("NVDA", min_dte=7, max_dte=60)
            self.assertGreater(len(chain), 0)
            call_q = next(q for q in chain if q.option_type == "call")

            buy_res = broker.submit_order(
                OrderRequest(symbol=call_q.symbol, side="buy", qty=2, asset_class="us_option")
            )
            self.assertEqual(buy_res.status, "filled")
            expected_cash = round(100000.0 - 2 * buy_res.filled_avg_price * 100.0, 2)
            self.assertAlmostEqual(broker.get_account().cash, expected_cash, places=2)

            positions = broker.get_positions()
            self.assertEqual(len(positions), 1)
            self.assertEqual(positions[0].asset_class, "us_option")
            self.assertEqual(positions[0].multiplier, 100)

            broker.step_day()
            sell_res = broker.submit_order(
                OrderRequest(symbol=call_q.symbol, side="sell", qty=2, asset_class="us_option")
            )
            self.assertEqual(sell_res.status, "filled")
            self.assertEqual(broker.get_positions(), [])


class EndToEndCLITests(unittest.TestCase):
    def test_cli_workflow_in_temp_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config.json").write_text(json.dumps(DEFAULT_CONFIG), encoding="utf-8")
            plan_file = root / "plan.json"
            plan_file.write_text(
                json.dumps(
                    {
                        "as_of": "2026-12-15",
                        "market_view": "Test view",
                        "decisions": [
                            {"symbol": "NVDA", "action": "buy", "notional_usd": 5000, "thesis": "Momentum"},
                            {"symbol": "AAPL", "action": "hold", "thesis": "Wait"},
                        ],
                    }
                ),
                encoding="utf-8",
            )

            self.assertEqual(trader.main(["status"], project_root=root), 0)
            self.assertEqual(trader.main(["options", "NVDA"], project_root=root), 0)
            self.assertEqual(trader.main(["brief"], project_root=root), 0)
            self.assertEqual(trader.main(["execute", "--plan", str(plan_file), "--dry-run"], project_root=root), 0)
            self.assertEqual(trader.main(["execute", "--plan", str(plan_file)], project_root=root), 0)
            self.assertEqual(trader.main(["sim-step"], project_root=root), 0)
            self.assertEqual(trader.main(["review"], project_root=root), 0)

            briefs = list((root / "data" / "briefs").glob("brief_*.json"))
            reports = list((root / "data" / "reports").glob("report_*.md"))
            self.assertEqual(len(briefs), 1)
            self.assertEqual(len(reports), 1)
            self.assertTrue((root / "data" / "journal.jsonl").exists())

    def test_count_broker_today_orders_filters_status_and_date(self) -> None:
        def _ord(oid: str, sym: str, status: str, submitted_at: str) -> OrderResult:
            return OrderResult(
                order_id=oid,
                symbol=sym,
                side="buy",
                qty=10,
                filled_qty=10 if status == "filled" else 0,
                filled_avg_price=100.0 if status == "filled" else None,
                order_type="market",
                time_in_force="day",
                status=status,
                submitted_at=submitted_at,
            )

        orders = [
            _ord("1", "AVGO", "filled", "2026-12-15T14:34:06Z"),
            _ord("2", "AMZN", "new", "2026-12-15T15:00:00Z"),
            _ord("3", "UNH", "accepted", "2026-12-15T18:00:00Z"),
            _ord("4", "NVDA", "canceled", "2026-12-15T14:35:00Z"),
            _ord("5", "ADBE", "rejected", "2026-12-15T14:36:00Z"),
            _ord("6", "MSFT", "filled", "2026-12-14T20:00:00Z"),
        ]
        self.assertEqual(count_broker_today_orders(orders, trade_date="2026-12-15"), 3)


if __name__ == "__main__":
    unittest.main()

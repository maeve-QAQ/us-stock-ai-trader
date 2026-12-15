"""Code-level hard risk guardrails for AI stock and options trade decisions."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.models import (
    Account,
    DecisionPlan,
    MarketClock,
    OptionQuote,
    OrderRequest,
    OrderResult,
    Position,
    RiskCheckResult,
    TradeDecision,
)
from src.options import days_to_expiration, is_option_symbol, parse_occ_symbol


class RiskEngine:
    """Validates AI trade decisions against strict portfolio, equity, and options limits."""

    def __init__(
        self,
        risk_config: Dict[str, Any],
        watchlist: Sequence[str],
        require_market_open: bool = True,
        options_config: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.max_position_pct = float(risk_config.get("max_position_pct", 0.20))
        self.min_cash_pct = float(risk_config.get("min_cash_pct", 0.15))
        self.max_order_notional_usd = float(risk_config.get("max_order_notional_usd", 15000.0))
        raw_max_pos = risk_config.get("max_open_positions")
        if raw_max_pos is None or int(raw_max_pos) <= 0:
            self.max_open_positions: Optional[int] = None
        else:
            self.max_open_positions = int(raw_max_pos)
        raw_daily = risk_config.get("max_daily_orders")
        if raw_daily is None or int(raw_daily) <= 0:
            self.max_daily_orders: Optional[int] = None
        else:
            self.max_daily_orders = int(raw_daily)
        self.allow_short = bool(risk_config.get("allow_short", False))
        self.enforce_watchlist = bool(risk_config.get("enforce_watchlist", True))
        self.watchlist = {s.upper() for s in watchlist}
        self.require_market_open = bool(require_market_open)

        opt_cfg = options_config if options_config is not None else {"enabled": False}
        self.options_enabled = bool(opt_cfg.get("enabled", False))
        self.options_max_level = int(opt_cfg.get("max_level", 2))
        self.allow_naked_short = bool(opt_cfg.get("allow_naked_short", False))
        self.max_option_order_usd = float(opt_cfg.get("max_option_order_usd", 3500.0))
        self.max_total_options_pct = float(opt_cfg.get("max_total_options_pct", 0.15))
        self.max_single_option_pct = float(opt_cfg.get("max_single_option_pct", 0.05))
        self.min_dte = int(opt_cfg.get("min_dte", 7))
        self.max_dte = int(opt_cfg.get("max_dte", 60))
        self.max_bid_ask_spread_pct = float(opt_cfg.get("max_bid_ask_spread_pct", 0.12))

    def evaluate_plan(
        self,
        plan: DecisionPlan,
        account: Account,
        positions: Sequence[Position],
        open_orders: Sequence[OrderResult],
        latest_prices: Dict[str, float],
        clock: MarketClock,
        daily_order_count: int,
        allow_after_hours: bool = False,
        option_quotes: Optional[Dict[str, OptionQuote]] = None,
    ) -> List[Tuple[TradeDecision, Optional[OrderRequest], RiskCheckResult]]:
        """Evaluate every decision sequentially while tracking projected portfolio state."""
        results: List[Tuple[TradeDecision, Optional[OrderRequest], RiskCheckResult]] = []
        opt_quotes = option_quotes or {}

        projected_cash = float(account.cash)
        equity = float(account.equity)
        projected_daily_orders = int(daily_order_count)

        # Projected holdings: symbol -> (qty, market_price, multiplier, asset_class)
        projected_holdings: Dict[str, Tuple[float, float, int, str]] = {}
        for pos in positions:
            if abs(pos.qty) > 1e-6:
                sym_u = pos.symbol.upper()
                is_opt = pos.asset_class == "us_option" or is_option_symbol(sym_u)
                mult = 100 if is_opt else 1
                asset_cls = "us_option" if is_opt else "us_equity"
                px = latest_prices.get(sym_u, pos.current_price)
                projected_holdings[sym_u] = (float(pos.qty), float(px), mult, asset_cls)

        # Track open orders by (symbol, side) including newly approved orders in this batch
        active_order_keys = {(o.symbol.upper(), o.side.lower()) for o in open_orders}

        def _total_long_options_value() -> float:
            total = 0.0
            for q, p, mult, cls in projected_holdings.values():
                if cls == "us_option" and q > 0:
                    total += q * p * mult
            return total

        def _covered_call_committed_shares(underlying: str) -> float:
            shares = 0.0
            for hold_sym, (q, _p, mult, cls) in projected_holdings.items():
                if cls == "us_option" and q < 0:
                    parsed_h = parse_occ_symbol(hold_sym)
                    if parsed_h and parsed_h.underlying == underlying and parsed_h.option_type == "call":
                        shares += abs(q) * mult
            return shares

        for decision in plan.decisions:
            action = decision.action.lower()
            sym = decision.symbol.upper()

            if action == "hold":
                results.append(
                    (
                        decision,
                        None,
                        RiskCheckResult(approved=True, reasons=["HOLD decision (no order)."]),
                    )
                )
                continue

            reasons: List[str] = []

            if action not in ("buy", "sell"):
                reasons.append(f"Unsupported action '{decision.action}'. Must be buy, sell, or hold.")
                results.append((decision, None, RiskCheckResult(approved=False, reasons=reasons)))
                continue

            if not sym:
                reasons.append("Missing ticker symbol.")
                results.append((decision, None, RiskCheckResult(approved=False, reasons=reasons)))
                continue

            parsed_opt = parse_occ_symbol(sym)
            is_opt = parsed_opt is not None
            multiplier = 100 if is_opt else 1
            asset_class = "us_option" if is_opt else "us_equity"

            if is_opt and not self.options_enabled:
                reasons.append("Options trading is disabled in config (options.enabled=false).")
                results.append((decision, None, RiskCheckResult(approved=False, reasons=reasons)))
                continue

            if self.require_market_open and not allow_after_hours and not clock.is_open:
                reasons.append("Market is currently closed (pass --allow-after-hours to override).")

            if self.max_daily_orders is not None and projected_daily_orders >= self.max_daily_orders:
                reasons.append(
                    f"Daily order limit reached ({projected_daily_orders}/{self.max_daily_orders})."
                )

            if (sym, action) in active_order_keys:
                reasons.append(f"Duplicate open/batch {action} order already exists for {sym}.")

            watchlist_target = parsed_opt.underlying if parsed_opt else sym
            if action == "buy" and self.enforce_watchlist and watchlist_target not in self.watchlist:
                reasons.append(f"Symbol {watchlist_target} is not in configured watchlist.")

            if decision.order_type not in ("market", "limit"):
                reasons.append(f"Unsupported order_type '{decision.order_type}'. Use market or limit.")

            if is_opt:
                if decision.time_in_force != "day":
                    reasons.append("Options orders require time_in_force='day'.")
            elif decision.time_in_force not in ("day", "gtc"):
                reasons.append(f"Unsupported time_in_force '{decision.time_in_force}'. Use day or gtc.")

            market_px = latest_prices.get(sym)
            if market_px is None and sym in opt_quotes and opt_quotes[sym].mid > 0:
                market_px = opt_quotes[sym].mid
            if market_px is None and sym in projected_holdings:
                market_px = projected_holdings[sym][1]

            if decision.order_type == "limit":
                if decision.limit_price is None or decision.limit_price <= 0:
                    reasons.append("Limit order requires a positive limit_price.")
                    ref_px = market_px
                else:
                    ref_px = float(decision.limit_price)
            else:
                ref_px = market_px

            if ref_px is None or ref_px <= 0:
                reasons.append(f"No valid market/reference price available for {sym}.")
                results.append((decision, None, RiskCheckResult(approved=False, reasons=reasons)))
                continue

            # Resolve quantity
            resolved_qty: Optional[float] = None
            if decision.qty is not None:
                resolved_qty = float(decision.qty)
                if is_opt and abs(resolved_qty - round(resolved_qty)) > 1e-6:
                    reasons.append(f"Option contract qty must be a whole integer, got {decision.qty}.")
            elif decision.notional_usd is not None:
                if decision.notional_usd <= 0:
                    reasons.append("notional_usd must be positive.")
                else:
                    contract_cost = ref_px * multiplier
                    resolved_qty = float(math.floor(float(decision.notional_usd) / contract_cost))
                    if resolved_qty < 1:
                        reasons.append(
                            f"notional_usd (${decision.notional_usd:.2f}) is less than 1 unit "
                            f"(${contract_cost:.2f})."
                        )
            else:
                reasons.append("Must specify either 'qty' or 'notional_usd'.")

            if resolved_qty is None or resolved_qty <= 0:
                if not reasons:
                    reasons.append("Order quantity must be positive.")
                results.append((decision, None, RiskCheckResult(approved=False, reasons=reasons)))
                continue

            order_notional = round(resolved_qty * ref_px * multiplier, 2)

            if is_opt:
                if order_notional > self.max_option_order_usd + 1e-6:
                    reasons.append(
                        f"Option order notional ${order_notional:.2f} exceeds max_option_order_usd "
                        f"(${self.max_option_order_usd:.2f})."
                    )
            if order_notional > self.max_order_notional_usd + 1e-6:
                reasons.append(
                    f"Order notional ${order_notional:.2f} exceeds max_order_notional_usd "
                    f"(${self.max_order_notional_usd:.2f})."
                )

            held_qty, held_px, _, _ = projected_holdings.get(sym, (0.0, ref_px, multiplier, asset_class))

            if action == "sell":
                if not is_opt:
                    if not self.allow_short and resolved_qty > held_qty + 1e-6:
                        reasons.append(
                            f"Shorting disabled: cannot sell {resolved_qty} {sym}, only holding {held_qty}."
                        )
                else:
                    # Closing existing long option contracts is always permitted up to held_qty
                    if resolved_qty > max(held_qty, 0.0) + 1e-6:
                        short_open_qty = resolved_qty - max(held_qty, 0.0)
                        if not self.allow_naked_short:
                            # Only allow Covered Call if underlying equity shares >= total short call obligations
                            if parsed_opt.option_type != "call" or self.options_max_level < 1:
                                reasons.append(
                                    f"Naked short option blocked: selling {resolved_qty} {sym} "
                                    f"exceeds held long contracts ({max(held_qty, 0.0)})."
                                )
                            else:
                                underlying_held = projected_holdings.get(
                                    parsed_opt.underlying, (0.0, 0.0, 1, "us_equity")
                                )[0]
                                already_committed = _covered_call_committed_shares(parsed_opt.underlying)
                                required_shares = already_committed + short_open_qty * 100.0
                                if underlying_held + 1e-6 < required_shares:
                                    reasons.append(
                                        f"Insufficient {parsed_opt.underlying} shares for Covered Call: "
                                        f"need {required_shares:g}, holding {underlying_held:g}."
                                    )
            else:  # buy
                is_new_position = sym not in projected_holdings
                if (
                    is_new_position
                    and self.max_open_positions is not None
                    and len(projected_holdings) >= self.max_open_positions
                ):
                    reasons.append(
                        f"Max open positions reached ({len(projected_holdings)}/{self.max_open_positions})."
                    )

                # If buying to open (or adding to long option), validate DTE and spread
                if is_opt and held_qty >= 0:
                    as_of_date = clock.timestamp[:10] if clock.timestamp else ""
                    if as_of_date:
                        dte = days_to_expiration(parsed_opt.expiration, as_of_date)
                        if dte < self.min_dte or dte > self.max_dte:
                            reasons.append(
                                f"Option DTE {dte} outside allowed window [{self.min_dte}, {self.max_dte}]."
                            )
                    q_obj = opt_quotes.get(sym)
                    if q_obj and q_obj.mid > 0 and q_obj.bid > 0 and q_obj.ask > 0:
                        spread_pct = (q_obj.ask - q_obj.bid) / q_obj.mid
                        if spread_pct > self.max_bid_ask_spread_pct + 1e-6:
                            reasons.append(
                                f"Option bid/ask spread {spread_pct * 100:.1f}% exceeds "
                                f"max_bid_ask_spread_pct ({self.max_bid_ask_spread_pct * 100:.1f}%)."
                            )

                if equity <= 0:
                    reasons.append("Account equity must be positive.")
                else:
                    if is_opt and held_qty >= 0:
                        projected_opt_val = (held_qty * held_px * 100.0) + order_notional
                        projected_opt_pct = projected_opt_val / equity
                        if projected_opt_pct > self.max_single_option_pct + 1e-6:
                            reasons.append(
                                f"Projected {sym} weight {projected_opt_pct * 100:.1f}% exceeds "
                                f"max_single_option_pct ({self.max_single_option_pct * 100:.1f}%)."
                            )
                        total_opt_after = _total_long_options_value() + order_notional
                        total_opt_pct = total_opt_after / equity
                        if total_opt_pct > self.max_total_options_pct + 1e-6:
                            reasons.append(
                                f"Projected total options exposure {total_opt_pct * 100:.1f}% exceeds "
                                f"max_total_options_pct ({self.max_total_options_pct * 100:.1f}%)."
                            )
                    elif not is_opt:
                        projected_sym_value = (held_qty * held_px) + order_notional
                        projected_sym_pct = projected_sym_value / equity
                        if projected_sym_pct > self.max_position_pct + 1e-6:
                            reasons.append(
                                f"Projected {sym} weight {projected_sym_pct * 100:.1f}% exceeds "
                                f"max_position_pct ({self.max_position_pct * 100:.1f}%)."
                            )

                    if order_notional > projected_cash + 1e-6:
                        reasons.append(
                            f"Insufficient projected cash (${projected_cash:.2f}) for order (${order_notional:.2f})."
                        )
                    else:
                        cash_after = projected_cash - order_notional
                        cash_pct_after = cash_after / equity
                        if cash_pct_after < self.min_cash_pct - 1e-6:
                            reasons.append(
                                f"Projected cash reserve {cash_pct_after * 100:.1f}% falls below "
                                f"min_cash_pct ({self.min_cash_pct * 100:.1f}%)."
                            )

            if reasons:
                results.append(
                    (
                        decision,
                        None,
                        RiskCheckResult(
                            approved=False,
                            reasons=reasons,
                            estimated_notional=order_notional,
                            resolved_qty=resolved_qty,
                        ),
                    )
                )
                continue

            order_req = OrderRequest(
                symbol=sym,
                side=action,
                qty=resolved_qty,
                order_type=decision.order_type,
                time_in_force=decision.time_in_force,
                limit_price=decision.limit_price if decision.order_type == "limit" else None,
                asset_class=asset_class,
            )

            projected_daily_orders += 1
            active_order_keys.add((sym, action))
            if action == "buy":
                projected_cash = round(projected_cash - order_notional, 2)
                new_qty = held_qty + resolved_qty
                if abs(new_qty) <= 1e-6:
                    projected_holdings.pop(sym, None)
                else:
                    projected_holdings[sym] = (new_qty, ref_px, multiplier, asset_class)
            else:
                projected_cash = round(projected_cash + order_notional, 2)
                rem = held_qty - resolved_qty
                if abs(rem) <= 1e-6:
                    projected_holdings.pop(sym, None)
                else:
                    projected_holdings[sym] = (rem, held_px, multiplier, asset_class)

            results.append(
                (
                    decision,
                    order_req,
                    RiskCheckResult(
                        approved=True,
                        reasons=["All risk checks passed."],
                        estimated_notional=order_notional,
                        resolved_qty=resolved_qty,
                    ),
                )
            )

        return results

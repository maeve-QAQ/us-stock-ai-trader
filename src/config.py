"""Configuration and .env loading utilities."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Tuple


DEFAULT_CONFIG: Dict[str, Any] = {
    "broker": "local",
    "watchlist": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "SPY"],
    "benchmarks": ["SPY", "QQQ", "DIA", "IWM", "SMH", "XLK", "XLV", "TLT", "GLD", "VIXY"],
    "briefing": {
        "calendar_days": 7,
        "market_headlines_limit": 8,
        "stock_news_limit": 20,
        "google_stock_news_enabled": True,
        "fundamentals_enabled": True,
        "enable_external_intel": True,
    },
    "alpaca": {
        "paper_base_url": "https://paper-api.alpaca.markets",
        "data_base_url": "https://data.alpaca.markets",
        "data_feed": "iex",
        "options_feed": "indicative",
        "require_market_open": True,
    },
    "local_sim": {
        "initial_cash": 100000.0,
        "slippage_bps": 5.0,
        "start_day_index": 25,
    },
    "options": {
        "enabled": True,
        "max_level": 2,
        "allow_naked_short": False,
        "max_option_order_usd": 3500.0,
        "max_total_options_pct": 0.15,
        "max_single_option_pct": 0.05,
        "min_dte": 7,
        "max_dte": 60,
        "max_bid_ask_spread_pct": 0.12,
    },
    "risk": {
        "max_position_pct": 0.20,
        "min_cash_pct": 0.15,
        "max_order_notional_usd": 15000.0,
        "max_open_positions": None,
        "max_daily_orders": None,
        "allow_short": False,
        "enforce_watchlist": True,
    },
}


def load_dotenv(env_path: Path) -> Dict[str, str]:
    """Parse a simple .env file into os.environ without overwriting existing vars."""
    loaded: Dict[str, str] = {}
    if not env_path.exists():
        return loaded

    content = env_path.read_text(encoding="utf-8")
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if not key:
            continue
        if len(val) >= 2 and ((val[0] == val[-1] == '"') or (val[0] == val[-1] == "'")):
            val = val[1:-1]
        loaded[key] = val
        if key not in os.environ:
            os.environ[key] = val
    return loaded


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], val)
        else:
            merged[key] = val
    return merged


def load_config(project_root: Path) -> Dict[str, Any]:
    """Load config.json merged with defaults and populate env from .env."""
    load_dotenv(project_root / ".env")
    config_path = project_root / "config.json"
    if not config_path.exists():
        cfg = _deep_merge(DEFAULT_CONFIG, {})
    else:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        cfg = _deep_merge(DEFAULT_CONFIG, raw)

    cfg["watchlist"] = [str(s).strip().upper() for s in cfg.get("watchlist", []) if str(s).strip()]
    seen_bench = set()
    norm_bench = []
    for raw_sym in cfg.get("benchmarks", []):
        sym = str(raw_sym).strip().upper()
        if sym and sym not in seen_bench:
            seen_bench.add(sym)
            norm_bench.append(sym)
    cfg["benchmarks"] = norm_bench
    cfg["project_root"] = str(project_root)
    return cfg


def get_alpaca_credentials() -> Tuple[str, str]:
    """Read Alpaca Paper API key and secret from environment variables."""
    api_key = os.environ.get("ALPACA_API_KEY", "").strip()
    api_secret = os.environ.get("ALPACA_API_SECRET", "").strip()
    return api_key, api_secret

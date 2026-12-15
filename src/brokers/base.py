"""Abstract broker interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, List, Sequence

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


class Broker(ABC):
    """Common interface implemented by both LocalDrillBroker and AlpacaPaperBroker."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Broker identifier."""

    @abstractmethod
    def get_account(self) -> Account:
        """Fetch current account balances and equity."""

    @abstractmethod
    def get_positions(self) -> List[Position]:
        """Fetch open equity positions."""

    @abstractmethod
    def get_orders(self, status: str = "open") -> List[OrderResult]:
        """Fetch orders filtered by status ('open', 'closed', or 'all')."""

    @abstractmethod
    def get_clock(self) -> MarketClock:
        """Fetch market open/close status."""

    @abstractmethod
    def get_bars(self, symbols: Sequence[str], limit: int = 30) -> Dict[str, List[Bar]]:
        """Fetch daily historical bars for each symbol."""

    @abstractmethod
    def get_latest_prices(self, symbols: Sequence[str]) -> Dict[str, float]:
        """Fetch latest tradable prices for each symbol."""

    @abstractmethod
    def get_news(self, symbols: Sequence[str], limit: int = 15) -> List[NewsItem]:
        """Fetch recent news headlines relevant to symbols."""

    @abstractmethod
    def submit_order(self, order_req: OrderRequest) -> OrderResult:
        """Submit an order to the broker."""

    @abstractmethod
    def cancel_order(self, order_id: str) -> bool:
        """Cancel an open order by ID."""

    @abstractmethod
    def get_option_chain(
        self,
        underlying: str,
        min_dte: int = 7,
        max_dte: int = 60,
    ) -> List[OptionQuote]:
        """Fetch active option contracts with quotes and Greeks for an underlying."""

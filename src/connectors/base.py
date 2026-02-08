from __future__ import annotations

import abc
from typing import Awaitable, Callable

from core.models import Quote

QuoteCallback = Callable[[Quote], Awaitable[None]]


class MarketDataConnector(abc.ABC):
    def __init__(self, exchange: str, symbols: list[str], on_quote: QuoteCallback) -> None:
        self.exchange = exchange
        self.symbols = symbols
        self.on_quote = on_quote

    @abc.abstractmethod
    async def start(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    async def stop(self) -> None:
        raise NotImplementedError

from __future__ import annotations

from decimal import Decimal
from typing import Protocol

from venues.models import TopOfBook, VenueFillEvent, VenueOrderAck


class MarketDataVenue(Protocol):
    exchange: str
    symbol: str

    async def connect(self) -> None: ...

    async def disconnect(self) -> None: ...

    def latest_top_of_book(self) -> TopOfBook | None: ...


class MakerVenue(MarketDataVenue, Protocol):
    async def place_post_only_limit(self, side: str, size: Decimal, price: Decimal) -> VenueOrderAck: ...

    async def cancel_order(self, order_id: str) -> None: ...

    async def wait_fill(self, order_id: str, timeout_sec: float) -> VenueFillEvent | None: ...


class HedgeVenue(MarketDataVenue, Protocol):
    async def place_aggressive_limit(self, side: str, size: Decimal, reference_price: Decimal) -> VenueOrderAck: ...

    async def wait_fill(self, order_id: str, timeout_sec: float) -> VenueFillEvent | None: ...

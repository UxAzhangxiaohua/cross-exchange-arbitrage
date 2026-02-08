from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal


@dataclass(slots=True)
class TopOfBook:
    exchange: str
    symbol: str
    bid: Decimal
    ask: Decimal
    bid_size: Decimal
    ask_size: Decimal
    ts_exchange_ms: int
    ts_local_ms: int

    def to_dict(self) -> dict:
        data = asdict(self)
        for key in ("bid", "ask", "bid_size", "ask_size"):
            data[key] = str(data[key])
        return data


@dataclass(slots=True)
class VenueFillEvent:
    exchange: str
    symbol: str
    order_id: str
    side: str
    filled_size: Decimal
    avg_price: Decimal
    ts_ms: int
    raw_status: str

    def to_dict(self) -> dict:
        data = asdict(self)
        data["filled_size"] = str(self.filled_size)
        data["avg_price"] = str(self.avg_price)
        return data


@dataclass(slots=True)
class VenueOrderAck:
    exchange: str
    symbol: str
    order_id: str
    side: str
    size: Decimal
    price: Decimal
    ts_ms: int

    def to_dict(self) -> dict:
        data = asdict(self)
        data["size"] = str(self.size)
        data["price"] = str(self.price)
        return data

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal


@dataclass(slots=True)
class MarketBbo:
    exchange: str
    symbol: str
    bid: Decimal
    ask: Decimal
    bid_size: Decimal
    ask_size: Decimal
    ts_ms: int

    @property
    def mid(self) -> Decimal:
        return (self.bid + self.ask) / Decimal("2")

    def to_dict(self) -> dict:
        data = asdict(self)
        data["bid"] = str(self.bid)
        data["ask"] = str(self.ask)
        data["bid_size"] = str(self.bid_size)
        data["ask_size"] = str(self.ask_size)
        data["mid"] = str(self.mid)
        return data


@dataclass(slots=True)
class FundingRate:
    exchange: str
    symbol: str
    rate: Decimal
    next_funding_ms: int | None
    ts_ms: int

    def to_dict(self) -> dict:
        data = asdict(self)
        data["rate"] = str(self.rate)
        data["rate_bps"] = str(self.rate * Decimal("10000"))
        return data


@dataclass(slots=True)
class CrossExchangeSpread:
    symbol: str
    buy_exchange: str
    sell_exchange: str
    buy_ask: Decimal
    sell_bid: Decimal
    spread_abs: Decimal
    spread_bps: Decimal
    gross_spread_bps: Decimal
    total_fee_bps: Decimal

    def to_dict(self) -> dict:
        data = asdict(self)
        data["buy_ask"] = str(self.buy_ask)
        data["sell_bid"] = str(self.sell_bid)
        data["spread_abs"] = str(self.spread_abs)
        data["spread_bps"] = str(self.spread_bps)
        data["gross_spread_bps"] = str(self.gross_spread_bps)
        data["total_fee_bps"] = str(self.total_fee_bps)
        return data


@dataclass(slots=True)
class FundingRateDiff:
    symbol: str
    long_exchange: str
    short_exchange: str
    diff_rate: Decimal
    diff_bps: Decimal

    def to_dict(self) -> dict:
        data = asdict(self)
        data["diff_rate"] = str(self.diff_rate)
        data["diff_bps"] = str(self.diff_bps)
        return data

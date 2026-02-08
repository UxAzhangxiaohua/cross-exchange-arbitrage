from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone


def now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def normalize_symbol(symbol: str) -> str:
    return symbol.replace("-", "").replace("_", "").replace("/", "").upper()


@dataclass(slots=True)
class Quote:
    exchange: str
    symbol: str
    bid_price: float
    bid_size: float
    ask_price: float
    ask_size: float
    ts_exchange_ms: int
    ts_local_ms: int

    def to_dict(self) -> dict:
        data = asdict(self)
        data["symbol"] = normalize_symbol(self.symbol)
        return data


@dataclass(slots=True)
class ArbitrageSignal:
    symbol: str
    buy_exchange: str
    sell_exchange: str
    buy_price: float
    sell_price: float
    expected_spread_bps: float
    expected_profit_usdt: float
    executable_notional_usdt: float
    ts_ms: int

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class ExecutionReport:
    signal_symbol: str
    buy_exchange: str
    sell_exchange: str
    order_size_usdt: float
    status: str
    detail: str
    ts_ms: int

    def to_dict(self) -> dict:
        return asdict(self)

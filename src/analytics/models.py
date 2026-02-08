from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal


@dataclass(slots=True)
class MakerTakerSignal:
    symbol: str
    maker_exchange: str
    hedge_exchange: str
    maker_side: str
    hedge_side: str
    maker_price_hint: Decimal
    hedge_price_hint: Decimal
    spread_value: Decimal
    ts_ms: int

    def to_dict(self) -> dict:
        data = asdict(self)
        for key in ("maker_price_hint", "hedge_price_hint", "spread_value"):
            data[key] = str(data[key])
        return data

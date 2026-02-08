from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(slots=True)
class PositionState:
    maker_position: Decimal = Decimal("0")
    hedge_position: Decimal = Decimal("0")

    @property
    def net_position(self) -> Decimal:
        return self.maker_position + self.hedge_position


class PositionRiskGuard:
    def __init__(self, max_abs_position: Decimal, max_net_exposure: Decimal) -> None:
        self._max_abs_position = max_abs_position
        self._max_net_exposure = max_net_exposure

    def can_open(self, state: PositionState, maker_side: str, quantity: Decimal) -> tuple[bool, str]:
        if quantity <= 0:
            return False, "quantity_must_be_positive"

        delta = quantity if maker_side.lower() == "buy" else -quantity
        projected_maker = state.maker_position + delta

        if abs(projected_maker) > self._max_abs_position:
            return False, "max_abs_position_exceeded"

        projected_net = projected_maker + state.hedge_position
        if abs(projected_net) > self._max_net_exposure:
            return False, "max_net_exposure_exceeded"

        return True, "ok"

    def apply_fill(self, state: PositionState, exchange_role: str, side: str, filled_size: Decimal) -> None:
        signed = filled_size if side.lower() == "buy" else -filled_size
        if exchange_role == "maker":
            state.maker_position += signed
        elif exchange_role == "hedge":
            state.hedge_position += signed

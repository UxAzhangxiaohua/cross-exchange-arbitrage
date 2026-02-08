from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from decimal import Decimal

from analytics.models import MakerTakerSignal
from observability.latency import LatencyCollector
from risk.position_guard import PositionRiskGuard, PositionState
from venues.interfaces import HedgeVenue, MakerVenue


def _now_ms() -> int:
    return int(time.time() * 1000)


@dataclass(slots=True)
class HedgedExecutionOutcome:
    status: str
    reason: str
    symbol: str
    maker_order_id: str | None
    hedge_order_id: str | None
    maker_fill_size: Decimal
    hedge_fill_size: Decimal
    maker_fill_price: Decimal | None
    hedge_fill_price: Decimal | None
    ts_ms: int

    def to_dict(self) -> dict:
        data = asdict(self)
        data["maker_fill_size"] = str(self.maker_fill_size)
        data["hedge_fill_size"] = str(self.hedge_fill_size)
        data["maker_fill_price"] = str(self.maker_fill_price) if self.maker_fill_price is not None else None
        data["hedge_fill_price"] = str(self.hedge_fill_price) if self.hedge_fill_price is not None else None
        return data


class MakerTakerExecutor:
    def __init__(
        self,
        maker_venue: MakerVenue,
        hedge_venue: HedgeVenue,
        risk_guard: PositionRiskGuard,
        position_state: PositionState,
        order_size: Decimal,
        maker_tick_size: Decimal,
        hedge_slippage_bps: Decimal,
        fill_timeout_sec: float,
        cancel_on_timeout: bool,
        latency: LatencyCollector,
    ) -> None:
        self._maker = maker_venue
        self._hedge = hedge_venue
        self._risk = risk_guard
        self._state = position_state
        self._order_size = order_size
        self._maker_tick_size = maker_tick_size
        self._hedge_slippage_bps = hedge_slippage_bps
        self._fill_timeout_sec = fill_timeout_sec
        self._cancel_on_timeout = cancel_on_timeout
        self._latency = latency

    async def execute(self, signal: MakerTakerSignal) -> HedgedExecutionOutcome:
        allowed, reason = self._risk.can_open(self._state, signal.maker_side, self._order_size)
        if not allowed:
            return HedgedExecutionOutcome(
                status="REJECTED",
                reason=reason,
                symbol=signal.symbol,
                maker_order_id=None,
                hedge_order_id=None,
                maker_fill_size=Decimal("0"),
                hedge_fill_size=Decimal("0"),
                maker_fill_price=None,
                hedge_fill_price=None,
                ts_ms=_now_ms(),
            )

        maker_bbo = self._maker.latest_top_of_book()
        hedge_bbo = self._hedge.latest_top_of_book()
        if maker_bbo is None or hedge_bbo is None:
            return HedgedExecutionOutcome(
                status="SKIPPED",
                reason="missing_bbo",
                symbol=signal.symbol,
                maker_order_id=None,
                hedge_order_id=None,
                maker_fill_size=Decimal("0"),
                hedge_fill_size=Decimal("0"),
                maker_fill_price=None,
                hedge_fill_price=None,
                ts_ms=_now_ms(),
            )

        if signal.maker_side == "buy":
            maker_price = maker_bbo.ask - self._maker_tick_size
        else:
            maker_price = maker_bbo.bid + self._maker_tick_size

        if maker_price <= 0:
            return HedgedExecutionOutcome(
                status="SKIPPED",
                reason="maker_price_not_positive",
                symbol=signal.symbol,
                maker_order_id=None,
                hedge_order_id=None,
                maker_fill_size=Decimal("0"),
                hedge_fill_size=Decimal("0"),
                maker_fill_price=None,
                hedge_fill_price=None,
                ts_ms=_now_ms(),
            )

        sent_ts = _now_ms()
        self._latency.observe("signal_generated_to_order_sent", float(sent_ts - signal.ts_ms))
        maker_ack = await self._maker.place_post_only_limit(signal.maker_side, self._order_size, maker_price)

        maker_fill = await self._maker.wait_fill(maker_ack.order_id, timeout_sec=self._fill_timeout_sec)
        if maker_fill is None:
            if self._cancel_on_timeout:
                await self._maker.cancel_order(maker_ack.order_id)
            return HedgedExecutionOutcome(
                status="TIMEOUT",
                reason="maker_fill_timeout",
                symbol=signal.symbol,
                maker_order_id=maker_ack.order_id,
                hedge_order_id=None,
                maker_fill_size=Decimal("0"),
                hedge_fill_size=Decimal("0"),
                maker_fill_price=None,
                hedge_fill_price=None,
                ts_ms=_now_ms(),
            )

        self._latency.observe("order_sent_to_maker_fill", float(_now_ms() - sent_ts))
        self._risk.apply_fill(self._state, "maker", maker_fill.side, maker_fill.filled_size)

        hedge_bbo = self._hedge.latest_top_of_book()
        if hedge_bbo is None:
            return HedgedExecutionOutcome(
                status="PARTIAL",
                reason="missing_hedge_bbo",
                symbol=signal.symbol,
                maker_order_id=maker_ack.order_id,
                hedge_order_id=None,
                maker_fill_size=maker_fill.filled_size,
                hedge_fill_size=Decimal("0"),
                maker_fill_price=maker_fill.avg_price,
                hedge_fill_price=None,
                ts_ms=_now_ms(),
            )

        slippage_rate = self._hedge_slippage_bps / Decimal("10000")
        if signal.hedge_side == "buy":
            hedge_price = hedge_bbo.ask * (Decimal("1") + slippage_rate)
        else:
            hedge_price = hedge_bbo.bid * (Decimal("1") - slippage_rate)

        hedge_ack = await self._hedge.place_aggressive_limit(
            signal.hedge_side,
            maker_fill.filled_size,
            hedge_price,
        )
        hedge_fill = await self._hedge.wait_fill(hedge_ack.order_id, timeout_sec=self._fill_timeout_sec)
        if hedge_fill is None:
            return HedgedExecutionOutcome(
                status="PARTIAL",
                reason="hedge_fill_timeout",
                symbol=signal.symbol,
                maker_order_id=maker_ack.order_id,
                hedge_order_id=hedge_ack.order_id,
                maker_fill_size=maker_fill.filled_size,
                hedge_fill_size=Decimal("0"),
                maker_fill_price=maker_fill.avg_price,
                hedge_fill_price=None,
                ts_ms=_now_ms(),
            )

        self._risk.apply_fill(self._state, "hedge", hedge_fill.side, hedge_fill.filled_size)

        return HedgedExecutionOutcome(
            status="COMPLETED",
            reason="ok",
            symbol=signal.symbol,
            maker_order_id=maker_ack.order_id,
            hedge_order_id=hedge_ack.order_id,
            maker_fill_size=maker_fill.filled_size,
            hedge_fill_size=hedge_fill.filled_size,
            maker_fill_price=maker_fill.avg_price,
            hedge_fill_price=hedge_fill.avg_price,
            ts_ms=_now_ms(),
        )

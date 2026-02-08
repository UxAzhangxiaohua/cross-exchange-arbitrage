import asyncio
import unittest
from decimal import Decimal

from analytics.models import MakerTakerSignal
from analytics.spread_engine import EdgeXLighterSpreadEngine
from execution.maker_taker import MakerTakerExecutor
from observability.latency import LatencyCollector
from risk.position_guard import PositionRiskGuard, PositionState
from venues.models import TopOfBook, VenueFillEvent, VenueOrderAck


class FakeMakerVenue:
    exchange = "edgex"
    symbol = "BTC"

    def __init__(self) -> None:
        self._book = TopOfBook(
            exchange="edgex",
            symbol="BTC",
            bid=Decimal("100"),
            ask=Decimal("101"),
            bid_size=Decimal("1"),
            ask_size=Decimal("1"),
            ts_exchange_ms=1,
            ts_local_ms=1,
        )
        self.cancelled = False

    async def connect(self) -> None:
        return None

    async def disconnect(self) -> None:
        return None

    def latest_top_of_book(self) -> TopOfBook:
        return self._book

    async def place_post_only_limit(self, side: str, size: Decimal, price: Decimal) -> VenueOrderAck:
        return VenueOrderAck(
            exchange="edgex",
            symbol="BTC",
            order_id="maker-1",
            side=side,
            size=size,
            price=price,
            ts_ms=1,
        )

    async def cancel_order(self, order_id: str) -> None:
        self.cancelled = True

    async def wait_fill(self, order_id: str, timeout_sec: float) -> VenueFillEvent | None:
        return VenueFillEvent(
            exchange="edgex",
            symbol="BTC",
            order_id=order_id,
            side="buy",
            filled_size=Decimal("0.1"),
            avg_price=Decimal("100.5"),
            ts_ms=2,
            raw_status="FILLED",
        )


class FakeHedgeVenue:
    exchange = "lighter"
    symbol = "BTC"

    def __init__(self) -> None:
        self._book = TopOfBook(
            exchange="lighter",
            symbol="BTC",
            bid=Decimal("102"),
            ask=Decimal("103"),
            bid_size=Decimal("1"),
            ask_size=Decimal("1"),
            ts_exchange_ms=1,
            ts_local_ms=1,
        )

    async def connect(self) -> None:
        return None

    async def disconnect(self) -> None:
        return None

    def latest_top_of_book(self) -> TopOfBook:
        return self._book

    async def place_aggressive_limit(self, side: str, size: Decimal, reference_price: Decimal) -> VenueOrderAck:
        return VenueOrderAck(
            exchange="lighter",
            symbol="BTC",
            order_id="hedge-1",
            side=side,
            size=size,
            price=reference_price,
            ts_ms=3,
        )

    async def wait_fill(self, order_id: str, timeout_sec: float) -> VenueFillEvent | None:
        return VenueFillEvent(
            exchange="lighter",
            symbol="BTC",
            order_id=order_id,
            side="sell",
            filled_size=Decimal("0.1"),
            avg_price=Decimal("102"),
            ts_ms=4,
            raw_status="FILLED",
        )


class TestEdgeXLighterModules(unittest.TestCase):
    def test_spread_engine_long_signal(self) -> None:
        engine = EdgeXLighterSpreadEngine(
            long_threshold=Decimal("1"),
            short_threshold=Decimal("1"),
            min_signal_interval_ms=0,
        )
        edgex_bbo = TopOfBook(
            exchange="edgex",
            symbol="BTC",
            bid=Decimal("100"),
            ask=Decimal("101"),
            bid_size=Decimal("1"),
            ask_size=Decimal("1"),
            ts_exchange_ms=1,
            ts_local_ms=1,
        )
        lighter_bbo = TopOfBook(
            exchange="lighter",
            symbol="BTC",
            bid=Decimal("102"),
            ask=Decimal("103"),
            bid_size=Decimal("1"),
            ask_size=Decimal("1"),
            ts_exchange_ms=1,
            ts_local_ms=1,
        )

        signal = engine.evaluate(edgex_bbo, lighter_bbo, now_ms=100)
        self.assertIsNotNone(signal)
        self.assertEqual(signal.maker_side, "buy")
        self.assertEqual(signal.hedge_side, "sell")

    def test_position_risk_guard(self) -> None:
        guard = PositionRiskGuard(max_abs_position=Decimal("0.2"), max_net_exposure=Decimal("0.2"))
        state = PositionState(maker_position=Decimal("0.15"), hedge_position=Decimal("-0.05"))

        ok, reason = guard.can_open(state, maker_side="buy", quantity=Decimal("0.04"))
        self.assertTrue(ok)
        self.assertEqual(reason, "ok")

        bad, bad_reason = guard.can_open(state, maker_side="buy", quantity=Decimal("0.1"))
        self.assertFalse(bad)
        self.assertEqual(bad_reason, "max_abs_position_exceeded")

    def test_maker_taker_executor_completed(self) -> None:
        maker = FakeMakerVenue()
        hedge = FakeHedgeVenue()
        state = PositionState()
        guard = PositionRiskGuard(max_abs_position=Decimal("1"), max_net_exposure=Decimal("1"))
        latency = LatencyCollector(window_size=100)

        executor = MakerTakerExecutor(
            maker_venue=maker,
            hedge_venue=hedge,
            risk_guard=guard,
            position_state=state,
            order_size=Decimal("0.1"),
            maker_tick_size=Decimal("0.5"),
            hedge_slippage_bps=Decimal("20"),
            fill_timeout_sec=1.0,
            cancel_on_timeout=True,
            latency=latency,
        )

        signal = MakerTakerSignal(
            symbol="BTC",
            maker_exchange="edgex",
            hedge_exchange="lighter",
            maker_side="buy",
            hedge_side="sell",
            maker_price_hint=Decimal("101"),
            hedge_price_hint=Decimal("102"),
            spread_value=Decimal("2"),
            ts_ms=1,
        )

        outcome = asyncio.run(executor.execute(signal))
        self.assertEqual(outcome.status, "COMPLETED")
        self.assertEqual(outcome.reason, "ok")
        self.assertEqual(state.net_position, Decimal("0"))


if __name__ == "__main__":
    unittest.main()

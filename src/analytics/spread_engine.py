from __future__ import annotations

from decimal import Decimal

from analytics.models import MakerTakerSignal
from venues.models import TopOfBook


class EdgeXLighterSpreadEngine:
    """Signal engine adapted from the upstream edgeX + Lighter strategy.

    Long maker condition:
    - Lighter bid - EdgeX bid >= long_threshold

    Short maker condition:
    - EdgeX ask - Lighter ask >= short_threshold
    """

    def __init__(self, long_threshold: Decimal, short_threshold: Decimal, min_signal_interval_ms: int) -> None:
        self._long_threshold = long_threshold
        self._short_threshold = short_threshold
        self._min_signal_interval_ms = min_signal_interval_ms
        self._last_signal_ms = 0

    def evaluate(
        self,
        edgex_bbo: TopOfBook,
        lighter_bbo: TopOfBook,
        now_ms: int,
    ) -> MakerTakerSignal | None:
        if now_ms - self._last_signal_ms < self._min_signal_interval_ms:
            return None

        # edgeX maker buy (post-only), Lighter hedge sell
        long_spread = lighter_bbo.bid - edgex_bbo.bid
        if long_spread >= self._long_threshold:
            self._last_signal_ms = now_ms
            return MakerTakerSignal(
                symbol=edgex_bbo.symbol,
                maker_exchange=edgex_bbo.exchange,
                hedge_exchange=lighter_bbo.exchange,
                maker_side="buy",
                hedge_side="sell",
                maker_price_hint=edgex_bbo.ask,
                hedge_price_hint=lighter_bbo.bid,
                spread_value=long_spread,
                ts_ms=now_ms,
            )

        # edgeX maker sell (post-only), Lighter hedge buy
        short_spread = edgex_bbo.ask - lighter_bbo.ask
        if short_spread >= self._short_threshold:
            self._last_signal_ms = now_ms
            return MakerTakerSignal(
                symbol=edgex_bbo.symbol,
                maker_exchange=edgex_bbo.exchange,
                hedge_exchange=lighter_bbo.exchange,
                maker_side="sell",
                hedge_side="buy",
                maker_price_hint=edgex_bbo.bid,
                hedge_price_hint=lighter_bbo.ask,
                spread_value=short_spread,
                ts_ms=now_ms,
            )

        return None

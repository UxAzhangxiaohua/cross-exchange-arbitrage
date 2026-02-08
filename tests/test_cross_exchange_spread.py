import unittest

from config.models import (
    AppConfig,
    ExchangeConfig,
    ExecutionConfig,
    RuntimeConfig,
    StrategyConfig,
    WsServerConfig,
)
from core.models import Quote, now_ms
from strategy.cross_exchange_spread import CrossExchangeSpreadStrategy


def _build_config(min_spread_bps: float = 8.0) -> AppConfig:
    return AppConfig(
        ws_server=WsServerConfig(),
        runtime=RuntimeConfig(),
        strategy=StrategyConfig(
            min_spread_bps=min_spread_bps,
            max_quote_age_ms=1500,
            default_fee_bps=0.0,
            slippage_bps=0.0,
            min_notional_usdt=10.0,
        ),
        execution=ExecutionConfig(),
        exchanges={
            "binance": ExchangeConfig(enabled=True, symbols=["BTCUSDT"], fee_bps=0.0),
            "okx": ExchangeConfig(enabled=True, symbols=["BTC-USDT"], fee_bps=0.0),
        },
    )


class TestCrossExchangeSpreadStrategy(unittest.TestCase):
    def test_generates_signal_when_spread_is_enough(self) -> None:
        strategy = CrossExchangeSpreadStrategy(_build_config(min_spread_bps=3.0))
        ts = now_ms()

        q1 = Quote(
            exchange="binance",
            symbol="BTCUSDT",
            bid_price=100.0,
            bid_size=1.0,
            ask_price=101.0,
            ask_size=1.0,
            ts_exchange_ms=ts,
            ts_local_ms=ts,
        )
        q2 = Quote(
            exchange="okx",
            symbol="BTC-USDT",
            bid_price=102.0,
            bid_size=1.0,
            ask_price=103.0,
            ask_size=1.0,
            ts_exchange_ms=ts,
            ts_local_ms=ts,
        )

        self.assertEqual(strategy.on_quote(q1), [])
        signals = strategy.on_quote(q2)

        self.assertEqual(len(signals), 1)
        s = signals[0]
        self.assertEqual(s.buy_exchange, "binance")
        self.assertEqual(s.sell_exchange, "okx")
        self.assertEqual(s.symbol, "BTCUSDT")

    def test_ignores_stale_quotes(self) -> None:
        strategy = CrossExchangeSpreadStrategy(_build_config(min_spread_bps=1.0))
        ts = now_ms()

        stale_q = Quote(
            exchange="binance",
            symbol="ETHUSDT",
            bid_price=100.0,
            bid_size=1.0,
            ask_price=100.5,
            ask_size=1.0,
            ts_exchange_ms=ts - 5000,
            ts_local_ms=ts - 5000,
        )
        fresh_q = Quote(
            exchange="okx",
            symbol="ETH-USDT",
            bid_price=101.5,
            bid_size=1.0,
            ask_price=102.0,
            ask_size=1.0,
            ts_exchange_ms=ts,
            ts_local_ms=ts,
        )

        strategy.on_quote(stale_q)
        signals = strategy.on_quote(fresh_q)

        self.assertEqual(signals, [])


if __name__ == "__main__":
    unittest.main()

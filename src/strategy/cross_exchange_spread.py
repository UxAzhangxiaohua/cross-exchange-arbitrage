from __future__ import annotations

from dataclasses import dataclass

from config.models import AppConfig
from core.models import ArbitrageSignal, Quote, normalize_symbol, now_ms
from strategy.base import Strategy


@dataclass(slots=True)
class ExchangeFees:
    by_exchange: dict[str, float]
    default_bps: float

    def fee_rate(self, exchange: str) -> float:
        bps = self.by_exchange.get(exchange, self.default_bps)
        return bps / 10_000


class CrossExchangeSpreadStrategy(Strategy):
    def __init__(self, config: AppConfig) -> None:
        self._cfg = config.strategy
        self._latest: dict[str, dict[str, Quote]] = {}

        exchange_fees = {
            name: ex.fee_bps
            for name, ex in config.exchanges.items()
            if ex.fee_bps is not None
        }
        self._fees = ExchangeFees(
            by_exchange=exchange_fees,
            default_bps=config.strategy.default_fee_bps,
        )

    def on_quote(self, quote: Quote) -> list[ArbitrageSignal]:
        symbol = normalize_symbol(quote.symbol)
        per_symbol = self._latest.setdefault(symbol, {})
        per_symbol[quote.exchange] = quote

        now = now_ms()
        valid_quotes = {
            ex: q
            for ex, q in per_symbol.items()
            if now - q.ts_local_ms <= self._cfg.max_quote_age_ms
        }
        if len(valid_quotes) < 2:
            return []

        exchanges = list(valid_quotes.keys())
        signals: list[ArbitrageSignal] = []

        for buy_exchange in exchanges:
            for sell_exchange in exchanges:
                if buy_exchange == sell_exchange:
                    continue

                buy_q = valid_quotes[buy_exchange]
                sell_q = valid_quotes[sell_exchange]

                if buy_q.ask_price <= 0 or sell_q.bid_price <= 0:
                    continue

                slippage_rate = self._cfg.slippage_bps / 10_000
                buy_fee_rate = self._fees.fee_rate(buy_exchange)
                sell_fee_rate = self._fees.fee_rate(sell_exchange)

                cost_per_unit = buy_q.ask_price * (1 + buy_fee_rate + slippage_rate)
                revenue_per_unit = sell_q.bid_price * (1 - sell_fee_rate - slippage_rate)
                edge_per_unit = revenue_per_unit - cost_per_unit

                if edge_per_unit <= 0:
                    continue

                spread_bps = (edge_per_unit / buy_q.ask_price) * 10_000
                if spread_bps < self._cfg.min_spread_bps:
                    continue

                executable_base_size = min(buy_q.ask_size, sell_q.bid_size)
                executable_notional = executable_base_size * buy_q.ask_price
                if executable_notional < self._cfg.min_notional_usdt:
                    continue

                expected_profit = executable_base_size * edge_per_unit

                signals.append(
                    ArbitrageSignal(
                        symbol=symbol,
                        buy_exchange=buy_exchange,
                        sell_exchange=sell_exchange,
                        buy_price=buy_q.ask_price,
                        sell_price=sell_q.bid_price,
                        expected_spread_bps=spread_bps,
                        expected_profit_usdt=expected_profit,
                        executable_notional_usdt=executable_notional,
                        ts_ms=now,
                    )
                )

        signals.sort(key=lambda x: x.expected_spread_bps, reverse=True)
        return signals

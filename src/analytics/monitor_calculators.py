from __future__ import annotations

from decimal import Decimal

from analytics.market_view_models import CrossExchangeSpread, FundingRate, FundingRateDiff, MarketBbo


def compute_pairwise_spreads(
    bbo_by_exchange: dict[str, MarketBbo],
    taker_fees_bps: dict[str, float] | None = None,
) -> list[CrossExchangeSpread]:
    fee_map = taker_fees_bps or {}
    exchanges = sorted(bbo_by_exchange.keys())
    spreads: list[CrossExchangeSpread] = []

    for buy_exchange in exchanges:
        buy_bbo = bbo_by_exchange[buy_exchange]
        if buy_bbo.ask <= 0:
            continue

        for sell_exchange in exchanges:
            if sell_exchange == buy_exchange:
                continue
            sell_bbo = bbo_by_exchange[sell_exchange]
            if sell_bbo.bid <= 0:
                continue

            open_spread = sell_bbo.bid - buy_bbo.ask
            close_spread = buy_bbo.bid - sell_bbo.ask
            spread_abs = open_spread + close_spread
            gross_spread_bps = (spread_abs / buy_bbo.ask) * Decimal("10000")
            round_trip_fee_bps = Decimal(str((fee_map.get(buy_exchange, 0.0) + fee_map.get(sell_exchange, 0.0)) * 2))
            net_spread_bps = gross_spread_bps - round_trip_fee_bps
            spreads.append(
                CrossExchangeSpread(
                    symbol=buy_bbo.symbol,
                    buy_exchange=buy_exchange,
                    sell_exchange=sell_exchange,
                    buy_ask=buy_bbo.ask,
                    sell_bid=sell_bbo.bid,
                    spread_abs=spread_abs,
                    spread_bps=net_spread_bps,
                    gross_spread_bps=gross_spread_bps,
                    total_fee_bps=round_trip_fee_bps,
                )
            )

    spreads.sort(key=lambda item: item.spread_bps, reverse=True)
    return spreads


def compute_pairwise_funding_diffs(
    funding_by_exchange: dict[str, FundingRate],
    positive_only: bool = True,
) -> list[FundingRateDiff]:
    exchanges = sorted(funding_by_exchange.keys())
    diffs: list[FundingRateDiff] = []

    for long_exchange in exchanges:
        long_funding = funding_by_exchange[long_exchange]
        for short_exchange in exchanges:
            if short_exchange == long_exchange:
                continue
            short_funding = funding_by_exchange[short_exchange]

            diff_rate = short_funding.rate - long_funding.rate
            diff_bps = diff_rate * Decimal("10000")
            if positive_only and diff_bps <= 0:
                continue
            diffs.append(
                FundingRateDiff(
                    symbol=long_funding.symbol,
                    long_exchange=long_exchange,
                    short_exchange=short_exchange,
                    diff_rate=diff_rate,
                    diff_bps=diff_bps,
                )
            )

    diffs.sort(key=lambda item: item.diff_bps, reverse=True)
    return diffs

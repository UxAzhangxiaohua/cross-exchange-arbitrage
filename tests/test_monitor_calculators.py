import unittest
from decimal import Decimal

from analytics.market_view_models import FundingRate, MarketBbo
from analytics.monitor_calculators import compute_pairwise_funding_diffs, compute_pairwise_spreads


class TestMonitorCalculators(unittest.TestCase):
    def test_pairwise_spreads(self) -> None:
        bbo = {
            "binance": MarketBbo("binance", "BTC", Decimal("100"), Decimal("101"), Decimal("1"), Decimal("1"), 1),
            "okx": MarketBbo("okx", "BTC", Decimal("103"), Decimal("104"), Decimal("1"), Decimal("1"), 1),
        }
        spreads = compute_pairwise_spreads(bbo)
        self.assertEqual(len(spreads), 2)
        self.assertEqual(spreads[0].buy_exchange, "binance")
        self.assertEqual(spreads[0].sell_exchange, "okx")
        self.assertGreater(spreads[0].spread_bps, Decimal("0"))

    def test_pairwise_funding_diffs(self) -> None:
        funding = {
            "binance": FundingRate("binance", "BTC", Decimal("0.0001"), None, 1),
            "okx": FundingRate("okx", "BTC", Decimal("-0.0002"), None, 1),
        }
        diffs = compute_pairwise_funding_diffs(funding)
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0].long_exchange, "okx")
        self.assertEqual(diffs[0].short_exchange, "binance")
        self.assertGreater(diffs[0].diff_bps, Decimal("0"))

    def test_spread_after_round_trip_taker_fees(self) -> None:
        bbo = {
            "binance": MarketBbo("binance", "BTC", Decimal("100"), Decimal("100"), Decimal("1"), Decimal("1"), 1),
            "okx": MarketBbo("okx", "BTC", Decimal("100.06"), Decimal("100.07"), Decimal("1"), Decimal("1"), 1),
        }
        spreads = compute_pairwise_spreads(
            bbo,
            taker_fees_bps={
                "binance": 4.5,
                "okx": 5.0,
            },
        )
        best = spreads[0]
        self.assertAlmostEqual(float(best.gross_spread_bps), -1.0, places=6)
        self.assertAlmostEqual(float(best.total_fee_bps), 19.0, places=6)
        self.assertAlmostEqual(float(best.spread_bps), -20.0, places=6)


if __name__ == "__main__":
    unittest.main()

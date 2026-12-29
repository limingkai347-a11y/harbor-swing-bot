"""Offline unit tests for the strategy logic. Run: python3 -m unittest -v"""
import math
import unittest

from strategy import (
    PortfolioState,
    StrategyConfig,
    plan_orders,
    realized_annual_vol,
    target_weights,
    trend_strength,
)


def series(start: float, drift: float, hours: int = 200, wiggle: float = 0.0):
    return [
        start * math.exp(drift * i) * (1 + wiggle * math.sin(i / 7.0))
        for i in range(hours)
    ]


class TrendTests(unittest.TestCase):
    def setUp(self):
        self.cfg = StrategyConfig()

    def test_uptrend_has_strength(self):
        self.assertGreater(trend_strength(series(100, 0.001), self.cfg), 0)

    def test_downtrend_has_no_strength(self):
        self.assertEqual(trend_strength(series(100, -0.001), self.cfg), 0.0)

    def test_short_history_has_no_strength(self):
        self.assertEqual(trend_strength(series(100, 0.001, hours=30), self.cfg), 0.0)

    def test_vol_positive_with_wiggle(self):
        self.assertGreater(realized_annual_vol(series(100, 0, wiggle=0.02), 72), 0)


class WeightTests(unittest.TestCase):
    def setUp(self):
        self.cfg = StrategyConfig()
        self.closes = {
            "BTC-USD": series(90000, 0.0008),
            "ETH-USD": series(3000, -0.0005),
            "SOL-USD": series(180, 0.0003),
        }

    def test_exposure_caps_respected(self):
        state = PortfolioState(equity=100_000, peak_equity=100_000)
        w = target_weights(self.closes, state, self.cfg)
        self.assertLessEqual(sum(w.values()), self.cfg.max_total_exposure + 1e-9)
        for v in w.values():
            self.assertLessEqual(v, self.cfg.max_asset_exposure + 1e-9)
        self.assertEqual(w["ETH-USD"], 0.0)  # downtrend excluded

    def test_drawdown_breaker_flattens(self):
        state = PortfolioState(equity=94_000, peak_equity=100_000)
        w = target_weights(self.closes, state, self.cfg)
        self.assertTrue(all(v == 0.0 for v in w.values()))

    def test_drawdown_halves_exposure(self):
        full = target_weights(
            self.closes, PortfolioState(100_000, 100_000), self.cfg)
        halved = target_weights(
            self.closes, PortfolioState(96_500, 100_000), self.cfg)
        self.assertAlmostEqual(sum(halved.values()), sum(full.values()) / 2, places=6)


class OrderPlanTests(unittest.TestCase):
    def setUp(self):
        self.cfg = StrategyConfig()

    def test_buys_planned_for_new_positions(self):
        state = PortfolioState(equity=100_000, peak_equity=100_000, position_values={})
        orders = plan_orders({"BTC-USD": 0.10, "ETH-USD": 0.0, "SOL-USD": 0.0},
                             state, self.cfg)
        self.assertEqual(len(orders), 1)
        self.assertEqual((orders[0].side, orders[0].notional_usd), ("buy", 10_000.0))

    def test_tiny_delta_skipped_but_full_exit_trades(self):
        state = PortfolioState(
            equity=100_000, peak_equity=100_000,
            position_values={"BTC-USD": 10_500, "SOL-USD": 500})
        orders = plan_orders({"BTC-USD": 0.10, "ETH-USD": 0.0, "SOL-USD": 0.0},
                             state, self.cfg)
        # BTC delta -$500 is below the 2% threshold: skipped.
        # SOL full exit of $500: always trades.
        self.assertEqual([(o.symbol, o.side) for o in orders], [("SOL-USD", "sell")])

    def test_sells_before_buys(self):
        state = PortfolioState(
            equity=100_000, peak_equity=100_000,
            position_values={"ETH-USD": 10_000})
        orders = plan_orders({"BTC-USD": 0.10, "ETH-USD": 0.0, "SOL-USD": 0.0},
                             state, self.cfg)
        self.assertEqual([o.side for o in orders], ["sell", "buy"])


if __name__ == "__main__":
    unittest.main()

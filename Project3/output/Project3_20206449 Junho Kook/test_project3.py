"""Numerical and data-integrity regression tests; no network or output files."""

import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

import project3 as p


class OptimizationTests(unittest.TestCase):
    def test_known_two_asset_optima(self):
        cov = np.diag([0.04, 0.09])
        mean = np.array([0.08, 0.14])
        np.testing.assert_allclose(p.solve_gmv(cov), [9 / 13, 4 / 13], atol=1e-6)
        # excess/variance = [0.06/0.04, 0.12/0.09] => [9/17, 8/17].
        np.testing.assert_allclose(p.solve_tangency(mean, cov, 0.02), [9 / 17, 8 / 17], atol=1e-6)

    def test_boundary_tangency_excludes_unrewarded_independent_asset(self):
        w = p.solve_tangency(np.array([0.0, 0.12]), np.diag([0.04, 0.09]), 0.02)
        np.testing.assert_allclose(w, [0, 1], atol=1e-7)

    def test_no_positive_excess_return_is_explicit_error(self):
        with self.assertRaisesRegex(ValueError, "positive-excess"):
            p.solve_tangency(np.array([0.01, 0.02]), np.eye(2), 0.03)

    def test_frontier_targets_and_cal(self):
        mean, cov = np.array([0.08, 0.14]), np.diag([0.04, 0.09])
        gmv = p.solve_gmv(cov)
        frontier, weights = p.efficient_frontier(mean, cov, gmv, 25)
        expected_weights = (0.14 - frontier.return_annual.to_numpy()) / 0.06
        np.testing.assert_allclose(weights[:, 0], expected_weights, atol=1e-7)
        self.assertTrue((frontier.volatility_annual.diff().dropna() >= 0).all())


class DataIntegrityTests(unittest.TestCase):
    def daily(self):
        dates = pd.bdate_range(p.START, "2013-12-31")
        return pd.Series(100 + np.arange(len(dates), dtype=float), index=dates)

    def test_missing_month_is_not_silently_bridged(self):
        series = self.daily()
        series = series[series.index.to_period("M") != pd.Period("1995-06")]
        with self.assertRaisesRegex(ValueError, "insufficient monthly coverage"):
            p.monthly_observations(series, "test", p.PRICE_MONTHS)

    def test_truncated_month_end_is_rejected(self):
        series = self.daily().loc[:"2013-12-18"]
        with self.assertRaisesRegex(ValueError, "stale month-end"):
            p.monthly_observations(series, "test", p.PRICE_MONTHS)

    def test_december_cutoff_and_independent_market_calendars(self):
        series = self.daily()
        daily = {label: series.copy() for label in p.TICKERS}
        daily["Nikkei 225"] = daily["Nikkei 225"].drop(pd.Timestamp("1991-01-31"))
        rf = pd.Series(6.0, index=series.index)
        prices, last_dates, returns, rates, _ = p.prepare_monthly(daily, rf)
        self.assertEqual(returns.shape, (276, 4))
        self.assertEqual(last_dates.loc["1991-01", "Nikkei 225"], pd.Timestamp("1991-01-30"))
        self.assertEqual(last_dates.loc["1991-01", "S&P 500"], pd.Timestamp("1991-01-31"))
        self.assertEqual(last_dates.loc["2013-12", "S&P 500"], pd.Timestamp("2013-12-30"))
        self.assertEqual(prices.loc["2013-12", "S&P 500"], series.loc["2013-12-30"])
        np.testing.assert_allclose(rates, 0.005)

    def test_duplicate_dates_rejected(self):
        series = pd.Series([100, 101], index=pd.to_datetime(["1991-01-02"] * 2))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            p.validate_daily(series, "test", positive=True)


class ActualDataTests(unittest.TestCase):
    @unittest.skipUnless((p.ROOT / "data/raw/fred_DTB3.json").exists(), "download source data first")
    def test_complete_offline_analysis_and_plot_rendering(self):
        # Network calls must not be needed to reproduce the actual-data results.
        with patch("requests.get", side_effect=AssertionError("Unexpected network")), \
             patch("yfinance.Ticker", side_effect=AssertionError("Unexpected network")):
            daily, rf = p.load_data(p.ROOT / "data/raw", offline=True)
            result = p.analyze(daily, rf)
        self.assertEqual(len(result.frontier), 150)
        self.assertEqual(result.monthly_returns.shape, (276, 4))
        import os
        os.environ["MPLCONFIGDIR"] = str(p.ROOT / ".runtime/matplotlib")
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig = p.plot_analysis(result)
        fig.canvas.draw()  # Render in memory: no figure artifact is saved.
        self.assertGreater(len(fig.axes[0].lines), 2)
        plt.close(fig)


if __name__ == "__main__":
    unittest.main(verbosity=2)

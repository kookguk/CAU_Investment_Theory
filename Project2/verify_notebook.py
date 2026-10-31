"""Offline checks only: do not download Yahoo data or execute the real backtest.

Run: MPLBACKEND=Agg python3 verify_notebook.py
All generated test artifacts are kept in an automatically deleted temporary folder.
"""
import ast
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "project2_mpl_cache"))

import numpy as np
import pandas as pd

NOTEBOOK = Path(__file__).with_name("Investment_Project2.ipynb")
nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
CODE = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]


class NotebookChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="project2_offline_")
        cls.old_cwd = Path.cwd()
        os.chdir(cls.temp.name)
        cls.ns = {}
        # Import/setup cell, then only function definitions from the other cells.
        exec(CODE[1], cls.ns)
        for source in CODE[2:]:
            tree = ast.parse(source)
            functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
            exec(compile(ast.Module(body=functions, type_ignores=[]), "notebook", "exec"), cls.ns)

    @classmethod
    def tearDownClass(cls):
        os.chdir(cls.old_cwd)
        cls.temp.cleanup()

    def example(self):
        # Gap crosses +20 on the 100 -> 1000 jump. That jump MUST be missed.
        idx = pd.bdate_range("2001-01-01", periods=47)
        close = pd.Series([100.] * 42 + [100., 1000., 1000., 1000., 100.], index=idx)
        return self.ns["backtest"](close, str(idx[42].date()), str(idx[-1].date()))

    def test_notebook_syntax_and_unexecuted_state(self):
        self.assertEqual(nb["nbformat"], 4)
        for cell in nb["cells"]:
            if cell["cell_type"] == "code":
                self.assertEqual(cell["outputs"], [])
                self.assertIsNone(cell["execution_count"])
                source = "".join(cell["source"])
                if not source.startswith("%pip"):
                    compile(source, "notebook", "exec")

    def test_park_boundaries_repeated_signals_and_reset(self):
        self.ns["check_signal_rules"]()
        result = self.ns["apply_signals"](pd.Series([21., 30., 20., -20., -21., -25., 21.]))
        trade = result.Position.diff().fillna(result.Position)
        self.assertEqual(trade.eq(1).sum(), 2)
        self.assertEqual(trade.eq(-1).sum(), 1)
        self.assertEqual(self.ns["apply_signals"](pd.Series([0.])).Position.iloc[0], 0)

    def test_known_returns_lag_wealth_and_drawdown(self):
        data = self.example()
        self.ns["validate_backtest"](data)
        np.testing.assert_array_equal(data.Position, [0, 1, 1, 1, 1])
        np.testing.assert_allclose(data.StrategyReturn.iloc[1:], [0., 0., 0., -0.9])
        np.testing.assert_allclose(data.BuyHoldReturn.iloc[1:], [9., 0., 0., -0.9])
        np.testing.assert_allclose(data.StrategyWealth, [1., 1., 1., 1., 0.1])
        self.assertAlmostEqual(data.BuyHoldWealth.iloc[-1], 1.)
        self.assertAlmostEqual(data.StrategyDrawdown.min(), -0.9)
        self.assertAlmostEqual(data.MA21.iloc[1], (20 * 100 + 1000) / 21)
        self.assertAlmostEqual(data.MA42.iloc[1], (41 * 100 + 1000) / 42)
        daily, performance, activity = self.ns["summarize"](data)
        self.assertEqual(daily.loc["Observations", "MA strategy"], 4)
        self.assertAlmostEqual(daily.loc["Mean (%)", "MA strategy"], -22.5)
        self.assertAlmostEqual(daily.loc["Sample SD (%)", "MA strategy"], 45.)
        self.assertAlmostEqual(performance.loc["Annualized volatility (%)", "MA strategy"], 45 * np.sqrt(252))
        self.assertAlmostEqual(performance.loc["Sharpe ratio (rf=0)", "MA strategy"], -0.5 * np.sqrt(252))
        self.assertAlmostEqual(performance.loc["Maximum drawdown (%)", "MA strategy"], -90.)
        years = (data.index[-1] - data.index[0]).days / 365.25
        self.assertAlmostEqual(performance.loc["CAGR (%)", "MA strategy"], (0.1 ** (1 / years) - 1) * 100)
        self.assertEqual(activity.loc["Cash return days", "MA strategy"], 1)
        self.assertEqual(activity.loc["Invested return days (%)", "MA strategy"], 75.)

    def test_cash_only_and_first_close_buy(self):
        idx = pd.bdate_range("2002-01-01", periods=50)
        constant = pd.Series(100., index=idx)
        data = self.ns["backtest"](constant, str(idx[42].date()), str(idx[-1].date()))
        self.ns["validate_backtest"](data)
        self.assertTrue(data.Position.eq(0).all())
        daily, perf, activity = self.ns["summarize"](data)
        self.assertTrue(np.isnan(perf.loc["Sharpe ratio (rf=0)", "MA strategy"]))
        self.assertEqual(daily.loc["Observations", "MA strategy"], 7)
        self.assertEqual(activity.loc["Entries", "MA strategy"], 0)
        rising = pd.Series(100. + np.arange(50) * 4., index=idx)
        data = self.ns["backtest"](rising, str(idx[42].date()), str(idx[-1].date()))
        self.assertEqual(data.Position.iloc[0], 1)
        self.assertEqual(data.Trade.iloc[0], 1)
        self.assertTrue(np.isnan(data.StrategyReturn.iloc[0]))
        np.testing.assert_allclose(data.StrategyReturn.iloc[1:], data.BuyHoldReturn.iloc[1:])

    def test_final_close_trade_convention(self):
        idx = pd.bdate_range("2003-01-01", periods=45)
        close = pd.Series([100.] * 44 + [1000.], index=idx)
        data = self.ns["backtest"](close, str(idx[42].date()), str(idx[-1].date()))
        self.ns["validate_backtest"](data)
        _, _, activity = self.ns["summarize"](data)
        self.assertEqual(activity.loc["Entries", "MA strategy"], 1)
        self.assertEqual(activity.loc["Exits", "MA strategy"], 0)
        self.assertEqual(data.StrategyWealth.iloc[-1], 1.)

    def test_all_cells_offline_with_mock_yahoo(self):
        # Synthetic business dates are test fixtures only, never the real dataset.
        # This checks plotting, display, export, metadata, both periods and downloads.
        calls = []

        def fake_download(ticker, **kwargs):
            calls.append((ticker, kwargs))
            start = pd.Timestamp(kwargs["start"])
            end = pd.Timestamp(kwargs["end"]) - pd.Timedelta(days=1)
            idx = pd.bdate_range(start, end)
            if start.year == 2019:
                idx = idx[idx != pd.Timestamp("2020-01-01")]
            x = np.arange(len(idx))
            close = 1000. + 0.15 * x + 100 * np.sin(x / 25.)
            frame = pd.DataFrame({"Close": close}, index=idx)
            if start.year == 2019:
                frame.columns = pd.MultiIndex.from_tuples([("Close", "^GSPC")])
            return frame

        with patch.object(self.ns["yf"], "download", side_effect=fake_download), \
                patch.object(self.ns["plt"], "show"), \
                patch("IPython.display.display"):
            # Replace visible display only; all other notebook operations run normally.
            self.ns["display"] = lambda *args, **kwargs: None
            for source in CODE[2:]:
                exec(compile(source, "notebook", "exec"), self.ns)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][1]["start"], "1999-07-01")
        self.assertEqual(calls[0][1]["end"], "2006-01-01")
        self.assertEqual(calls[1][1]["start"], "2019-07-01")
        self.assertEqual(calls[1][1]["end"], "2026-01-01")
        for _, kwargs in calls:
            self.assertFalse(kwargs["auto_adjust"])
            self.assertEqual(kwargs["interval"], "1d")
        for period in ["2000_2005", "2020_2025"]:
            self.assertTrue((Path("project2_results") / f"{period}_charts.png").is_file())
            for suffix in ["daily", "descriptive", "performance", "activity"]:
                self.assertTrue((Path("project2_results") / f"{period}_{suffix}.csv").is_file())
            text = (Path("project2_results") / f"{period}_summary.md").read_text()
            self.assertIn("\n-", text)
            self.assertNotIn("\\n", text)
        self.assertTrue(Path("project2_results.zip").is_file())
        self.assertTrue(Path("project2_results/run_manifest.json").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Investment Project 3: international mean-variance analysis.

Run: python project3.py [--offline] [--refresh] [--show-plot] [--export-dir PATH]
Tables are printed by default. --export-dir writes numerical CSVs and the figure.
Use build_submission.py to also generate the English report and submission ZIP.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from io import StringIO
from itertools import combinations
import json
import os
from pathlib import Path
import time

import numpy as np
import pandas as pd
import requests
from scipy.optimize import minimize
import yfinance as yf


ROOT = Path(__file__).resolve().parent
TICKERS = {"DAX": "^GDAXI", "FTSE 100": "^FTSE", "Nikkei 225": "^N225", "S&P 500": "^GSPC"}
START = "1990-12-01"  # December baseline is needed for January 1991 returns.
END = "2013-12-30"    # Includes this day, excludes December 31, per assignment.
YAHOO_END = "2013-12-31"  # Yahoo's end parameter is exclusive.
PRICE_MONTHS = pd.period_range("1990-12", "2013-12", freq="M")
RETURN_MONTHS = PRICE_MONTHS[1:]
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"


@dataclass
class Analysis:
    monthly_prices: pd.DataFrame
    month_last_dates: pd.DataFrame
    monthly_returns: pd.DataFrame
    monthly_rf: pd.Series
    coverage: pd.DataFrame
    statistics: pd.DataFrame
    correlation: pd.DataFrame
    covariance_monthly: pd.DataFrame
    weights: pd.DataFrame
    portfolios: pd.DataFrame
    frontier: pd.DataFrame
    frontier_weights: pd.DataFrame
    rf_annual: float


def validate_daily(series: pd.Series, label: str, *, positive: bool) -> pd.Series:
    """Keep actual dated observations; never forward-fill or interpolate."""
    series = series.copy()
    series.index = pd.DatetimeIndex(series.index)
    if series.index.tz is not None:
        # Preserve each exchange's local trading date, rather than UTC shifting.
        series.index = series.index.tz_localize(None)
    series.index = series.index.normalize()
    if series.index.has_duplicates:
        raise ValueError(f"{label}: duplicate observation dates")
    series = pd.to_numeric(series, errors="raise").sort_index().loc[START:END]
    series = series.dropna()
    if series.empty or not np.isfinite(series.to_numpy()).all():
        raise ValueError(f"{label}: empty or non-finite observations")
    if positive and (series <= 0).any():
        raise ValueError(f"{label}: nonpositive index closing price")
    return series.rename(label)


def read_cache(path: Path, source: str, symbol: str) -> pd.Series:
    payload = json.loads(path.read_text(encoding="utf-8"))
    expected = {"schema": 1, "source": source, "symbol": symbol, "start": START, "end_inclusive": END}
    if any(payload.get(k) != v for k, v in expected.items()):
        raise ValueError(f"Cache metadata mismatch: {path}; use --refresh")
    frame = pd.DataFrame(payload["observations"])
    return pd.Series(frame["value"].to_numpy(), index=pd.to_datetime(frame["date"]), name=symbol)


def write_cache(path: Path, series: pd.Series, source: str, symbol: str, url: str) -> None:
    payload = {
        "schema": 1, "source": source, "symbol": symbol, "url": url,
        "start": START, "end_inclusive": END,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "field": "Close (auto_adjust=False)" if source == "Yahoo Finance" else "DTB3 (percent per annum, discount basis)",
        "observations": [{"date": date.strftime("%Y-%m-%d"), "value": float(value)}
                         for date, value in series.items()],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def retry_download(function, label: str):
    errors = []
    for attempt in range(3):
        try:
            return function()
        except Exception as error:
            errors.append(f"{type(error).__name__}: {error}")
            if attempt < 2:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"{label}: download failed after 3 attempts. No data were fabricated. "
                       "Check connectivity/provider access, then retry. Details: " + " | ".join(errors))


def load_data(cache_dir: Path, *, offline: bool = False, refresh: bool = False):
    if offline and refresh:
        raise ValueError("--offline and --refresh cannot be combined")
    runtime = ROOT / ".runtime"
    runtime.mkdir(exist_ok=True)
    yf.set_tz_cache_location(str(runtime / "yfinance"))
    yf.config.debug.hide_exceptions = False
    daily = {}
    for label, ticker in TICKERS.items():
        path = cache_dir / f"yahoo_{ticker.lstrip('^')}.json"
        if path.exists() and not refresh:
            series = read_cache(path, "Yahoo Finance", ticker)
            print(f"[cache] {label}: {path.name}", flush=True)
        else:
            if offline:
                raise FileNotFoundError(f"Offline cache missing: {path}")
            print(f"[download] Yahoo Finance {ticker}", flush=True)

            def download(ticker=ticker):
                frame = yf.Ticker(ticker).history(
                    start=START, end=YAHOO_END, interval="1d", auto_adjust=False,
                    back_adjust=False, repair=False, actions=False,
                    timeout=30,
                )
                if frame.empty or "Close" not in frame:
                    raise ValueError(f"No closing prices for {ticker}")
                return validate_daily(frame["Close"], ticker, positive=True)

            series = retry_download(download, ticker)
            monthly_observations(series, ticker, PRICE_MONTHS)
            write_cache(path, series, "Yahoo Finance", ticker,
                        f"https://finance.yahoo.com/quote/{ticker}/history/")
        daily[label] = validate_daily(series, label, positive=True)

    path = cache_dir / "fred_DTB3.json"
    if path.exists() and not refresh:
        rf = read_cache(path, "FRED", "DTB3")
        print(f"[cache] DTB3: {path.name}", flush=True)
    else:
        if offline:
            raise FileNotFoundError(f"Offline cache missing: {path}")
        print("[download] FRED DTB3", flush=True)

        def download_rf():
            response = requests.get(FRED_URL, params={"id": "DTB3", "cosd": START, "coed": END}, timeout=45)
            response.raise_for_status()
            frame = pd.read_csv(StringIO(response.text), na_values=["."])
            if "DTB3" not in frame or len(frame.columns) != 2:
                raise ValueError("FRED response does not contain expected DTB3 data")
            series = pd.Series(frame["DTB3"].to_numpy(), index=pd.to_datetime(frame.iloc[:, 0]))
            return validate_daily(series, "DTB3", positive=False)

        rf = retry_download(download_rf, "DTB3")
        monthly_observations(rf, "DTB3", PRICE_MONTHS)
        write_cache(path, rf, "FRED", "DTB3", FRED_URL + f"?id=DTB3&cosd={START}&coed={END}")
    return daily, validate_daily(rf, "DTB3", positive=False)


def monthly_observations(series: pd.Series, label: str, months: pd.PeriodIndex):
    """Aggregate separately by market so different holidays do not drop prices."""
    groups = series.groupby(series.index.to_period("M"))
    counts = groups.size().reindex(months, fill_value=0)
    # A missing or severely truncated month must stop the analysis, not disappear.
    if (counts < 10).any():
        raise ValueError(f"{label}: insufficient monthly coverage: {counts[counts < 10].to_dict()}")
    last_dates = pd.Series(series.index, index=series.index).groupby(series.index.to_period("M")).last().reindex(months)
    cutoff = pd.Series([min(month.end_time.normalize(), pd.Timestamp(END)) for month in months], index=months)
    stale = (cutoff - last_dates).dt.days > 7
    if stale.any():
        raise ValueError(f"{label}: stale month-end observations: {last_dates[stale].to_dict()}")
    return groups.last().reindex(months), last_dates, counts


def prepare_monthly(daily: dict[str, pd.Series], rf_daily: pd.Series):
    prices, dates, coverage = {}, {}, []
    for label in TICKERS:
        series = validate_daily(daily[label], label, positive=True)
        prices[label], dates[label], counts = monthly_observations(series, label, PRICE_MONTHS)
        coverage.append({"series": label, "first_date": series.index.min().date().isoformat(),
                         "last_date": series.index.max().date().isoformat(), "daily_observations": len(series),
                         "months": len(counts), "minimum_observations_per_month": int(counts.min())})
    monthly_prices = pd.DataFrame(prices)
    returns = monthly_prices.pct_change(fill_method=None).reindex(RETURN_MONTHS)
    if returns.shape != (276, 4) or not np.isfinite(returns.to_numpy()).all():
        raise ValueError("Expected 276 complete monthly returns for all four markets")
    rf_daily = validate_daily(rf_daily, "DTB3", positive=False)
    _, _, counts = monthly_observations(rf_daily, "DTB3", PRICE_MONTHS)
    # Assignment convention: monthly average annual discount quote / 100 / 12.
    # This is an approximation, NOT an exact realized one-month T-bill return.
    rf = (rf_daily.groupby(rf_daily.index.to_period("M")).mean() / 1200).reindex(RETURN_MONTHS)
    if not np.isfinite(rf.to_numpy()).all():
        raise ValueError("Missing monthly risk-free rates")
    coverage.append({"series": "DTB3", "first_date": rf_daily.index.min().date().isoformat(),
                     "last_date": rf_daily.index.max().date().isoformat(), "daily_observations": len(rf_daily),
                     "months": len(counts), "minimum_observations_per_month": int(counts.min())})
    return monthly_prices, pd.DataFrame(dates), returns, rf.rename("risk_free_monthly"), pd.DataFrame(coverage).set_index("series")


def describe_returns(returns: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "mean_monthly": returns.mean(), "mean_annual": 12 * returns.mean(),
        "std_monthly": returns.std(ddof=1), "std_annual": np.sqrt(12) * returns.std(ddof=1),
        "min_monthly": returns.min(), "max_monthly": returns.max(),
    })


def checked_solution(result, *, expected_sum: float = 1.0) -> np.ndarray:
    weights = np.asarray(result.x)
    if not result.success or not np.isfinite(weights).all():
        raise RuntimeError(f"Optimization failed: {result.message}")
    if weights.min() < -1e-8 or abs(weights.sum() - expected_sum) > 1e-7:
        raise RuntimeError("Optimization returned infeasible weights")
    # Remove only numerical negative zero, not economically meaningful positions.
    weights = np.maximum(weights, 0)
    return weights / weights.sum()


def solve_gmv(covariance: np.ndarray) -> np.ndarray:
    n = len(covariance)
    result = minimize(lambda w: w @ covariance @ w, np.full(n, 1 / n),
                      jac=lambda w: 2 * covariance @ w, method="SLSQP",
                      bounds=[(0, 1)] * n,
                      constraints={"type": "eq", "fun": lambda w: w.sum() - 1,
                                   "jac": lambda w: np.ones(n)},
                      options={"ftol": 1e-13, "maxiter": 2000})
    return checked_solution(result)


def solve_tangency(mean: np.ndarray, covariance: np.ndarray, rf: float) -> np.ndarray:
    """Globally maximize positive Sharpe via an equivalent convex quadratic.

    For e = mean - rf and y = w / (e'w), solve min y'Cov y with
    e'y = 1, y >= 0; normalize w = y / sum(y). Scaling e improves conditioning.
    The equivalence requires at least one asset with positive expected excess return.
    """
    excess = mean - rf
    if excess.max() <= 0:
        raise ValueError("No positive-excess-return asset: a positive-slope CAL is unavailable")
    scaled = excess / excess.max()
    start = np.zeros(len(mean))
    start[excess.argmax()] = 1
    result = minimize(lambda y: y @ covariance @ y, start,
                      jac=lambda y: 2 * covariance @ y, method="SLSQP",
                      bounds=[(0, None)] * len(mean),
                      constraints={"type": "eq", "fun": lambda y: scaled @ y - 1,
                                   "jac": lambda y: scaled},
                      options={"ftol": 1e-13, "maxiter": 2000})
    if (not result.success or not np.isfinite(result.x).all() or
            result.x.min() < -1e-8 or abs(scaled @ result.x - 1) > 1e-7):
        raise RuntimeError(f"Tangency optimization failed: {result.message}")
    weights = np.maximum(result.x, 0)
    return weights / weights.sum()


def efficient_frontier(mean: np.ndarray, covariance: np.ndarray, gmv: np.ndarray, points: int):
    if points < 3:
        raise ValueError("At least three frontier points are required")
    upper = np.eye(len(mean))[mean.argmax()]
    targets = np.linspace(mean @ gmv, mean.max(), points)
    weights = [gmv]
    for target in targets[1:-1]:
        fraction = (target - targets[0]) / (targets[-1] - targets[0])
        initial = (1 - fraction) * gmv + fraction * upper
        result = minimize(lambda w: w @ covariance @ w, initial,
                          jac=lambda w: 2 * covariance @ w, method="SLSQP",
                          bounds=[(0, 1)] * len(mean),
                          constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1,
                                        "jac": lambda w: np.ones(len(mean))},
                                       {"type": "eq", "fun": lambda w, t=target: mean @ w - t,
                                        "jac": lambda w: mean}],
                          options={"ftol": 1e-13, "maxiter": 2000})
        w = checked_solution(result)
        if abs(mean @ w - target) > 1e-7:
            raise RuntimeError("Efficient frontier target return not attained")
        weights.append(w)
    weights.append(upper)
    weights = np.asarray(weights)
    frame = pd.DataFrame({"return_annual": weights @ mean,
                          "volatility_annual": np.sqrt(np.einsum("ij,jk,ik->i", weights, covariance, weights))})
    return frame, weights


def support_solutions(mean: np.ndarray, covariance: np.ndarray, rf: float):
    """Independent analytical cross-check of all 15 nonempty asset subsets."""
    minimum_variance = np.inf
    maximum_sharpe = -np.inf
    for count in range(1, len(mean) + 1):
        for subset in combinations(range(len(mean)), count):
            idx = list(subset)
            cov = covariance[np.ix_(idx, idx)]
            for mode, rhs in (("gmv", np.ones(count)), ("tangency", mean[idx] - rf)):
                direction = np.linalg.solve(cov, rhs)
                if direction.sum() <= 0:
                    continue
                weights = direction / direction.sum()
                if weights.min() < -1e-9:
                    continue
                variance = weights @ cov @ weights
                if mode == "gmv":
                    minimum_variance = min(minimum_variance, variance)
                else:
                    maximum_sharpe = max(maximum_sharpe, (weights @ mean[idx] - rf) / np.sqrt(variance))
    return minimum_variance, maximum_sharpe


def validate_analysis(result: Analysis) -> None:
    mean = result.monthly_returns.mean().to_numpy() * 12
    cov = result.covariance_monthly.to_numpy() * 12
    weights = result.weights.to_numpy().T
    np.testing.assert_allclose(weights.sum(axis=1), 1, atol=1e-8)
    if weights.min() < -1e-9:
        raise AssertionError("Short positions found")
    for i, name in enumerate(result.weights.columns):
        realized = result.monthly_returns.to_numpy() @ weights[i]
        np.testing.assert_allclose(realized.mean() * 12, result.portfolios.loc[name, "return_annual"], atol=1e-10)
        np.testing.assert_allclose(realized.std(ddof=1) * np.sqrt(12), result.portfolios.loc[name, "volatility_annual"], atol=1e-10)
    analytical_var, analytical_sharpe = support_solutions(mean, cov, result.rf_annual)
    np.testing.assert_allclose(weights[0] @ cov @ weights[0], analytical_var, atol=1e-9, rtol=1e-7)
    np.testing.assert_allclose(result.portfolios.loc["Tangency", "sharpe_annual"], analytical_sharpe, atol=1e-7)
    frontier = result.frontier
    fw = result.frontier_weights.to_numpy()
    np.testing.assert_allclose(fw.sum(axis=1), 1, atol=1e-8)
    if fw.min() < -1e-9 or (frontier.diff().iloc[1:] < -1e-7).any().any():
        raise AssertionError("Frontier is infeasible or not on its efficient upper branch")
    cal = result.rf_annual + analytical_sharpe * frontier["volatility_annual"]
    if (frontier["return_annual"] > cal + 1e-7).any():
        raise AssertionError("A frontier point lies above the maximum-Sharpe CAL")


def analyze(daily: dict[str, pd.Series], rf_daily: pd.Series, *, points: int = 150) -> Analysis:
    prices, dates, returns, rf, coverage = prepare_monthly(daily, rf_daily)
    covariance = returns.cov(ddof=1)
    annual_cov = covariance.to_numpy() * 12
    if np.linalg.eigvalsh(annual_cov).min() <= 0:
        raise ValueError("Covariance matrix must be positive definite")
    mean = returns.mean().to_numpy() * 12
    rf_annual = float(rf.mean() * 12)
    gmv = solve_gmv(annual_cov)
    tangency = solve_tangency(mean, annual_cov, rf_annual)
    weights = pd.DataFrame({"GMV": gmv, "Tangency": tangency}, index=returns.columns)
    rows = []
    for name, w in weights.items():
        expected = float(w.to_numpy() @ mean)
        volatility = float(np.sqrt(w.to_numpy() @ annual_cov @ w.to_numpy()))
        rows.append({"portfolio": name, "return_annual": expected, "volatility_annual": volatility,
                     "sharpe_annual": (expected - rf_annual) / volatility})
    frontier, fw = efficient_frontier(mean, annual_cov, gmv, points)
    result = Analysis(prices, dates, returns, rf, coverage, describe_returns(returns), returns.corr(),
                      covariance, weights, pd.DataFrame(rows).set_index("portfolio"), frontier,
                      pd.DataFrame(fw, columns=returns.columns), rf_annual)
    validate_analysis(result)
    return result


def plot_analysis(result: Analysis):
    """Return the Figure without saving it. CAL beyond tangency assumes borrowing."""
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".runtime" / "matplotlib"))
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    fig, ax = plt.subplots(figsize=(10, 6.5), constrained_layout=True)
    ax.plot(result.frontier.volatility_annual, result.frontier.return_annual,
            color="#2563eb", linewidth=2.3, label="Efficient frontier (no short selling)")
    for name, marker, color in (("GMV", "s", "#ea580c"), ("Tangency", "*", "#15803d")):
        row = result.portfolios.loc[name]
        ax.scatter(row.volatility_annual, row.return_annual, s=160, marker=marker, color=color, zorder=5, label=name)
        ax.annotate(name, (row.volatility_annual, row.return_annual), xytext=(7, -17), textcoords="offset points")
    for name, row in result.statistics.iterrows():
        ax.scatter(row.std_annual, row.mean_annual, color="#64748b", s=38)
        offset = (8, -20) if name == "S&P 500" else (6, 6)
        ax.annotate(name, (row.std_annual, row.mean_annual), xytext=offset,
                    textcoords="offset points", fontsize=9, ha="left")
    tangent = result.portfolios.loc["Tangency"]
    sigma_max = max(result.statistics.std_annual.max(), result.frontier.volatility_annual.max()) * 1.12
    sigma = np.linspace(0, tangent.volatility_annual, 100)
    ax.plot(sigma, result.rf_annual + tangent.sharpe_annual * sigma, color="#15803d", label="CAL (lending)")
    sigma = np.linspace(tangent.volatility_annual, sigma_max, 100)
    ax.plot(sigma, result.rf_annual + tangent.sharpe_annual * sigma, color="#15803d", linestyle="--", label="CAL extension (borrowing assumed)")
    ax.scatter(0, result.rf_annual, color="black", s=30, zorder=5, label="Mean risk-free rate")
    ax.set(xlabel="Annualized standard deviation", ylabel="Annualized expected return",
           title="International Portfolio Diversification | Jan 1991-Dec 2013", xlim=(-0.005, sigma_max))
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.grid(alpha=0.2)
    ax.legend(loc="best", fontsize=9)
    return fig


def print_results(result: Analysis) -> None:
    percent = lambda value: f"{value:.4%}"
    print("\nDATA COVERAGE (December 2013 is cut off at 2013-12-30)")
    print(result.coverage.to_string())
    print(f"\nComplete monthly returns: {len(result.monthly_returns)} ({RETURN_MONTHS[0]} to {RETURN_MONTHS[-1]})")
    print("\nPART A: DESCRIPTIVE STATISTICS")
    print(result.statistics.to_string(float_format=percent))
    print("\nMONTHLY RETURN CORRELATIONS")
    print(result.correlation.to_string(float_format=lambda value: f"{value:.6f}"))
    print("\nPARTS B/C: PORTFOLIO WEIGHTS")
    print(result.weights.to_string(float_format=percent))
    print("\nPORTFOLIO PERFORMANCE")
    print(result.portfolios.to_string(formatters={"return_annual": percent, "volatility_annual": percent,
                                                "sharpe_annual": lambda value: f"{value:.6f}"}))
    print(f"\nMean monthly risk-free approximation: {result.monthly_rf.mean():.6%}")
    print(f"Annualized mean risk-free approximation: {result.rf_annual:.6%}")
    print(f"\nPART D: {len(result.frontier)} efficient frontier points computed; CAL defined.")
    print("Validation passed: data coverage, constraints, analytical optima, portfolio moments, frontier/CAL.")
    print("Notes: arithmetic annualization; sample SD/covariance; DTB3 monthly mean / 1200;")
    print("local currencies; DAX embeds reinvested dividends; other specified indices are price indices.")
    print("This is an in-sample analysis, not an out-of-sample trading backtest.")


def result_tables(result: Analysis) -> dict[str, pd.DataFrame]:
    """Machine-readable decimals; multiply rates/weights by 100 for percentages."""
    frontier = result.frontier.join(result.frontier_weights.add_prefix("weight_"))
    frontier.index.name = "point"
    tables = {
        "descriptive_statistics": result.statistics,
        "correlation_matrix": result.correlation,
        "optimal_weights": result.weights,
        "portfolio_performance": result.portfolios.assign(risk_free_annual=result.rf_annual),
        "monthly_returns": result.monthly_returns.join(result.monthly_rf),
        "monthly_prices": result.monthly_prices,
        "efficient_frontier": frontier,
        "data_coverage": result.coverage,
    }
    for name, frame in tables.items():
        frame.index.name = ("month" if name.startswith("monthly_") else
                            "portfolio" if name == "portfolio_performance" else
                            "point" if name == "efficient_frontier" else "series")
    return tables


def export_results(result: Analysis, output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, table in result_tables(result).items():
        path = output_dir / f"{name}.csv"
        table.to_csv(path, encoding="utf-8", float_format="%.12g")
        paths.append(path)
    figure = plot_analysis(result)
    path = output_dir / "efficient_frontier.png"
    figure.savefig(path, dpi=300, facecolor="white")
    import matplotlib.pyplot as plt
    plt.close(figure)
    paths.append(path)
    return paths


def main() -> Analysis:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=ROOT / "data" / "raw")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--offline", action="store_true", help="Require the saved source-data caches; no downloads")
    group.add_argument("--refresh", action="store_true", help="Download source data again and replace caches")
    parser.add_argument("--show-plot", action="store_true", help="Display the graph without saving an image")
    parser.add_argument("--frontier-points", type=int, default=150)
    parser.add_argument("--export-dir", type=Path, help="Write CSV tables and a 300-dpi PNG figure")
    args = parser.parse_args()
    daily, rf = load_data(args.cache_dir, offline=args.offline, refresh=args.refresh)
    result = analyze(daily, rf, points=args.frontier_points)
    print_results(result)
    if args.export_dir:
        paths = export_results(result, args.export_dir)
        print(f"Exported {len(paths)} output files to {args.export_dir}")
    if args.show_plot:
        plot_analysis(result)
        import matplotlib.pyplot as plt
        plt.show()
    return result


if __name__ == "__main__":
    analysis = main()

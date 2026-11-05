# Investment - Python Project 3

**Junho Kook | Student ID: 20206449**

## Submission contents

- `Project3_Report.pdf`: the three-page English report.
- `project3.py`: executable analysis program for Parts A-D.
- `outputs/descriptive_statistics.csv`: monthly and annualized mean returns and standard deviations, and minimum/maximum monthly returns.
- `outputs/correlation_matrix.csv`: correlations of the four monthly return series.
- `outputs/optimal_weights.csv`: long-only GMV and tangency weights.
- `outputs/portfolio_performance.csv`: annualized return, volatility, Sharpe ratio, and the annualized mean risk-free rate.
- `outputs/efficient_frontier.png`: 300-dpi efficient-frontier and CAL figure.
- `outputs/monthly_prices.csv`: the 277 monthly index closes, including December 1990.
- `outputs/monthly_returns.csv`: 276 monthly return observations and the monthly risk-free approximation.
- `outputs/efficient_frontier.csv`: 150 efficient-frontier points and their asset weights.
- `outputs/data_coverage.csv`: observation dates and coverage checks for each source series.
- `data/raw/`: Yahoo Finance and FRED daily observations in JSON, with source URLs, retrieval times, and query periods.
- `test_project3.py`: regression tests, including independent analytical checks and an offline integration test.
- `build_submission.py`: reproduces the CSVs, figure, report, and ZIP using cached data.
- `requirements.txt`: pinned direct dependencies. `requirements-lock.txt` records the complete environment used.
- `SHA256SUMS.json`: SHA-256 checksums of the bundled files.

## Run the analysis

Tested with Python 3.10.14. In a terminal, navigate to the unzipped folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python project3.py --offline
```

On Windows, activate with `.venv\Scripts\activate` instead. The first package installation needs internet.
With dependencies installed, the supplied source-data caches allow the analysis to run without internet.

```bash
# Regenerate numerical outputs and the figure
python project3.py --offline --export-dir outputs

# Display the figure interactively
python project3.py --offline --show-plot

# Run the regression tests
python -m unittest -v test_project3.py

# Regenerate every submission artifact from cached observations
python build_submission.py --student-id 20206449 --name "Junho Kook"

# Optional: replace the raw-data caches with a new provider download
python project3.py --refresh
```

The full builder writes to `output/` by default. It rebuilds the report in `output/pdf/`, CSVs and the figure
in `output/results/`, and the submission ZIP in `output/`.

For Google Colab, unzip the archive, change the notebook working directory to the extracted folder,
install requirements with `%pip install -r requirements.txt`, and run
`%run project3.py --offline --show-plot`. No paid data service or API key is needed.

## Units and conventions

All CSV returns, standard deviations, risk-free rates, and weights are **decimal fractions**, not percentage-point
values. For example, `0.061708` is about `6.1708%`; a weight of `0.536708` is about `53.6708%`.
Correlation coefficients and Sharpe ratios are unitless. Index prices are in each index's native points.
The CSVs retain up to 12 significant digits; the report rounds for readability.
Monthly period labels are `YYYY-MM`, not necessarily the date of the last trading observation.

- Assets: `^GDAXI`, `^FTSE`, `^N225`, and `^GSPC`, using Yahoo Finance `Close` with automatic adjustment and repair disabled.
- Data start: December 1990, solely to calculate the January 1991 return. Analysis sample: January 1991-December 2013.
- Data cutoff: December 30, 2013, inclusive, as stated in the assignment. December 31, 2013 is excluded.
- Market-specific month-end closes are selected before aligning monthly returns. Missing prices are not fabricated or filled.
- Monthly simple return: `P(t)/P(t-1) - 1`.
- Annualized mean: `12 * mean(monthly return)`. Annualized sample SD: `sqrt(12) * SD(monthly return)`.
- Annualized sample covariance: `12 * covariance(monthly returns)`, with `ddof=1`.
- DTB3: average the valid daily annual percentage quotes within each month, then divide by 1,200.
  This is a monthly-rate approximation to a bank-discount quote, not an exact one-month T-bill realized return.
- The sample mean monthly risk-free rate is treated as constant for tangency optimization and CAL construction.
  Its annualization is `12 * mean(monthly risk-free rate)`.
- Annual Sharpe: `(annualized expected portfolio return - annualized mean risk-free rate) / annualized portfolio SD`.
  The denominator uses risky-portfolio return volatility, consistent with a fixed risk-free rate in the CAL.
- All risky-portfolio weights are nonnegative and sum to one. GMV minimizes variance; tangency maximizes Sharpe.
- The frontier includes only its efficient branch, from GMV to the highest feasible mean return.
- The CAL extension beyond tangency assumes borrowing at the same risk-free rate used for lending.

## Interpretation and limitations

The estimates use the entire historical sample, not an out-of-sample backtest. Foreign-exchange returns,
trading costs, and taxes are not included. DAX embeds reinvested dividends, while the other specified series
are price indices; the four series therefore do not share identical dividend treatment. Neither the estimated
weights nor the CAL imply guaranteed future performance. See the report for the economic interpretation.

Source-data cache URLs are the authoritative provenance for the observations. Related documentation:

- Yahoo Finance historical data: https://finance.yahoo.com/
- FRED DTB3: https://fred.stlouisfed.org/series/DTB3
- STOXX DAX overview: https://stoxx.com/index/dax/
- yfinance download conventions: https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html

AI assistance was used in program and report development. Numerical checks are included to make the results inspectable.

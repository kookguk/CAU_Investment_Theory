"""Create the English report, CSVs, figure, and reproducible submission ZIP.

Run: python build_submission.py
All results are recomputed from the bundled source-data caches without network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import zipfile
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image

import project3 as p

os.environ.setdefault("MPLCONFIGDIR", str(p.ROOT / ".runtime" / "matplotlib"))
import matplotlib
matplotlib.use("Agg")

NAVY = colors.HexColor("#16324F")
BLUE = colors.HexColor("#2B5876")
INK = colors.HexColor("#202A35")
MUTED = colors.HexColor("#566574")
RULE = colors.HexColor("#D5DEE7")
LIGHT = colors.HexColor("#F0F4F8")
WIDTH = A4[0] - 96


def styles():
    base = dict(fontName="Helvetica", textColor=INK, alignment=TA_LEFT)
    return {
        "title": ParagraphStyle("title", fontSize=21, leading=25, spaceAfter=11, **base),
        "subtitle": ParagraphStyle("subtitle", fontSize=11, leading=15, spaceAfter=14, **base),
        "h1": ParagraphStyle("h1", fontSize=14, leading=18, spaceBefore=4, spaceAfter=10, **base),
        "h2": ParagraphStyle("h2", fontSize=10.5, leading=14, spaceBefore=9, spaceAfter=5, **base),
        "body": ParagraphStyle("body", fontSize=10, leading=14.2, spaceAfter=9, **base),
        "small": ParagraphStyle("small", fontSize=8.2, leading=11.2, spaceAfter=7, **base),
        "caption": ParagraphStyle("caption", fontSize=8.5, leading=11.5, spaceBefore=4, spaceAfter=8, **base),
        "cell": ParagraphStyle("cell", fontSize=8.6, leading=11, **base),
        "head": ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=8.4, leading=10.5, textColor=colors.white),
        "formula": ParagraphStyle("formula", fontName="Courier", fontSize=9, leading=13,
                                  textColor=NAVY, backColor=LIGHT, borderPadding=8,
                                  spaceBefore=4, spaceAfter=13),
    }


def table(headers, rows, widths, st):
    content = [[Paragraph(escape(str(v)).replace("\n", "<br/>"), st["head"]) for v in headers]]
    content += rows
    t = Table(content, colWidths=widths, hAlign="LEFT", repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("TEXTCOLOR", (0, 1), (-1, -1), INK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("LINEBELOW", (0, -1), (-1, -1), 0.6, RULE),
    ]))
    return t


def build_report(result: p.Analysis, path: Path, figure_path: Path, student_id: str, name: str):
    st = styles()
    story = []
    def para(text, style="body"):
        story.append(Paragraph(text, st[style]))

    identity = f"{escape(name)} | Student ID: {escape(student_id)}"
    para("International Portfolio Diversification<br/>and Mean-Variance Optimization", "title")
    para(f"Investment - Python Project 3<br/>{identity}", "subtitle")
    para("1. Data and Descriptive Statistics", "h1")
    para("The analysis uses the DAX (<b>^GDAXI</b>), FTSE 100 (<b>^FTSE</b>), Nikkei 225 "
         "(<b>^N225</b>), and S&amp;P 500 (<b>^GSPC</b>) from Yahoo Finance [1]. "
         "Daily unadjusted index closes are converted to the last available observation in each market's month. "
         "December 1990 supplies the initial price, producing <b>276 monthly simple returns from January 1991 "
         "through December 2013</b>. The final month ends on December 30, 2013, as specified in the assignment. "
         "Different market holidays are handled separately; missing observations are not fabricated or forward-filled.")
    para("Monthly returns equal P<sub>t</sub>/P<sub>t-1</sub> - 1. Annual expected returns equal 12 times the "
         "monthly arithmetic mean; annual volatility equals the sample monthly standard deviation times "
         "the square root of 12. Covariances use the sample estimator (n - 1 denominator). "
         "These annualized averages are not compound annual growth rates.")
    para("Table 1. Return and risk statistics", "h2")
    rows = [[name] + [f"{v * 100:.2f}" for v in row] for name, row in result.statistics.iterrows()]
    story.append(table(["Index", "Mean\nmonthly", "Mean\nannual", "SD\nmonthly", "SD\nannual", "Min\nmonthly", "Max\nmonthly"],
                       rows, [91] + [(WIDTH - 91) / 6] * 6, st))
    para("All entries in Table 1 are percentages. SD denotes standard deviation.", "caption")
    para("Table 2. Correlations of monthly returns", "h2")
    rows = [[name] + [f"{v:.3f}" for v in row] for name, row in result.correlation.iterrows()]
    story.append(table(["Index", "DAX", "FTSE 100", "Nikkei 225", "S&P 500"], rows,
                       [111] + [(WIDTH - 111) / 4] * 4, st))
    story.append(Spacer(1, 9))
    para("DAX has the highest arithmetic annual return (10.68%) and volatility (21.08%). "
         "FTSE 100 has the lowest volatility (14.21%), while Nikkei 225 combines a low mean return "
         "(0.55%) with high volatility (20.90%). FTSE 100 and S&amp;P 500 are most strongly correlated "
         "(0.788). Japan's correlations with the other markets are lower (0.452-0.512), so Japanese "
         "equities can reduce portfolio variance even though their estimated return is low.")
    para("DAX's standard performance index includes reinvested dividends [3], whereas the other specified "
         "series are price indices. This difference partly limits the comparability of their returns.", "small")

    story.append(PageBreak())
    para("2. Optimal Portfolios", "h1")
    para("Both portfolios are fully invested in the four indices, with nonnegative weights summing to one. "
         "The global minimum variance (GMV) portfolio minimizes variance. The tangency portfolio maximizes "
         "the Sharpe ratio under the same no-short-selling constraint.")
    para("Risk-free rate and optimization", "h2")
    para("The risk-free input is FRED's daily three-month Treasury bill rate, DTB3, quoted as an annual "
         "percentage on a discount basis [2]. Each month's available quotes are averaged and divided by "
         "1,200 to approximate a monthly rate. This is a stated approximation, not an exact one-month "
         "Treasury bill holding-period return. For optimization and the CAL, the sample mean monthly rate "
         f"is held fixed: <b>{result.monthly_rf.mean():.4%} monthly, or {result.rf_annual:.4%} annualized</b>.")
    para("GMV: minimize w' Sigma w<br/>"
         "Tangency: maximize (mu' w - rf) / sqrt(w' Sigma w)<br/>"
         "Constraints: sum(w) = 1; each weight &gt;= 0", "formula")
    para("Here mu and Sigma are annualized sample means and covariances. The tangency problem is solved "
         "as an equivalent convex quadratic program, then its solution is normalized to sum to one. "
         "Sharpe ratios use portfolio-return volatility and the fixed sample mean risk-free rate.", "small")
    para("Table 3. Optimal index weights (%)", "h2")
    rows = [[name] + [f"{v * 100:.4f}" for v in row] for name, row in result.weights.iterrows()]
    rows.append(["Total", "100.0000", "100.0000"])
    story.append(table(["Index", "GMV", "Tangency"], rows, [WIDTH * .42, WIDTH * .29, WIDTH * .29], st))
    para("Table 4. Annualized portfolio characteristics", "h2")
    rows = [[name, f"{row.return_annual:.4%}", f"{row.volatility_annual:.4%}", f"{row.sharpe_annual:.4f}"]
            for name, row in result.portfolios.iterrows()]
    story.append(table(["Portfolio", "Expected return", "Volatility", "Sharpe ratio"], rows,
                       [WIDTH * .22, WIDTH * .27, WIDTH * .27, WIDTH * .24], st))
    story.append(Spacer(1, 10))
    para("GMV places 53.67% in FTSE 100, 33.54% in S&amp;P 500, and 12.79% in Nikkei 225. "
         "Its Japanese allocation reflects covariance benefits, even though Japan's mean return is low. "
         "DAX receives zero weight because the other assets deliver lower minimum variance under the constraints. "
         "GMV's 13.44% volatility is below that of every individual index.")
    para("The tangency portfolio holds 33.87% DAX and 66.13% S&amp;P 500. Compared with GMV, it raises "
         "expected return from 6.17% to 9.29% and volatility from 13.44% to 15.76%, while improving the "
         "Sharpe ratio from 0.2382 to 0.4013. FTSE 100 and Nikkei 225 receive zero weight because their "
         "estimated risk-return contributions do not improve the maximum Sharpe ratio. Zero weights are "
         "sample-specific outcomes, not evidence that those markets are always unattractive.")

    story.append(PageBreak())
    para("3. Efficient Frontier and Capital Allocation Line", "h1")
    story.append(Image(str(figure_path), width=WIDTH, height=WIDTH * 0.65))
    para("Figure 1. No-short-selling efficient frontier, GMV, tangency portfolio, and CAL. "
         "Both axes are annualized. Source: calculations from Yahoo Finance index closes and FRED DTB3.", "caption")
    para("The frontier is constructed by minimizing variance at 150 target returns from GMV to the highest "
         "individual expected return. Its upper branch shows the greatest estimated return available for a "
         "given level of risk among the constrained risky portfolios. Correlations below one allow the GMV "
         "portfolio to reduce volatility to 13.44%, compared with 14.21% for the least volatile individual index.")
    para(f"The CAL is E[R] = {result.rf_annual:.6f} + {result.portfolios.loc['Tangency', 'sharpe_annual']:.6f} "
         "x volatility, with rates expressed as decimals. It starts at the mean risk-free rate and touches "
         "the frontier at the tangency portfolio. Along the solid segment, investors combine Treasury bills "
         "with this risky portfolio. The dashed extension requires borrowing at the same risk-free rate; "
         "the no-short-selling constraint applies to the risky asset portfolio.")
    para("Limitations", "h2")
    para("The results are in-sample estimates: historical means and covariances may not persist, and optimized "
         "weights can be sensitive to estimation error. Returns are in local currencies, so these combinations "
         "do not represent an investor's realized return in a common currency. Dividends are excluded from "
         "FTSE 100, Nikkei 225, and S&amp;P 500, but embedded in the specified DAX index. Transaction costs, "
         "taxes, and differences in market closing times are omitted. The CAL additionally assumes a constant "
         "risk-free rate and unrestricted divisibility, with equal lending and borrowing rates on its extension. "
         "The DTB3 monthly conversion and square-root-of-time annualization are simplifying conventions.")
    para("Sources", "h2")
    para('[1] Yahoo Finance. Historical daily closes: '
         '<link href="https://finance.yahoo.com/quote/%5EGDAXI/history/" color="#2B5876">^GDAXI</link>, '
         '<link href="https://finance.yahoo.com/quote/%5EFTSE/history/" color="#2B5876">^FTSE</link>, '
         '<link href="https://finance.yahoo.com/quote/%5EN225/history/" color="#2B5876">^N225</link>, '
         '<link href="https://finance.yahoo.com/quote/%5EGSPC/history/" color="#2B5876">^GSPC</link>. '
         'Raw observations and retrieval timestamps are included in the submission.<br/>'
         '[2] Federal Reserve Bank of St. Louis. '
         '<link href="https://fred.stlouisfed.org/series/DTB3" color="#2B5876">DTB3: 3-Month Treasury Bill Secondary Market Rate, Discount Basis</link>.<br/>'
         '[3] STOXX. <link href="https://stoxx.com/index/dax/" color="#2B5876">DAX index overview</link> '
         '(dividend treatment of the standard performance index).', "small")

    def page_decoration(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.6)
        canvas.line(48, 42, A4[0] - 48, 42)
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(48, 29, f"Investment - Project 3 | {name} | {student_id}")
        canvas.drawRightString(A4[0] - 48, 29, f"{doc.page} / 3")
        if doc.page > 1:
            canvas.setFont("Helvetica", 8)
            canvas.drawString(48, A4[1] - 30, "INTERNATIONAL PORTFOLIO DIVERSIFICATION")
        canvas.restoreState()

    path.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(str(path), pagesize=A4, rightMargin=48, leftMargin=48,
                                 topMargin=48, bottomMargin=55, title="International Portfolio Diversification and Mean-Variance Optimization",
                                 author=name, subject="Investment - Python Project 3", pageCompression=1)
    document.build(story, onFirstPage=page_decoration, onLaterPages=page_decoration)
    reader = PdfReader(path)
    if len(reader.pages) != 3:
        raise AssertionError(f"Report must be exactly 3 pages; got {len(reader.pages)}")
    text = "\n".join(page.extract_text() for page in reader.pages)
    for expected in (student_id, name, "1. Data and Descriptive Statistics", "2. Optimal Portfolios", "3. Efficient Frontier", "276", "0.4013"):
        if expected not in text:
            raise AssertionError(f"Missing report content: {expected}")


def verify_exports(result: p.Analysis, output_dir: Path):
    for name, expected in p.result_tables(result).items():
        actual = pd.read_csv(output_dir / f"{name}.csv", index_col=0)
        if actual.shape != expected.shape or list(actual.columns) != list(expected.columns):
            raise AssertionError(f"CSV schema mismatch: {name}")
        if list(actual.index.astype(str)) != list(expected.index.astype(str)):
            raise AssertionError(f"CSV index mismatch: {name}")
        for column in expected:
            if pd.api.types.is_numeric_dtype(expected[column]):
                np.testing.assert_allclose(actual[column], expected[column], rtol=1e-10, atol=1e-12)
            elif list(actual[column].astype(str)) != list(expected[column].astype(str)):
                raise AssertionError(f"CSV text mismatch: {name}/{column}")


def create_archive(output: Path, report: Path, results: Path, student_id: str, name: str):
    filename = f"Project3_{student_id} {name}.zip"
    if Path(filename).name != filename:
        raise ValueError("Student ID/name cannot contain path separators")
    archive = output / filename
    files = {"Project3_Report.pdf": report}
    for file in ("project3.py", "build_submission.py", "test_project3.py", "requirements.txt", "requirements-lock.txt"):
        files[file] = p.ROOT / file
    guide = p.ROOT / "SUBMISSION_README.md"
    files["README.md"] = guide if guide.exists() else p.ROOT / "README.md"
    for path in sorted((p.ROOT / "data" / "raw").glob("*.json")):
        files[f"data/raw/{path.name}"] = path
    for path in sorted(results.iterdir()):
        if path.is_file():
            files[f"outputs/{path.name}"] = path
    checksums = {relative: hashlib.sha256(path.read_bytes()).hexdigest() for relative, path in files.items()}
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for relative, path in files.items():
            z.write(path, relative)
        z.writestr("SHA256SUMS.json", json.dumps(checksums, indent=2) + "\n")
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise AssertionError("ZIP integrity check failed")
        for relative, digest in checksums.items():
            if hashlib.sha256(z.read(relative)).hexdigest() != digest:
                raise AssertionError(f"ZIP checksum mismatch: {relative}")
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--student-id", default="20206449")
    parser.add_argument("--name", default="Junho Kook")
    parser.add_argument("--output-dir", type=Path, default=p.ROOT / "output")
    args = parser.parse_args()
    daily, rf = p.load_data(p.ROOT / "data/raw", offline=True)
    result = p.analyze(daily, rf)
    results = args.output_dir / "results"
    p.export_results(result, results)
    verify_exports(result, results)
    report = args.output_dir / "pdf/Project3_Report.pdf"
    build_report(result, report, results / "efficient_frontier.png", args.student_id, args.name)
    archive = create_archive(args.output_dir, report, results, args.student_id, args.name)
    print(f"Report: {report} (3 pages)")
    print(f"Results: {results} (8 CSVs and 1 PNG)")
    print(f"Submission: {archive}")
    print("Verified: numerical exports, PDF page count and content, ZIP CRCs and SHA-256 hashes.")


if __name__ == "__main__":
    main()

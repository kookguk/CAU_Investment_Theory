"""Translate submission prose while preserving the numerical analysis."""
import ast
import copy
import hashlib
import io
import json
import os
import re
import textwrap
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'output/pdf'
TMP = ROOT / 'tmp/pdfs'
os.environ.setdefault('MPLCONFIGDIR', '/private/tmp/project2_mpl_cache')
os.environ.setdefault('MPLBACKEND', 'Agg')

MARKDOWN = {
0: '''
# Moving-Average Trading Strategy versus Buy and Hold
## Investment Theory - Python Project 2

**Junho Kook | Student ID: 20206449**

This analysis compares a strategy based on 21-day and 42-day simple moving averages with
buy and hold using daily S&P 500 closing levels. The periods 2000-2005 and 2020-2025 are
evaluated independently. Each test starts in cash with initial wealth of 1, using the
same fixed 20-index-point threshold.
''',
1: '''
### 1. Packages and settings

yfinance retrieves daily Yahoo Finance data. pandas and NumPy calculate moving averages,
returns, and performance statistics. Matplotlib plots the index, moving averages,
their difference, and cumulative returns.
''',
4: '''
### 2. Data collection

The analysis uses the daily `Close` of Yahoo Finance ticker `^GSPC`. Downloads start six months
before each test, making both moving averages available on the first test date. Earlier
observations are used only for moving averages and do not enter reported returns.
Weekends and market holidays are not filled.

Prices are requested with `auto_adjust=False`. Since yfinance excludes its `end` date,
the request ends one calendar day after the test end. The code checks duplicate dates,
missing or nonpositive prices, and sample boundaries. Failed requests are retried up to
three times before the calculation stops.
''',
6: r'''
### 3. Trading rules and returns

MA21 and MA42 average the latest 21 and 42 trading closes, including the current close.
Let $D(t)=MA21(t)-MA42(t)$. The strategy invests fully when D(t) exceeds 20 and moves entirely
to cash when D(t) is below -20. Values from -20 through +20 produce a Park signal, retaining
the existing position. Repeated signals create no additional trades unless the position changes.

- `Position`: investment status after the current closing signal; 1 for invested and 0 for cash.
- `Exposure`: the previous day's `Position`, applied to the current close-to-close return.
- `Trade`: the change from initial cash or the previous position; +1 for entry and -1 for exit.

$$r_{BH,t}=P_t/P_{t-1}-1,\qquad r_{MA,t}=Position_{t-1}\,r_{BH,t}$$

Moving averages are calculated before selecting test dates. The portfolio is then reset to
cash, so earlier signals do not determine the initial position. The first closing signal is
applied while wealth remains 1. First-date returns remain `NaN` and are excluded from statistics.
Subsequent zero-return cash days remain in the sample.

Buy and hold invests at the first test close and holds through the last. Trade counts include
position changes at every test close, with no forced liquidation at the end. A final-close
trade has no subsequent return in the test and does not affect reported performance.
Short selling, borrowing, and leverage are excluded.
''',
8: r'''
### 4. Descriptive statistics and performance measures

Daily statistics include observation count, mean, median, sample standard deviation, minimum,
maximum, 25th and 75th percentiles, skewness, and excess kurtosis. Standard deviation uses
`ddof=1`; pandas supplies sample-adjusted skewness and excess kurtosis. Normal-distribution
excess kurtosis is zero. Return statistics are in percent; counts and shape measures are not.

Let $W_T$ be ending wealth, $s$ the sample daily standard deviation, and $Y$ the calendar days
between the first and last valuation dates divided by 365.25.

$$R=W_T-1,\quad CAGR=W_T^{1/Y}-1$$

$$\sigma_{ann}=s\sqrt{252},\quad Sharpe=\frac{\overline r}{s}\sqrt{252}$$

$$MDD=\min_t\left(\frac{W_t}{\max_{u\leq t}W_u}-1\right)$$

Sharpe assumes a zero risk-free rate and is `NaN` if standard deviation is zero.
Maximum drawdown is nonpositive. The percentage of return days invested counts dates with
previous-day exposure equal to 1, divided by all return observations.
''',
10: '''
### 5. Charts

Each period has three panels: the index with MA21 and MA42; the moving-average gap with
the +20 and -20 thresholds; and cumulative returns for both portfolios. Cumulative returns
start at 0% on the first valuation date, relative to initial wealth of 1.
''',
12: '''
### 6. Results by period

The same functions are applied to both periods to compare daily statistics, performance,
exposure, and trades. Daily files record prices, moving averages, signals, positions,
lagged exposure, returns, wealth, and drawdowns.
''',
14: '''
### 7. Comparison across periods

In 2000-2005, the strategy returned -7.17%, versus -14.22% for buy and hold. Its maximum
drawdown was smaller in magnitude: -35.80% versus -49.15%. However, both portfolios lost
money, and the strategy's Sharpe ratio of -0.047 was below buy and hold's -0.041.

In 2020-2025, the strategy returned 50.80%, below buy and hold's 110.12%. Volatility and
maximum drawdown were reduced, but time in cash prevented participation in some gains.
CAGR and Sharpe were also lower for the strategy.

Twenty points is 2% of an index level of 1,000 but 0.5% of a level of 4,000. The median daily
`20 / Close` ratio was 1.75% in 2000-2005 and 0.46% in 2020-2025. A higher index makes the band
narrower in relative terms, but trend persistence and reversals also affect trading frequency.
These ratios describe the threshold's scale; the trading rule always uses a fixed 20-point band.
''',
16: '''
### 8. Assumptions and limitations

Transaction costs, slippage, cash interest, and dividends are zero. Executing a completed
closing signal at the same close is idealized. The `^GSPC` price index is not directly tradable:
these are hypothetical index-exposure returns, not actual ETF or dividend-inclusive total returns.

Cash can reduce losses and volatility but also limits participation in gains. Lower daily
standard deviation alone does not establish superior performance. The threshold was not optimized
for either period, and two historical samples cannot establish future performance. Data boundaries,
duplicates, and missing values are checked, but all dates have not been matched to an independent
exchange calendar.

**References**

1. Investment Theory Project 2 assignment instructions and `Project_2_Tutorial.ipynb`.
2. [Yahoo Finance, S&P 500 Historical Data](https://finance.yahoo.com/quote/%5EGSPC/history/), retrieved October 30, 2026.
3. [yfinance download documentation](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html).
4. [pandas Series documentation](https://pandas.pydata.org/docs/reference/series.html).

Assistance: OpenAI Codex was used to help prepare and check the code and report.
''',
18: '''
### 9. Output files

Raw prices, daily calculations, tables, and charts are saved in `project2_results`.
The run manifest records retrieval times, analysis settings, and package versions.
Set `DOWNLOAD_RESULTS=True` to download the results ZIP archive.
''',
}
COMMENTS = {
3: ['Use the same fixed 20-point threshold in both periods.'],
5: ['Convert a single-ticker MultiIndex response to a Series.'],
7: ['Reset each test to an initial cash position.', 'Keep the previous position.',
    "Apply the previous closing position to today's return.",
    'Use zero for the first date only when accumulating wealth; preserve the return column.',
    'Check Park boundaries, repeated signals, and the initial cash position.'],
}
EXPLAIN = '''
def explain_results(data, performance, activity):
    ma, bh = performance["MA strategy"], performance["Buy and Hold"]
    difference = ma["Cumulative return (%)"] - bh["Cumulative return (%)"]
    comparison = "higher" if difference > 0 else "lower" if difference < 0 else "equal"
    # Count index gains and losses while the strategy held cash.
    cash_market_returns = data.loc[data["Exposure"].eq(0), "BuyHoldReturn"]
    cash_up = int(cash_market_returns.gt(0).sum())
    cash_down = int(cash_market_returns.lt(0).sum())
    text = (
        f"- Cumulative returns were **{ma['Cumulative return (%)']:.2f}%** for the MA strategy "
        f"and **{bh['Cumulative return (%)']:.2f}%** for buy and hold. "
        f"The strategy's return was {abs(difference):.2f} percentage points {comparison}.\\n"
        f"- CAGR was {ma['CAGR (%)']:.2f}% versus {bh['CAGR (%)']:.2f}%, "
        f"and annualized volatility was {ma['Annualized volatility (%)']:.2f}% "
        f"versus {bh['Annualized volatility (%)']:.2f}%.\\n"
        f"- Maximum drawdown was {ma['Maximum drawdown (%)']:.2f}% versus "
        f"{bh['Maximum drawdown (%)']:.2f}%; Sharpe ratios were "
        f"{ma['Sharpe ratio (rf=0)']:.3f} and {bh['Sharpe ratio (rf=0)']:.3f}, respectively.\\n"
        f"- The strategy was invested on {activity.loc['Invested return days (%)', 'MA strategy']:.2f}% "
        f"of return days, with {int(activity.loc['Entries', 'MA strategy'])} entries "
        f"and {int(activity.loc['Exits', 'MA strategy'])} exits.\\n"
        f"- While the strategy held cash, the index rose on {cash_up} days and fell on {cash_down} days. "
        "Cash avoided those daily losses but also missed the gains. These counts alone do not "
        "explain the difference in compounded returns.\\n"
        "- Lower volatility alone does not establish better performance; returns, CAGR, "
        "the Sharpe ratio, and maximum drawdown should be considered together."
    )
    display(Markdown(text))
    return text
'''.strip()+'\n'


def revise_notebooks():
    import pandas as pd
    ns = {'display': lambda *args: None, 'Markdown': lambda x:x}
    exec(EXPLAIN,ns)
    summaries={}
    for label in ['2000_2005','2020_2025']:
        data=pd.read_csv(ROOT/f'project2_results/{label}_daily.csv',index_col=0,parse_dates=True)
        performance=pd.read_csv(ROOT/f'project2_results/{label}_performance.csv',index_col=0)
        activity=pd.read_csv(ROOT/f'project2_results/{label}_activity.csv',index_col=0)
        summaries[label]=ns['explain_results'](data,performance,activity)
        (ROOT/f'project2_results/{label}_summary.md').write_text(summaries[label]+'\n')
    records=[]
    for filename in ['Investment_Project2.ipynb','Investment_Project2_Executed.ipynb']:
        path=ROOT/filename
        n=json.loads(path.read_text()); old=copy.deepcopy(n)
        for i,c in enumerate(n['cells']):
            source=''.join(c['source'])
            if i in MARKDOWN:
                source=textwrap.dedent(MARKDOWN[i]).strip()+'\n'
            elif i in COMMENTS:
                lines=source.splitlines()
                tokens=[t for t in tokenize.generate_tokens(io.StringIO(source).readline) if t.type==tokenize.COMMENT]
                assert len(tokens)==len(COMMENTS[i])
                for t,comment in zip(tokens,COMMENTS[i]):
                    row,col=t.start
                    lines[row-1]=lines[row-1][:col]+'# '+comment
                source='\n'.join(lines)+'\n'
            elif i==11:
                source=source.split('def explain_results(')[0]+EXPLAIN
            elif i==13:
                source=source.replace(' 결과',' results')
            c['source']=source.splitlines(keepends=True)
            for o in c.get('outputs',[]):
                data=o.get('data',{})
                if 'text/markdown' not in data:continue
                value=''.join(data['text/markdown'])
                if value.startswith('## '):data['text/markdown']=value.replace(' 결과',' results')
                elif value.startswith('- '):data['text/markdown']=summaries['2000_2005' if '-7.17%' in value else '2020_2025']
        for a,b in zip(old['cells'],n['cells']):
            if a['cell_type']!='code':continue
            assert a['execution_count']==b['execution_count']
            for x,y in zip(a['outputs'],b['outputs']):
                if 'text/markdown' not in x.get('data',{}):assert x==y
        for i in [3,5,7,9,15,17,19]:
            assert ast.dump(ast.parse(''.join(old['cells'][i]['source'])))==ast.dump(ast.parse(''.join(n['cells'][i]['source'])))
        assert not re.search(r'[가-힣]',json.dumps(n,ensure_ascii=False))
        path.write_text(json.dumps(n,ensure_ascii=False,indent=1)+'\n')
        records.append({'file':filename,'language':'English','calculation_ast_unchanged':True,
                        'numeric_outputs_and_figures_unchanged':True,
                        'summary_outputs':'English text regenerated from saved actual-data results',
                        'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    (ROOT/'submission_revision_checks.json').write_text(json.dumps(records,indent=2)+'\n')


def build_report():
    import pandas as pd
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import Paragraph,Table,TableStyle,Image
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    body=ParagraphStyle('body',fontName='Helvetica',fontSize=10.2,leading=14.5,textColor=HexColor('#222222'))
    small=ParagraphStyle('small',parent=body,fontSize=8.3,leading=11.4)
    heading=ParagraphStyle('heading',parent=body,fontName='Helvetica-Bold',fontSize=12,leading=18)
    perf=pd.read_csv(ROOT/'project2_results/period_comparison.csv',index_col=[0,1])
    W,H=A4; left=right=46; width=W-left-right
    path=OUT/'Investment_Project2_Report.pdf'
    c=Canvas(str(path),pagesize=A4)
    c.setTitle('Moving-Average Trading Strategy versus Buy and Hold')
    c.setAuthor('Junho Kook (20206449)')
    def rich(text):return re.sub(r'&(?![A-Za-z]+;|#\d+;)','&amp;',text)
    def p(text,y,style=body):
        obj=Paragraph(rich(text),style); _,h=obj.wrap(width,H)
        if y-h<50:raise ValueError(f'Page overflow: {text[:45]}, y={y}, h={h}')
        obj.drawOn(c,left,y-h); return y-h-8
    def header(number,subtitle):
        c.setFont('Helvetica',8.3); c.setFillColor(HexColor('#666666'))
        c.drawString(left,H-32,'Investment Theory | Python Project 2')
        c.drawRightString(W-right,H-32,'Junho Kook | 20206449')
        c.setStrokeColor(HexColor('#bbbbbb')); c.line(left,H-40,W-right,H-40)
        c.setFont('Helvetica',8); c.drawString(left,29,subtitle)
        c.drawRightString(W-right,29,f'{number} / 3'); return H-59
    def table(rows,widths,y):
        t=Table([[Paragraph(rich(str(v)),small) for v in row] for row in rows],colWidths=widths)
        t.setStyle(TableStyle([
            ('BACKGROUND',(0,0),(-1,0),HexColor('#edf1f3')),
            ('LINEABOVE',(0,0),(-1,0),.8,HexColor('#536773')),
            ('LINEBELOW',(0,0),(-1,0),.6,HexColor('#8798a1')),
            ('LINEBELOW',(0,-1),(-1,-1),.7,HexColor('#8798a1')),
            ('LINEBELOW',(0,1),(-1,-2),.25,HexColor('#dddddd')),
            ('VALIGN',(0,0),(-1,-1),'MIDDLE'),
            ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),
            ('LEFTPADDING',(0,0),(-1,-1),7)]))
        _,h=t.wrap(width,H)
        if y-h<50:raise ValueError('Table overflow')
        t.drawOn(c,left,y-h); return y-h-8

    y=header(1,'Data, method, and performance')
    title=ParagraphStyle('title',parent=heading,fontSize=19,leading=24)
    y=p('Moving-Average Trading Strategy<br/>versus Buy and Hold',y,title)
    y=p('S&P 500 price index | 2000-2005 and 2020-2025',y,small)
    y=p('1. Data and method',y,heading)
    y=p('The analysis uses daily closing levels of Yahoo Finance ticker ^GSPC. Actual valuation dates '
        'are January 3, 2000 to December 30, 2005, and January 2, 2020 to December 31, 2025. Each '
        'sample contains 1,508 trading dates and 1,507 daily return observations. Downloads start '
        'on July 1, 1999 and July 1, 2019, providing 128 earlier trading days per sample for moving '
        'averages only. Earlier dates do not enter test returns; weekends and market holidays are not filled.',y)
    y=p('MA21 and MA42 average the latest 21 and 42 trading closes, including the current close. '
        'The strategy invests fully when D(t)=MA21(t)-MA42(t) exceeds 20 index points and moves '
        'entirely to cash when D(t) is below -20. Within the inclusive band [-20, 20], Park retains '
        'the existing position. Both tests start independently in cash with wealth of 1, applying '
        'the first closing signal. Short selling and leverage are excluded.',y)
    y=p("The code calculates moving averages, selects test dates, and updates positions in date order. "
        "Each daily index return is multiplied by the previous closing position. Thus, a signal "
        "at today's close applies to the return ending at the next trading close. Buy and hold "
        "invests at the first close and holds through the last. The first valuation date is excluded "
        "from return statistics, while subsequent zero-return cash days are included.",y)
    y=p('2. Performance comparison',y,heading)
    rows=[['Measure','2000-2005<br/>MA strategy','2000-2005<br/>Buy and hold','2020-2025<br/>MA strategy','2020-2025<br/>Buy and hold']]
    for label,col,digits in [('Cumulative return (%)','Cumulative return (%)',2),('CAGR (%)','CAGR (%)',2),
        ('Annual volatility (%)','Annualized volatility (%)',2),('Sharpe ratio','Sharpe ratio (rf=0)',3),
        ('Maximum drawdown (%)','Maximum drawdown (%)',2),('Ending wealth','Ending wealth',4)]:
        rows.append([label]+[f'{perf.loc[k,col]:.{digits}f}' for k in perf.index])
    y=table(rows,[130]+[(width-130)/4]*4,y)
    y=p('Notes: CAGR uses elapsed calendar days divided by 365.25. Annual volatility is the sample '
        'daily standard deviation (ddof=1) multiplied by the square root of 252. With a zero risk-free '
        'rate, Sharpe equals daily mean divided by daily standard deviation, multiplied by the square '
        'root of 252. Maximum drawdown is the minimum wealth-to-running-peak ratio minus 1.',y,small)
    y=p('The strategy was invested on 66.76% of return days (1,006 days) in 2000-2005, with 8 entries '
        'and 7 exits. In 2020-2025, it was invested on 71.67% (1,080 days), with 14 entries and 13 exits. '
        'Repeated signals do not create trades. No forced liquidation is imposed at the end.',y,small)
    c.showPage()

    y=header(2,'Cumulative returns and interpretation')
    y=p('3. Results by period',y,heading)
    chart=TMP/'return_comparison.png'
    assert chart.exists()
    ch=width*4.75/8.2
    Image(str(chart),width=width,height=ch).drawOn(c,left,y-ch); y-=ch+5
    y=p('Figure 1. Cumulative price returns from initial wealth of 1. Source: Yahoo Finance; calculations from the notebook.',y,small)
    y=p('2000-2005: smaller losses and drawdowns',y,heading)
    y=p("The MA strategy returned -7.17%, exceeding buy and hold's -14.22% by 7.05 percentage points. "
        "Flat segments in its cumulative-return curve represent cash holdings, which avoided some "
        "of the early-period decline. Annual volatility fell from 18.95% to 11.76%, and maximum "
        "drawdown improved from -49.15% to -35.80%. However, the strategy still lost money. Its "
        "Sharpe ratio was -0.047, below buy and hold's -0.041. When mean returns are negative, lower "
        "volatility does not necessarily improve Sharpe; loss reduction and risk-adjusted performance "
        "should be assessed separately.",y)
    y=p('2020-2025: lower risk, but missed market gains',y,heading)
    y=p("The strategy returned 50.80%, compared with 110.12% for buy and hold, a shortfall of 59.33 "
        "percentage points. CAGR was 7.09% versus 13.18%. Cash reduced volatility and maximum "
        "drawdown but also prevented participation in some gains. The chart shows a widening "
        "performance gap from 2023 onward. The index rose on 230 of the strategy's 427 cash days. "
        "Its Sharpe ratio of 0.590 was below 0.698 for buy and hold, so lower volatility alone does "
        "not support a claim of superior performance.",y)
    c.showPage()

    y=header(3,'Threshold interpretation, limitations, and references')
    y=p('4. Why the same 20-point threshold behaves differently',y,heading)
    y=p('Twenty points equals 2% of an index level of 1,000 but only 0.5% of a level of 4,000. '
        'As the index rises, the fixed band becomes smaller in relative terms. The median daily '
        'ratio of 20 to the closing level was 1.75% in the first sample and 0.46% in the second. '
        'A smaller proportional difference between the moving averages can therefore cross the '
        'band in the later sample.',y)
    y=table([['Measure','2000-2005','2020-2025'],['Median closing level (index points)','1,145.57','4,381.07'],
        ['Median daily 20 / Close (%)','1.75','0.46'],['Entries / exits','8 / 7','14 / 13']],
        [width*.57,width*.215,width*.215],y)
    y=p('The second period did have more entries and exits. However, this cannot be attributed to '
        'the index level alone: the size and persistence of the moving-average gap, market volatility, '
        'and trend reversals also affect trading frequency. The 20-point threshold was held fixed '
        'and was not optimized separately for either sample.',y)
    y=p('5. Return distribution and limitations',y,heading)
    y=p('The strategy had lower daily standard deviation in both samples, and its median daily '
        'return was 0%, reflecting the inclusion of cash days. Nevertheless, its worst daily return '
        'in the first sample was -5.83%, the same as buy and hold. A rule that reacts to past prices '
        'cannot avoid every sudden decline. Excess kurtosis was also higher for the strategy in '
        'that sample: 4.97 versus 2.29. Lower standard deviation does not imply the absence of extreme returns.',y)
    y=p("Transaction costs, slippage, cash interest, and dividends are zero. Actual trading costs "
        "could reduce the strategy's performance, while cash interest would change returns during "
        "uninvested periods. A completed closing signal may require execution at a later price, "
        "so trading at the signal close is an idealization. Furthermore, ^GSPC is a price index that "
        "cannot be traded directly. These results are hypothetical index-exposure returns, not "
        "actual ETF returns or total returns including reinvested dividends.",y)
    y=p('The strategy reduced volatility and maximum drawdown in both periods, but its effect on '
        'returns differed. It reduced the loss in the first period and missed a substantial part '
        'of the gain in the second. Returns and risk should therefore be evaluated together. Two '
        'historical samples are insufficient to establish future performance or statistical superiority.',y)
    y=p('References',y,heading)
    refs=[
        'Investment Theory Project 2 assignment instructions and Project_2_Tutorial.ipynb.',
        'Yahoo Finance. <link href="https://finance.yahoo.com/quote/%5EGSPC/history/" color="#305b80">S&amp;P 500 Historical Data (^GSPC)</link>. Retrieved October 30, 2026.',
        'yfinance. <link href="https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html" color="#305b80">download API documentation</link>. '
        'pandas. <link href="https://pandas.pydata.org/docs/reference/series.html" color="#305b80">Series statistics documentation</link>.']
    for i,ref in enumerate(refs,1):y=p(f'{i}. {ref}',y,small)
    c.save(); print(path)


if __name__=='__main__':
    revise_notebooks()
    build_report()

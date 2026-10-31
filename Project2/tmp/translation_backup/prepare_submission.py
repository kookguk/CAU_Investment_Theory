"""Revise notebook prose and generate the three-page assignment report."""
import ast
import hashlib
import json
import os
import re
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'output' / 'pdf'
TMP = ROOT / 'tmp' / 'pdfs'
OUT.mkdir(parents=True, exist_ok=True)
TMP.mkdir(parents=True, exist_ok=True)
os.environ.setdefault('MPLCONFIGDIR', '/private/tmp/project2_mpl_cache')
os.environ.setdefault('MPLBACKEND', 'Agg')

MARKDOWN = {
0: r'''
# 이동평균 매매 전략과 매수·보유 전략의 성과 비교
## 투자론 Python Project 2

**국준호 | 20206449**

S&P 500 일별 종가를 이용하여 21일·42일 단순이동평균 기반 전략과 매수·보유 전략의
수익률 및 위험을 비교한다. 분석 기간은 2000-2005년과 2020-2025년이며, 각 기간은
초기 자산 1과 현금 보유 상태에서 독립적으로 시작한다. 두 기간 모두 동일한 20포인트 기준을 적용한다.
''',
1: '''
### 1. 분석 환경

Yahoo Finance 자료는 yfinance로 수집하고, pandas와 NumPy로 이동평균 및 성과 지표를 계산한다.
Matplotlib으로 지수와 이동평균, 이동평균 차이, 누적수익률을 시각화한다.
''',
4: '''
### 2. 자료 수집

Yahoo Finance의 `^GSPC` 일별 `Close`를 사용한다. 각 분석 시작일의 6개월 전부터 다운로드하여
첫 거래일에도 이동평균을 계산할 수 있도록 했다. 이전 자료는 이동평균 계산에만 사용하며,
주말·시장 휴일의 가격을 추가하지 않는다.

`auto_adjust=False`로 종가를 가져온다. yfinance의 `end`는 해당 날짜를 포함하지 않으므로
분석 종료일의 다음 날을 지정한다. 날짜 중복, 결측값, 종가의 양수 여부, 자료의 시작·종료일을 점검한다.
다운로드 오류에는 최대 3회 재시도하고, 실패가 계속되면 계산을 중단한다.
''',
6: r'''
### 3. 매매 규칙과 수익률

MA21과 MA42는 당일 종가를 포함한 최근 21거래일과 42거래일의 단순평균이다.
두 이동평균의 차이 $D(t)=MA21(t)-MA42(t)$가 20보다 크면 전액 투자하고,
-20보다 작으면 전액 현금화한다. -20 이상 20 이하에서는 직전 보유 상태를 유지한다.
같은 신호가 반복되어도 포지션이 바뀌지 않으면 거래로 세지 않는다.

- `Position`: 당일 종가에서 신호를 반영한 투자 여부. 투자 1, 현금 0.
- `Exposure`: 전일의 `Position`. 해당 일의 종가 대비 수익률에 적용되는 투자 여부.
- `Trade`: 초기 현금 또는 전일 포지션과의 차이. 진입 +1, 청산 -1.

$$r_{BH,t}=P_t/P_{t-1}-1,\qquad r_{MA,t}=Position_{t-1}\,r_{BH,t}$$

이동평균 계산 후 분석 기간을 추출하고 포지션을 현금으로 초기화한다.
따라서 분석 시작 전의 신호는 초기 포지션에 반영되지 않는다.
첫 평가일에는 종가로 신호를 적용하고 자산을 1로 둔다. 이 날의 수익률은 `NaN`으로 남겨
기술통계에서 제외한다. 이후 현금 보유일의 0 수익률은 통계에 포함한다.

매수·보유 전략은 첫 거래일 종가에 매수하여 마지막 종가까지 보유한다.
거래 횟수는 분석 기간 내 모든 종가의 포지션 변경을 포함하며, 종료 시 강제 청산하지 않는다.
마지막 종가의 거래에는 후속 수익률이 없으므로 해당 기간 성과에 영향을 주지 않는다.
''',
8: r'''
### 4. 기술통계와 성과 지표

일별 수익률의 관측치 수, 평균, 중앙값, 표본 표준편차, 최솟값, 최댓값,
25·75분위수, 왜도, 초과첨도를 계산한다. 표준편차는 `ddof=1`을 적용하며,
왜도와 초과첨도는 pandas의 표본 보정 함수를 사용한다.
초과첨도는 정규분포에서 0이다. 수익률 통계는 % 단위로 표시한다.

$W_T$를 최종 자산, $s$를 일별 표본 표준편차,
$Y$를 첫 평가일부터 마지막 평가일까지의 실제 경과일수/365.25로 정의한다.

$$R=W_T-1,\quad CAGR=W_T^{1/Y}-1$$

$$\sigma_{ann}=s\sqrt{252},\quad Sharpe=\frac{\overline r}{s}\sqrt{252}$$

$$MDD=\min_t\left(\frac{W_t}{\max_{u\leq t}W_u}-1\right)$$

Sharpe의 무위험수익률은 0이며, 표준편차가 0이면 `NaN`으로 표시한다.
최대낙폭은 0 이하의 값으로 보고한다. 투자 비율은 전체 수익률 관측일 중
전일 포지션이 1이었던 날짜의 비율이다.
''',
10: '''
### 5. 시각화

각 기간에 지수·MA21·MA42, 이동평균 차이와 ±20포인트 기준선,
두 전략의 누적수익률을 표시한다. 누적수익률은 초기 자산 1을 기준으로 계산하며,
첫 평가일에는 두 전략 모두 0%이다.
''',
12: '''
### 6. 기간별 결과

두 기간에 같은 함수를 적용하여 일별 수익률 통계, 성과 지표와 거래 현황을 비교한다.
일별 계산 자료에는 종가, 이동평균, 신호, 포지션, 전일 투자 여부, 수익률, 자산과 낙폭을 저장한다.
''',
14: '''
### 7. 기간 간 비교

2000-2005년에는 이동평균 전략의 누적수익률이 -7.17%로 매수·보유의 -14.22%보다 높았다.
최대낙폭도 -35.80%로 매수·보유의 -49.15%보다 작았다. 다만 두 전략 모두 손실을 기록했고,
Sharpe는 각각 -0.047, -0.041로 이동평균 전략이 더 높지는 않았다.

2020-2025년에는 이동평균 전략이 50.80%의 누적수익률을 기록했지만,
매수·보유의 110.12%에 미치지 못했다. 변동성과 최대낙폭은 줄었으나,
현금 보유로 일부 상승에 참여하지 못해 CAGR과 Sharpe도 낮았다.

같은 20포인트라도 지수 1,000에서는 2%, 지수 4,000에서는 0.5%에 해당한다.
표본 내 일별 `20 / Close` 비율의 중앙값은 2000-2005년 1.75%, 2020-2025년 0.46%이다.
지수 수준이 높을수록 상대적인 밴드가 좁아지지만, 실제 거래 횟수는 추세의 지속성과 반전에도 영향을 받는다.
아래 비율은 기준값의 상대적 크기를 설명하기 위한 값이며, 매매에는 고정된 20포인트를 사용했다.
''',
16: '''
### 8. 가정과 한계

거래비용, 슬리피지, 현금 이자와 배당은 0으로 가정했다.
완성된 종가 신호를 같은 종가에 체결하는 가정은 실제 실행보다 유리할 수 있다.
`^GSPC`는 직접 거래할 수 없는 가격지수이므로, 계산 결과는 가상의 지수 노출 성과이며
실제 ETF 수익률이나 배당을 포함한 총수익률과 다르다.

현금 보유는 손실과 변동성을 줄일 수 있지만 상승 기회도 제한한다.
따라서 낮은 표준편차만으로 전략의 우월성을 판단하기 어렵다.
20포인트 기준은 기간별로 조정하지 않았으며, 두 과거 표본의 결과를 미래 성과로 일반화할 수 없다.
자료의 경계·중복·결측은 검사했지만, 전체 날짜를 별도의 거래소 달력과 대조하지는 않았다.

**참고 자료**

1. 투자론 Project 2 과제 안내 및 `Project_2_Tutorial.ipynb`.
2. [Yahoo Finance, S&P 500 Historical Data](https://finance.yahoo.com/quote/%5EGSPC/history/), 2026-10-30 수집.
3. [yfinance download 문서](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html).
4. [pandas Series 문서](https://pandas.pydata.org/docs/reference/series.html).

코드·보고서 작성 및 검증에 OpenAI Codex를 활용하였다.
''',
18: '''
### 9. 결과 파일

원자료, 일별 계산, 통계표와 차트는 `project2_results`에 저장한다.
실행 정보에는 자료 수집 시각, 분석 설정 및 패키지 버전을 기록한다.
`DOWNLOAD_RESULTS=True`로 설정하면 결과 ZIP 파일을 다운로드한다.
''',
}
COMMENT_REPLACEMENTS = {
    '# 고정된 지수 포인트: 비율이 아님': '# 두 기간에 동일한 20포인트 기준 적용',
    '# 일부 yfinance 버전의 단일 티커 MultiIndex 응답도 처리한다.': '# 종가 열이 다중 인덱스인 경우 단일 티커의 Series로 변환',
    '# 매 호출마다 초기 현금 상태로 리셋': '# 각 분석 기간의 초기 포지션은 현금',
    '# position을 바꾸지 않는다.': '# 직전 포지션 유지',
    '# 핵심: 오늘 수익률에 전일 포지션 적용': '# 전일 종가 신호를 당일 수익률에 적용',
    '# 첫 행의 NaN만 자산 누적 계산을 위해 0으로 바꾼다. 원래 수익률 열은 유지한다.': '# 자산 누적 계산에서만 첫 평가일의 수익률을 0으로 처리',
    '# ±20은 Park이며, Park와 반복 신호가 불필요한 거래를 만들지 않는지 확인한다.': '# 경계값의 Park 처리, 반복 신호 및 초기 현금 상태 검증',
    '# 현금일에 실제 지수는 어떻게 움직였는지 점검하는 보조 수치.': '# 현금 보유 중 지수 상승일과 하락일 집계',
}


def revise_notebooks():
    records = []
    for filename in ['Investment_Project2.ipynb', 'Investment_Project2_Executed.ipynb']:
        path = ROOT / filename
        notebook = json.loads(path.read_text())
        original_outputs = [c.get('outputs') for c in notebook['cells']]
        for i, cell in enumerate(notebook['cells']):
            old = ''.join(cell['source'])
            if i in MARKDOWN:
                new = textwrap.dedent(MARKDOWN[i]).strip() + '\n'
            elif cell['cell_type'] == 'code':
                new = old
                for a, b in COMMENT_REPLACEMENTS.items():
                    new = new.replace(a, b)
                if not old.startswith('%pip'):
                    assert ast.dump(ast.parse(old)) == ast.dump(ast.parse(new))
            else:
                new = old
            cell['source'] = new.splitlines(keepends=True)
        assert original_outputs == [c.get('outputs') for c in notebook['cells']]
        path.write_text(json.dumps(notebook, ensure_ascii=False, indent=1) + '\n')
        records.append({'file': filename, 'code_ast_unchanged': True, 'outputs_unchanged': True,
                        'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    (ROOT / 'submission_revision_checks.json').write_text(json.dumps(records, indent=2) + '\n')


def build_report():
    import pandas as pd
    import matplotlib.pyplot as plt
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import Paragraph, Table, TableStyle, Image
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.colors import HexColor, white
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.enums import TA_LEFT

    pdfmetrics.registerFont(TTFont('Korean', '/Users/kook/Library/Fonts/AppleSDGothicNeoR.ttf'))
    pdfmetrics.registerFont(TTFont('KoreanBold', '/Users/kook/Library/Fonts/AppleSDGothicNeoB.ttf'))
    pdfmetrics.registerFontFamily('Korean', normal='Korean', bold='KoreanBold')
    body = ParagraphStyle('body', fontName='Korean', fontSize=10.2, leading=16.1,
                          textColor=HexColor('#222222'), wordWrap='CJK', alignment=TA_LEFT)
    small = ParagraphStyle('small', parent=body, fontSize=8.6, leading=12.5)
    heading = ParagraphStyle('heading', parent=body, fontName='KoreanBold', fontSize=12.2, leading=19)
    perf = pd.read_csv(ROOT / 'project2_results/period_comparison.csv', index_col=[0, 1])
    W, H = A4
    left, right = 46, 46
    width = W - left - right
    path = OUT / 'Investment_Project2_Report.pdf'
    canvas = Canvas(str(path), pagesize=A4)
    canvas.setTitle('이동평균 매매 전략과 매수·보유 전략의 성과 비교')
    canvas.setAuthor('국준호 (20206449)')

    def rich(text):
        text = re.sub(r'&(?![A-Za-z]+;|#\d+;)', '&amp;', text)
        return text.replace('·', '<font name="Helvetica">·</font>')

    def paragraph(text, y, style=body):
        p = Paragraph(rich(text), style)
        _, h = p.wrap(width, H)
        if y - h < 50:
            raise ValueError(f'Page overflow: {text[:50]}, y={y}, h={h}')
        p.drawOn(canvas, left, y - h)
        return y - h - 9

    def page_header(number, subtitle):
        canvas.setFont('Korean', 8.5)
        canvas.setFillColor(HexColor('#666666'))
        canvas.drawString(left, H - 32, '투자론 | Python Project 2')
        canvas.drawRightString(W - right, H - 32, '국준호 | 20206449')
        canvas.setStrokeColor(HexColor('#bbbbbb'))
        canvas.line(left, H - 40, W - right, H - 40)
        canvas.setFont('Korean', 8)
        canvas.drawString(left, 29, subtitle)
        canvas.drawRightString(W - right, 29, f'{number} / 3')
        return H - 59

    def table(rows, widths, y):
        cells = [[Paragraph(rich(str(v)), small) for v in row] for row in rows]
        t = Table(cells, colWidths=widths)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), HexColor('#edf1f3')),
            ('LINEABOVE', (0, 0), (-1, 0), .8, HexColor('#536773')),
            ('LINEBELOW', (0, 0), (-1, 0), .6, HexColor('#8798a1')),
            ('LINEBELOW', (0, -1), (-1, -1), .7, HexColor('#8798a1')),
            ('LINEBELOW', (0, 1), (-1, -2), .25, HexColor('#dddddd')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING', (0, 0), (-1, -1), 7),
        ]))
        _, h = t.wrap(width, H)
        if y - h < 50:
            raise ValueError('Table overflows page')
        t.drawOn(canvas, left, y - h)
        return y - h - 9

    # Page 1: method, metric definitions and complete performance comparison.
    y = page_header(1, '분석 자료 및 방법')
    title = ParagraphStyle('title', parent=heading, fontSize=19, leading=27)
    y = paragraph('이동평균 매매 전략과<br/>매수·보유 전략의 성과 비교', y, title)
    y = paragraph('S&P 500 가격지수 | 2000-2005년 및 2020-2025년', y, small)
    y = paragraph('1. 자료와 분석 방법', y, heading)
    y = paragraph(
        'Yahoo Finance의 S&P 500 지수(^GSPC) 일별 종가를 사용했다. 실제 평가 기간은 '
        '2000년 1월 3일-2005년 12월 30일과 2020년 1월 2일-2025년 12월 31일이다. '
        '각 기간은 1,508개 거래일로 구성되며, 첫 평가일을 제외한 일별 수익률 관측치는 1,507개이다. '
        '이동평균 계산을 위해 각각 1999년 7월 1일과 2019년 7월 1일부터 수집한 이전 128거래일의 자료를 '
        '추가로 사용했다. 이 자료는 성과 계산에서 제외했고 주말과 시장 휴일을 채우지 않았다.', y)
    y = paragraph(
        'MA21과 MA42는 당일 종가를 포함한 21거래일과 42거래일의 단순평균이다. '
        'D(t)=MA21(t)-MA42(t)가 20포인트를 초과하면 전액 투자하고, -20포인트 미만이면 전액 현금화한다. '
        '그 사이에서는 기존 포지션을 유지한다. 각 기간은 초기 자산 1과 현금 상태로 시작하며, '
        '첫날에도 같은 규칙을 적용한다. 공매도나 레버리지는 사용하지 않았다.', y)
    y = paragraph(
        '코드는 이동평균을 계산한 뒤 분석 기간을 추출하고, 날짜순으로 신호를 읽어 투자 여부를 저장한다. '
        '당일 수익률에는 전일 포지션을 곱했다. 예를 들어 오늘 종가에 발생한 매수 신호는 '
        '다음 거래일 종가까지의 수익률부터 반영된다. 매수·보유는 첫 종가에 투자하여 마지막 종가까지 보유한다. '
        '첫 평가일은 통계에서 제외하되, 이후 현금 보유일의 0 수익률은 포함했다.', y)
    y = paragraph('2. 성과 비교', y, heading)
    keys = list(perf.index)
    rows = [['지표', '2000-2005<br/>이동평균', '2000-2005<br/>매수·보유',
             '2020-2025<br/>이동평균', '2020-2025<br/>매수·보유']]
    for label, col, digits in [
        ('누적수익률 (%)', 'Cumulative return (%)', 2), ('CAGR (%)', 'CAGR (%)', 2),
        ('연환산 변동성 (%)', 'Annualized volatility (%)', 2),
        ('Sharpe', 'Sharpe ratio (rf=0)', 3), ('최대낙폭 (%)', 'Maximum drawdown (%)', 2),
        ('최종 자산', 'Ending wealth', 4)]:
        rows.append([label] + [f'{perf.loc[k, col]:.{digits}f}' for k in keys])
    y = table(rows, [119] + [(width - 119) / 4] * 4, y)
    y = paragraph(
        '주: CAGR은 첫 평가일과 마지막 평가일의 실제 경과일수/365.25로 연환산했다. '
        '변동성은 일별 표본 표준편차(ddof=1)에 √252를 곱했다. Sharpe는 무위험수익률 0에서 '
        '일별 평균/표준편차×√252로 계산했다. 최대낙폭은 누적 자산의 이전 고점 대비 하락률 최솟값이다.', y, small)
    y = paragraph(
        '2000-2005년의 투자 비율은 66.76%(1,006일), 진입 8회·청산 7회였다. '
        '2020-2025년은 71.67%(1,080일), 진입 14회·청산 13회였다. '
        '반복 신호는 거래로 세지 않으며, 종료 시 보유 포지션을 강제로 청산하지 않았다.', y, small)
    canvas.showPage()

    # Page 2: compact charts and interpretation of the two regimes.
    y = page_header(2, '누적수익률 및 위험 비교')
    y = paragraph('3. 기간별 결과 해석', y, heading)
    fig, axes = plt.subplots(2, 1, figsize=(8.2, 4.75))
    for ax, label in zip(axes, ['2000_2005', '2020_2025']):
        d = pd.read_csv(ROOT / f'project2_results/{label}_daily.csv', index_col=0, parse_dates=True)
        ax.plot(d.index, (d.StrategyWealth - 1) * 100, color='#168269', linewidth=1.3, label='MA strategy')
        ax.plot(d.index, (d.BuyHoldWealth - 1) * 100, color='#3976b9', linewidth=1.3, label='Buy and Hold')
        ax.set_title(label.replace('_', '-'), fontsize=10, loc='left')
        ax.set_ylabel('Cumulative return (%)', fontsize=8)
        ax.axhline(0, color='#888888', linewidth=.5)
        ax.grid(alpha=.2)
        ax.legend(fontsize=8, loc='upper left', ncol=2)
        ax.tick_params(labelsize=8)
        ax.margins(x=.015)
    fig.tight_layout(pad=1.1)
    chart = TMP / 'return_comparison.png'
    fig.savefig(chart, dpi=240, facecolor='white')
    plt.close(fig)
    chart_height = width * 4.75 / 8.2
    Image(str(chart), width=width, height=chart_height).drawOn(canvas, left, y-chart_height)
    y -= chart_height + 5
    y = paragraph('그림 1. 초기 자산 1을 기준으로 한 누적 가격수익률. 자료: Yahoo Finance, 직접 계산.', y, small)
    y = paragraph('2000-2005년: 손실과 낙폭 감소', y, heading)
    y = paragraph(
        '이동평균 전략의 누적수익률은 -7.17%로 매수·보유의 -14.22%보다 7.05%p 높았다. '
        '차트에서 현금 보유 구간은 수익률이 평평하게 나타나며, 2000년대 초반 하락의 일부를 피했다. '
        '연환산 변동성은 18.95%에서 11.76%로, 최대낙폭의 크기는 49.15%에서 35.80%로 줄었다. '
        '다만 전략도 최종 손실을 기록했고 Sharpe는 -0.047로 매수·보유의 -0.041보다 낮았다. '
        '평균수익률이 음수인 경우 변동성 감소가 Sharpe 개선으로 이어지지 않을 수 있으므로, '
        '손실 감소와 위험조정성과를 구분해서 볼 필요가 있다.', y)
    y = paragraph('2020-2025년: 위험 감소와 상승 기회 상실', y, heading)
    y = paragraph(
        '전략은 50.80%의 누적수익률을 기록했지만 매수·보유의 110.12%보다 59.33%p 낮았다. '
        'CAGR도 7.09%와 13.18%로 차이가 컸다. 전략은 현금 보유로 연환산 변동성과 최대낙폭을 줄였으나, '
        '상승 구간의 일부에 참여하지 못했다. 특히 차트에서 2023년 이후 매수·보유와의 격차가 커졌다. '
        '현금 보유 427일 가운데 지수 상승일은 230일이었다. '
        'Sharpe 역시 0.590으로 매수·보유의 0.698보다 낮아, 낮은 변동성만으로 전략이 더 우수하다고 볼 수 없다.', y)
    canvas.showPage()

    # Page 3: scaling of the fixed band, distribution and limitations.
    y = page_header(3, '기준값의 의미, 한계 및 참고 자료')
    y = paragraph('4. 같은 20포인트 기준이 다르게 작동하는 이유', y, heading)
    y = paragraph(
        '20포인트는 지수 수준이 1,000일 때 2%, 4,000일 때 0.5%이다. '
        '따라서 지수 수준이 높아질수록 같은 기준값의 상대적인 크기는 작아진다. '
        '표본 내 일별 20/종가 비율의 중앙값은 첫 기간 1.75%, 둘째 기간 0.46%였다. '
        '둘째 기간에는 더 작은 비율의 이동평균 차이로도 밴드를 벗어날 수 있다.', y)
    y = table([
        ['지표', '2000-2005', '2020-2025'],
        ['종가 중앙값 (포인트)', '1,145.57', '4,381.07'],
        ['일별 20/종가 비율의 중앙값 (%)', '1.75', '0.46'],
        ['진입 / 청산 횟수', '8 / 7', '14 / 13'],
    ], [width*.57, width*.215, width*.215], y)
    y = paragraph(
        '실제로 둘째 기간의 진입·청산 횟수가 더 많았다. 그러나 이를 지수 수준만의 영향으로 단정할 수는 없다. '
        '이동평균 차이의 크기와 지속성, 시장의 변동성, 추세 반전도 거래 빈도를 결정한다. '
        '이 분석에서는 두 기간을 비교하기 위해 20포인트 기준을 유지했으며 별도의 최적화는 하지 않았다.', y)
    y = paragraph('5. 수익률 분포와 분석의 한계', y, heading)
    y = paragraph(
        '전략의 일별 표준편차는 두 기간 모두 매수·보유보다 작았고 중앙값은 0%였다. '
        '이는 현금일의 0 수익률이 포함된 결과이다. 그러나 첫 기간 전략의 일별 최저 수익률은 -5.83%로 '
        '매수·보유와 같았다. 하락을 확인한 뒤 포지션을 바꾸는 이동평균 규칙은 모든 급락을 피하지 못한다. '
        '첫 기간의 초과첨도도 전략 4.97, 매수·보유 2.29로, 낮은 표준편차가 곧 극단적 수익률의 부재를 의미하지는 않는다.', y)
    y = paragraph(
        '거래비용, 슬리피지, 현금 이자와 배당은 모두 0으로 두었다. 실제 비용을 반영하면 '
        '거래가 반복되는 전략의 성과가 낮아질 수 있고, 현금 이자는 현금 보유 구간의 성과를 바꾼다. '
        '완성된 종가 신호를 같은 종가에 체결한다는 가정도 실제 시장에서 그대로 구현하기 어렵다. '
        '또한 ^GSPC는 직접 거래할 수 없는 가격지수이므로 이 결과는 실제 ETF 수익률이나 '
        '배당 재투자를 포함한 총수익률이 아니다.', y)
    y = paragraph(
        '두 표본에서 전략은 변동성과 최대낙폭을 낮췄지만, 수익 측면의 효과는 달랐다. '
        '첫 기간에는 손실이 줄었고 둘째 기간에는 수익 기회를 상당 부분 놓쳤다. '
        '따라서 이 전략의 가치는 수익률과 위험을 함께 고려해 판단해야 하며, '
        '두 과거 기간의 결과만으로 미래 성과나 통계적 우월성을 주장할 수 없다.', y)
    y = paragraph('참고 자료', y, heading)
    refs = [
        '투자론 Project 2 과제 안내문 및 Project_2_Tutorial.ipynb.',
        'Yahoo Finance, <link href="https://finance.yahoo.com/quote/%5EGSPC/history/" color="#305b80">S&amp;P 500 Historical Data (^GSPC)</link>. 자료 수집: 2026-10-30.',
        'yfinance, <link href="https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html" color="#305b80">download API 문서</link>; '
        'pandas, <link href="https://pandas.pydata.org/docs/reference/series.html" color="#305b80">Series 통계 함수 문서</link>.',
    ]
    for i, ref in enumerate(refs, 1):
        y = paragraph(f'{i}. {ref}', y, small)
    y = paragraph('코드·보고서 작성 및 검증에 OpenAI Codex를 활용하였다.', y, small)
    canvas.save()
    print(path)


if __name__ == '__main__':
    revise_notebooks()
    build_report()

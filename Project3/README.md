# 투자론 Python Project 3 — 실행 안내

과제 지정 지수 4개와 FRED DTB3를 수집하고 Part A–D를 계산하는 프로그램입니다.
영어 보고서, 결과 CSV, 그림 파일과 제출용 ZIP까지 작성할 수 있습니다.

## 실행

Python 3.10 이상에서 다음 명령을 실행합니다. 이 폴더에는 실행에 사용한 `.venv`가 준비되어 있습니다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python project3.py
```

최초 실행은 Yahoo Finance와 FRED에 인터넷으로 접속합니다. 이후에는 `data/raw/`의
원자료 JSON을 사용합니다. 파일에는 출처, 종목 코드, 수집 시각, 조회 기간, 일별 값이 들어 있습니다.
이 파일은 분석 결과 CSV가 아니라 재현에 사용하는 원자료입니다.

```bash
# 저장된 원자료만으로 전체 분석 재실행
.venv/bin/python project3.py --offline

# 효율적 투자선과 CAL을 화면에 표시 (이미지 파일 저장 없음)
.venv/bin/python project3.py --offline --show-plot

# 데이터를 새로 받아 캐시 교체
.venv/bin/python project3.py --refresh

# CSV 8개와 효율적 투자선 PNG 생성
.venv/bin/python project3.py --offline --export-dir output/results

# 영어 보고서 3쪽과 제출 ZIP까지 전체 재생성
.venv/bin/python build_submission.py --student-id 20206449 --name "Junho Kook"

# 수치 계산 및 데이터 처리 검증
.venv/bin/python -m unittest -v test_project3.py
```

최초 설치 시 `requirements.txt`를 사용합니다. 실행 당시의 전이 의존성까지 포함한
환경 목록은 `requirements-lock.txt`에 있습니다. 외부 서버의 일시적인 장애나 응답 변경은
재다운로드에 영향을 줄 수 있으므로 재현 시 원자료 캐시를 함께 보관합니다.

Google Colab에서는 `project3.py`와 `requirements.txt`를 업로드한 뒤 실행할 수 있습니다.
`data/raw/` 캐시도 같은 폴더 구조로 올리면 다운로드 없이 재현할 수 있습니다.

```python
%pip install -r requirements.txt
%run project3.py --show-plot
```

## 구현 범위

- Part A: 월평균/연율화 수익률, 월별/연율화 표준편차, 월수익률 최솟값/최댓값, 상관계수 행렬.
- Part B: 공매도 없는 GMV 비중, 기대 연수익률, 연율화 변동성.
- Part C: 공매도 없는 최대 샤프비율 포트폴리오의 비중, 기대 연수익률, 변동성, 샤프비율.
- Part D: GMV 이상 기대수익률 구간의 효율적 투자선 150개 점과 CAL, 그래프 표시 함수.

`analyze()`는 가격, 실제 월말 관측일, 월수익률, 월별 무위험수익률, 통계표, 상관/공분산,
최적 비중, 포트폴리오 성과, 효율적 투자선과 각 점의 비중을 `Analysis` 객체로 반환합니다.
`output/pdf/Project3_Report.pdf`에 영어 보고서, `output/results/`에 결과 CSV와 그림,
`output/Project3_20206449 Junho Kook.zip`에 제출용 전체 파일이 생성됩니다.
제출용 영문 실행 안내와 CSV 단위 설명은 `SUBMISSION_README.md`에 있습니다.

## 데이터와 계산 기준

1. Yahoo Finance의 `^GDAXI`, `^FTSE`, `^N225`, `^GSPC`를 사용합니다.
   `auto_adjust=False`, `repair=False`로 원래의 `Close`를 읽습니다. 다른 지수/ETF/국가 포트폴리오로 대체하지 않습니다.
2. 수집 시작일은 1990-12-01이고 마지막 포함일은 과제에 적힌 **2013-12-30**입니다.
   Yahoo의 `end`는 제외 조건이므로 2013-12-31로 지정합니다. 2013년 12월은 30일까지의 마지막 관측치를 사용합니다.
3. 각 시장의 현지 거래일을 유지하고 시장별로 월의 마지막 관측치를 선택합니다.
   서로 다른 휴장일 때문에 일별 공통 거래일만 남기는 처리를 하지 않습니다.
4. 월별 단순수익률은 `P(t) / P(t-1) - 1`입니다. 277개 월말 가격에서
   **1991년 1월~2013년 12월의 276개 월수익률**을 계산합니다.
5. 결측치를 보간하거나 이전 값으로 채우지 않습니다. 월 전체 누락, 월 10개 미만 관측,
   월말 기준 7일 초과로 오래된 최종 관측, 중복 날짜, 비정상 가격을 발견하면 중단합니다.
   이 점검은 월별 분석에 필요한 기본 완전성 점검이며 각 거래소의 전체 일별 거래 달력과 대조하는 검증은 아닙니다.
6. 평균 연수익률은 월평균 × 12, 연율화 표준편차는 월 표본표준편차 × √12,
   연 공분산은 월 표본공분산 × 12입니다. 표본 추정에는 `ddof=1`을 사용합니다.
   평균 연수익률은 CAGR이나 기하평균이 아닙니다.
7. DTB3의 유효 일별 연 금리(퍼센트)를 월별로 평균한 후 **1,200으로 나누어** 월 무위험수익률로 근사합니다.
   DTB3는 은행 할인율 기준의 호가이므로 이 값은 실제 1개월 보유수익률의 정확한 복원이 아닙니다.
   과제에서 세부 변환법을 지정하지 않아 이 단순 근사법을 명시적으로 선택했습니다.
   2013년 12월 금리도 30일까지의 관측치만 사용합니다.
8. 접점 포트폴리오와 CAL에는 위 월 무위험수익률의 표본 평균을 고정된 무위험수익률로 사용합니다.
   `rf_annual = 12 × mean(rf_monthly)`이고, 연 샤프비율은
   `(expected_return_annual - rf_annual) / volatility_annual`입니다.
   분모는 위험자산 포트폴리오 수익률의 표준편차이며, 변동하는 일별/월별 금리를 차감한
   초과수익률 시계열의 표준편차를 따로 사용하지 않습니다. 이는 고정 절편 CAL과 일관된 정의입니다.

## 최적화와 검산

모든 위험자산 포트폴리오에 `sum(w)=1`, `0≤w≤1`을 적용합니다.
GMV는 `w'Σw`를 최소화하고 접점 포트폴리오는 `(μ'w-rf)/sqrt(w'Σw)`를 최대화합니다.
SciPy의 SLSQP를 사용하며 성공 상태와 제약 충족 여부를 확인합니다.

접점 포트폴리오는 양의 초과 기대수익률을 갖는 자산이 있을 때 동등한 볼록 이차문제로 변환합니다.
`e=μ-rf`, `y=w/(e'w)`라 하면 `e'y=1`, `y≥0`에서 `y'Σy`를 최소화한 뒤
`w=y/sum(y)`로 복원할 수 있습니다. 코드에서는 수치 안정성을 위해 `e`를 양의 상수로 스케일링합니다.
따라서 초기값에 따라 달라질 수 있는 비율 최적화 문제를 직접 풀 필요가 없습니다.

별도 검산에서는 4개 자산의 15개 비어 있지 않은 부분집합에 대해 역행렬 기반 해를 구하고,
음의 비중이 없는 후보 중 최적 목적함수를 계산하여 수치 최적화와 대조합니다.
포트폴리오 실제 월수익률로 다시 구한 평균/표준편차, 효율적 투자선의 비중 제약과 단조성,
CAL 위에 효율적 투자선의 점이 없는지도 확인합니다.
테스트의 가상 자료는 함수 검증 전용이며 실제 분석이나 원자료 캐시에 사용하지 않습니다.

## 해석 시 유지해야 할 가정

- 전체 기간의 과거 자료로 추정한 **표본 내 분석**이며 미래 성과나 실제 매매 백테스트가 아닙니다.
- 각 지수는 현지 통화 기준입니다. 환율을 반영한 동일 기준 통화의 투자성과로 해석하면 안 됩니다.
- FTSE 100, Nikkei 225, S&P 500은 지정된 가격지수이므로 배당을 별도로 반영하지 않습니다.
  **DAX의 대표 지수는 배당 재투자를 포함하는 성과지수**입니다. 지정된 `^GDAXI`를 그대로 사용하므로
  네 지수가 모두 배당을 제외한다고 설명해서는 안 됩니다. 이 배당 처리 차이는 비교의 한계입니다.
- CAL은 표본 평균 무위험수익률을 일정한 이자율로 취급합니다. 접점까지의 실선은 무위험자산과의 결합,
  접점 이후의 점선은 같은 금리로 차입할 수 있다는 추가 가정을 나타냅니다.
  위험자산 비중에 대한 공매도 금지와 무위험자산 차입 가정은 구분됩니다.
- 거래비용, 세금, 시장 간 거래시간 차이와 추정 오차는 모델에 반영하지 않습니다.

## 참고한 공식 자료

- [Yahoo Finance / yfinance 다운로드 인자](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html)
- [FRED DTB3: 일별, 연 퍼센트, 할인율 기준](https://fred.stlouisfed.org/series/DTB3)
- [STOXX DAX: 배당 재투자 특징](https://stoxx.com/index/dax/)
- [TreasuryDirect: Treasury bill 할인율과 가격의 관계](https://www.treasurydirect.gov/marketable-securities/understanding-pricing/)

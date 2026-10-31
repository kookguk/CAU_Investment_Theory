# 투자론 Python Project 2

- `Investment_Project2.ipynb`: 출력 없는 과제용 원본 코드 노트북.
- `Investment_Project2_Executed.ipynb`: 실제 Yahoo 자료로 Google Colab에서 실행한 노트북. 모든 표와 두 개의 3패널 차트가 포함되어 있다.
- `output/pdf/Investment_Project2_Report.pdf`: 국준호(20206449)의 영문 제출용 3쪽 보고서.
- `project2_results/`, `project2_results.zip`: 실제 Yahoo 종가 원자료, 일별 계산, 성과표, 그림 및 실행 정보.
- `execution_verification.json`: 실행 셀·그림·오류 점검 및 별도의 현금/지수 수량 계산으로 성과를 대조한 검증 기록.
- `Project_2_Tutorial.ipynb`: 원래 제공된 튜토리얼. 수정하지 않았다.
- `verify_notebook.py`: 실제 다운로드 없이 신호·수익률 시차·지표·출력 기능을 검증하는 로컬 테스트.

## 실제 실행 완료

[Google Colab 노트북 열기](https://colab.research.google.com/drive/1Gqqf83BwufepejXtv9zGTm9sT7uguUr4)

2026년 10월 30일 23:00 KST에 Colab 런타임을 재시작한 뒤 10개 코드 셀을 위에서 아래로 모두 실행했다. Yahoo 자료 다운로드, 날짜/포지션 검증, 표·그림 출력과 파일 저장이 오류 없이 완료되었다. 실행된 `.ipynb`와 결과 ZIP을 다운로드하여 이 폴더에 저장했다.

| 기간 | 전략 누적수익률 | Buy and Hold 누적수익률 | 평가일 수 | 수익률 관측치 수 |
|---|---:|---:|---:|---:|
| 2000–2005 | −7.1717% | −14.2198% | 1,508 | 1,507 |
| 2020–2025 | +50.7965% | +110.1232% | 1,508 | 1,507 |

각 기간의 다운로드에는 이전 128거래일의 워밍업 데이터가 추가로 포함되며, 이 데이터는 보고된 수익률에서 제외된다. 자세한 값과 다운로드 시각·패키지 버전은 `project2_results/run_manifest.json`을 참고한다.

영문 설명·주석·결과 해석은 로컬의 두 과제 노트북에 반영되어 있다. PDF도 전체 영어로 작성했으며, PDF의 Codex 활용 문구는 제외했다. 실행된 노트북의 계산 로직·수치 표·그래프는 유지했고, 결과 해석 출력만 영어로 바꾸었다. 이름은 Junho Kook, 학번은 20206449로 표기했다. `submission_revision_checks.json`에 코드 구문 및 출력 보존 여부를 기록했다. 기존 Colab 링크에는 문장 수정 전 버전이 있으므로, 최신 제출본은 로컬의 `Investment_Project2_Executed.ipynb`이다.

## Colab 실행 방법

1. Google Colab에서 `Investment_Project2.ipynb`를 업로드한다.
2. 첫 셀의 이름·학번을 확인한다.
3. 런타임을 재시작하고 모든 셀을 위에서 아래로 실행한다.
4. 2000–2005년과 2020–2025년 각각의 날짜 점검, 통계표, 성과표, 투자/거래 표, 3패널 차트를 확인한다.
5. **파일 → 다운로드 → .ipynb 다운로드**로 출력이 포함된 노트북을 저장한다.

실행 결과는 `project2_results/` 및 `project2_results.zip`에 저장된다. ZIP 다운로드가 필요하면 마지막 셀의 `DOWNLOAD_RESULTS`를 `True`로 설정한다. ZIP에는 노트북이 포함되지 않으므로 실행된 `.ipynb`는 따로 저장해야 한다.

## 주요 계산 규칙

- `^GSPC`의 조정하지 않은 일별 `Close`, MA21·MA42, 고정 20포인트 밴드.
- 각 기간 6개월 전부터 다운로드하되, 이전 자료는 이동평균에만 사용.
- 매 기간 초기 자산 1·현금으로 시작. Park는 보유 상태 유지.
- 당일 수익률에는 **전 거래일 종가에서 결정한 포지션** 적용.
- 첫 평가일은 수익률 통계에서 제외. 이후 현금일 0 수익률은 포함.
- CAGR은 실제 경과일수/365.25, 변동성과 Sharpe는 연 252거래일 기준.
- 거래 횟수는 첫날 진입과 마지막 종가의 포지션 변경을 포함한다. 마지막 날 변경은 성과에 영향이 없고 강제 청산은 하지 않는다. 이는 마지막 행의 거래 표시를 제거하는 튜토리얼과 다른 명시적 집계 규칙이다.

## 로컬 검증

NumPy, pandas, Matplotlib, IPython, yfinance가 설치된 Python에서:

```sh
python3 verify_notebook.py
```

이 로컬 테스트는 가상 가격만 사용하고 임시 폴더에서 실행한다. 가상 가격의 결과를 실제 과제 결과로 저장하거나 노트북 출력에 삽입하지 않는다. 위의 실행 완료 노트북과 결과 폴더에는 실제 Yahoo 자료를 사용한 Colab 결과만 저장되어 있다.

## 제출

2026년 11월 1일 23:59 KST까지 eClass에 **`Investment_Project2_Executed.ipynb`와 `output/pdf/Investment_Project2_Report.pdf`**를 제출한다. 두 파일에 국준호·20206449를 반영했다. 분석 결과와 코드의 작동 방식, 자료 출처 및 도움 표기를 확인한다.

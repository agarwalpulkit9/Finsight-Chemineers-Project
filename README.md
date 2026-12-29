# Week 3 FinSight: Financial Data Reliability and Credit Risk Engine

Chemineers Winter Project 2026-27. Company: **Deepak Nitrite Limited**.

## What this project does

A score is only useful if the numbers behind it are right. So this project first cleans and checks the financial data, and only then calculates a credit risk score.

It does five things:

1. Cleans numbers from the annual report and saves them in one table.
2. Checks every value and marks it as accepted, flagged or rejected.
3. Compares the extracted values with a small reference set (gold set).
4. Shows some basic statistics using simulated data.
5. Calculates the Altman Z'' score for two years.

## Data sources

| What | Source |
|---|---|
| All financial figures | Deepak Nitrite Annual Integrated Report 2025-26 |
| Credit rating (only for comparison) | ICRA rating rationale for Deepak Nitrite Limited, dated 27 August 2026 |

- Consolidated statements only.
- All money values are in Rs crore.
- Years: FY 2025-26 and FY 2024-25.
- Page numbers are the ones printed on the report pages.

## Folder structure

```
data/
  raw_or_source_data/        text of the report pages used
  gold_set.csv               30 reference values
  normalised_data.csv        cleaned data (33 items, 2 years)
src/
  normalisation.py           cleans numbers, units and year labels
  validation.py              checks the data and compares it with the gold set
  credit_risk.py             Z'' score
notebooks/
  statistical_analysis.ipynb statistics on simulated data
tests/
  test_core_functions.py     tests
outputs/
  validation_results.csv     status of every record
  check_results.csv          balance sheet, EBITDA and ratio checks
  gold_comparison.csv        gold value next to extracted value
  evaluation_metrics.csv     accuracy, coverage, silent error rate
  error_analysis.csv         errors added on purpose and how they were caught
  credit_risk_results.csv    ratios, score and zone
report.pdf                   short summary of the results
requirements.txt             Python packages needed
```

## How to run it

You need Python 3. Run these from the main project folder:

```
pip install -r requirements.txt
python src/normalisation.py
python src/validation.py
python src/credit_risk.py
python -m pytest
jupyter notebook notebooks/statistical_analysis.ipynb
```

## How the checking works

- **Rejected:** wrong company, unit, scope or year, or a value that cannot be negative is negative.
- **Flagged:** the value is missing, or it breaks a check (for example, the balance sheet does not balance).
- **Accepted:** everything else.

For a flagged or rejected value, the program reads the source line again. It then says either to send it for manual review, or to leave it empty. It never fills in a value by guessing.

## Results

| Result | Value |
|---|---|
| Records accepted | 65 of 66 |
| Records flagged | 1 (exceptional items for FY 2024-25 is shown as "-") |
| Cross-checks passed | 22 of 22 |
| Injected errors caught | 6 of 6 |
| Accuracy against gold set | 30 of 30 |
| Z'' score, FY 2024-25 | 7.39 (Safe) |
| Z'' score, FY 2025-26 | 6.15 (Safe) |

The score went down but stayed well inside the safe zone. Working capital and EBIT fell, and liabilities went up. ICRA's rating of AA (Stable) also points to a financially sound company.

The injected errors are **made up for testing**. They are not mistakes found in the report.

## Choices I made

- **EBIT** = profit before tax (after exceptional items) + finance costs.
- **Book value of equity** = total equity, including non-controlling interest.
- **Retained earnings** are taken from Note 19, other equity.
- Only values marked "accepted" are used in the score.

## Known limitations

- The script reads a text copy of the report and looks for fixed line labels. It will not work on another report without changes.
- A few figures used only for cross-checking (net worth, two ratios, finance cost without lease interest) and the credit rating are typed into the code.
- The gold set covers only 30 values. A 100% match does not prove that every value is correct.
- The `verification_status` column in `gold_set.csv` shows what has been checked by hand. Rows marked `pending_manual_check` have not been checked yet.
- Cohen's kappa is not calculated, because there are no two independent human annotations.
- The Z'' score is only a screening tool. It uses past balance sheet figures and ignores future spending plans. ICRA expects the large capital expenditure to weaken credit measures for some years.
- Only two years are compared, so this is not a long-term trend.
- Data in the notebook is simulated and is not company data.

## Use of AI

I used an AI tool (Claude) to help prepare the data files, the gold set, the code, the tests, the notebook and this README.

"""Clean the numbers taken from the report and save them as one table.

Run from the project folder:  python src/normalisation.py
"""
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw_or_source_data"
COMPANY = "Deepak Nitrite Limited"

# Words that mean "there is no value here". We never turn these into zero.
MISSING = {"", "-", "–", "—", "NA", "N/A", "NIL"}

# How much to multiply by to get Rs crore.
TO_CRORE = {"crore": 1, "lakh": 0.01, "million": 0.1, "billion": 100}

# One number as printed in the report: 1,234.56 or (55.25) or -
NUMBER = r"(\(?-?[\d,]*\d(?:\.\d+)?\)?|-)"


def parse_number(text):
    """Turn printed text into a number. Returns None if the value is missing."""
    if text is None or str(text).strip().upper() in MISSING:
        return None
    s = str(text).strip().replace(",", "").replace("₹", "").strip()
    negative = s.startswith("(") and s.endswith(")")
    if negative:
        s = s[1:-1]
    value = float(s)  # raises ValueError for words, so bad text is noticed
    return -value if negative else value


def to_crore(value, unit):
    """Convert a value to Rs crore."""
    if value is None:
        return None
    key = unit.lower().strip().rstrip("s")
    if key not in TO_CRORE:
        raise ValueError(f"Unknown unit: {unit}")
    return round(value * TO_CRORE[key], 4)


def label_year(text):
    """Turn a period heading into 'FY2025-26'. Unclear periods are flagged."""
    s = str(text).strip()
    match = re.search(r"March 31,? *(20\d\d)", s)
    if match:
        end = int(match.group(1))
        return f"FY{end - 1}-{str(end)[2:]}"
    match = re.fullmatch(r"FY ?(20\d\d)-(\d\d)", s)
    if match and (int(match.group(1)) + 1) % 100 == int(match.group(2)):
        return f"FY{match.group(1)}-{match.group(2)}"
    return "AMBIGUOUS"  # for example "FY26" or "2025" on its own


# metric name, page, statement, text at the start of the line in the report
FIELDS = [
    ("property_plant_equipment", 402, "Balance sheet", "(a) Property, Plant and Equipment 2"),
    ("capital_work_in_progress", 402, "Balance sheet", "(b) Capital Work-in-Progress 2"),
    ("total_non_current_assets", 402, "Balance sheet", "Total Non-Current Assets"),
    ("inventories", 402, "Balance sheet", "(a) Inventories 10"),
    ("current_investments", 402, "Balance sheet", "Investments 11"),
    ("trade_receivables", 402, "Balance sheet", "Trade Receivables 12"),
    ("cash_and_cash_equivalents", 402, "Balance sheet", "Cash and Cash Equivalents 13"),
    ("total_current_assets", 402, "Balance sheet", "Total Current Assets"),
    ("total_assets", 402, "Balance sheet", "TOTAL ASSETS"),
    ("equity_share_capital", 402, "Balance sheet", "(a) Equity Share Capital 18"),
    ("other_equity", 402, "Balance sheet", "(b) Other Equity 19"),
    ("non_controlling_interest", 402, "Balance sheet", "(c) Non-Controlling Interest"),
    ("total_equity", 402, "Balance sheet", "Total Equity"),
    ("non_current_borrowings", 402, "Balance sheet", "Borrowings 20"),
    ("total_non_current_liabilities", 402, "Balance sheet", "Total Non-Current Liabilities"),
    ("current_borrowings", 402, "Balance sheet", "Borrowings 23"),
    ("total_current_liabilities", 402, "Balance sheet", "Total Current Liabilities"),
    ("total_liabilities", 402, "Balance sheet", "Total Liabilities"),
    ("revenue_from_operations", 403, "Profit and loss", "I. Revenue from Operations 28"),
    ("other_income", 403, "Profit and loss", "II. Other Income 29"),
    ("total_income", 403, "Profit and loss", "III. Total Income (I+II)"),
    ("finance_costs", 403, "Profit and loss", "(f) Finance Costs 34"),
    ("depreciation_amortisation", 403, "Profit and loss", "(g) Depreciation and Amortisation Expense 35"),
    ("total_expenses", 403, "Profit and loss", "Total Expenses (IV)"),
    ("profit_before_exceptional_and_tax", 403, "Profit and loss", "V. Profit before Exceptional Items and Tax (III-IV)"),
    ("exceptional_items", 403, "Profit and loss", "VI. Exceptional Items 49"),
    ("profit_before_tax", 403, "Profit and loss", "VII. Profit before tax (V-VI)"),
    ("current_tax", 403, "Profit and loss", "(a) Current Tax"),
    ("deferred_tax", 403, "Profit and loss", "(b) Deferred Tax"),
    ("profit_after_tax", 403, "Profit and loss", "IX. Profit for the Year (VII-VIII)"),
    ("operating_cash_flow", 404, "Cash flow", "Net Cash Inflow from Operating Activities (A)"),
    ("retained_earnings", 429, "Note 19 Other equity", "(a) Retained Earnings"),
    ("ebitda_excl_other_income", 445, "Note 42 Capital management", "EBITDA (excluding other income & exceptional item)"),
]


def find_values(page, label):
    """Return the two printed values (FY2025-26, FY2024-25) on the line."""
    text = (RAW / f"page_{page}.txt").read_text(encoding="utf-8")
    pattern = re.compile(re.escape(label) + r" +" + NUMBER + r" +" + NUMBER + r"\s*$")
    for line in text.splitlines():
        match = pattern.match(line.strip())
        if match:
            return match.group(1), match.group(2)
    return None, None  # not found: leave it empty, do not guess


def build_table():
    rows = []
    for metric, page, statement, label in FIELDS:
        raw_values = find_values(page, label)
        for year, raw in zip(["FY2025-26", "FY2024-25"], raw_values):
            value = to_crore(parse_number(raw), "crore")
            rows.append({
                "company": COMPANY,
                "metric": metric,
                "raw_value": raw if raw is not None else "",
                "value": value,
                "unit": "INR crore",
                "financial_year": year,
                "scope": "consolidated",
                "report_page": page,
                "statement": statement,
                "verification_status": "unavailable" if value is None else "extracted_not_verified",
            })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    table = build_table()
    table.to_csv(ROOT / "data" / "normalised_data.csv", index=False)
    print(f"Saved {len(table)} rows, {table['value'].isna().sum()} without a value.")

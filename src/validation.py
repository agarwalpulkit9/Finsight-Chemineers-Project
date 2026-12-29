"""Check the extracted data and compare it with the gold set.

Run from the project folder:  python src/validation.py
Creates: outputs/validation_results.csv, outputs/check_results.csv,
         outputs/gold_comparison.csv, outputs/evaluation_metrics.csv,
         outputs/error_analysis.csv

Each record gets one of three statuses:
  accepted - passed every check
  flagged  - needs a person to look at it (a check failed or value is missing)
  rejected - cannot be used at all (wrong company, unit, scope or year)
"""
from pathlib import Path
from typing import Literal, Optional

import pandas as pd
from pydantic import BaseModel, ValidationError

from normalisation import COMPANY, FIELDS, find_values, parse_number

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "outputs"
YEARS = ["FY2025-26", "FY2024-25"]
TOLERANCE = 0.05  # Rs crore, allows for rounding

# Items that can never be negative
NOT_NEGATIVE = {
    "inventories", "trade_receivables", "cash_and_cash_equivalents",
    "total_current_assets", "total_non_current_assets", "total_assets",
    "total_current_liabilities", "total_liabilities", "revenue_from_operations",
}


class Record(BaseModel):
    """The shape every row must have before we use it."""
    company: Literal["Deepak Nitrite Limited"]
    metric: str
    value: Optional[float]
    unit: Literal["INR crore"]
    financial_year: Literal["FY2025-26", "FY2024-25"]
    scope: Literal["consolidated"]
    report_page: int
    statement: str


# Figures the report states elsewhere. We use them only to cross-check.
# (name, page, FY2025-26, FY2024-25)
REPORTED = {
    "net_worth": (164, 5837, 5389),
    "borrowings_to_equity_pct": (445, 26.03, 21.58),
    "interest_coverage": (445, 25.35, 46.77),
}
# Finance cost without lease interest, page 445. Needed for the EBITDA check.
FINANCE_COST_EX_LEASE = {"FY2025-26": 38.39, "FY2024-25": 23.25}

# Each check: name, metrics used, rule giving (expected, found), allowed gap
CHECKS = [
    ("balance_sheet_balances",
     ["total_assets", "total_equity", "total_liabilities"],
     lambda v, y: (v["total_assets"], v["total_equity"] + v["total_liabilities"]), TOLERANCE),
    ("assets_add_up",
     ["total_assets", "total_non_current_assets", "total_current_assets"],
     lambda v, y: (v["total_assets"], v["total_non_current_assets"] + v["total_current_assets"]), TOLERANCE),
    ("liabilities_add_up",
     ["total_liabilities", "total_non_current_liabilities", "total_current_liabilities"],
     lambda v, y: (v["total_liabilities"],
                   v["total_non_current_liabilities"] + v["total_current_liabilities"]), TOLERANCE),
    ("equity_adds_up",
     ["total_equity", "equity_share_capital", "other_equity", "non_controlling_interest"],
     lambda v, y: (v["total_equity"],
                   v["equity_share_capital"] + v["other_equity"] + v["non_controlling_interest"]), TOLERANCE),
    ("net_worth_matches_report",  # report shows net worth rounded to whole crore
     ["equity_share_capital", "other_equity"],
     lambda v, y: (REPORTED["net_worth"][1 + YEARS.index(y)],
                   v["equity_share_capital"] + v["other_equity"]), 0.5),
    ("total_income_adds_up",
     ["total_income", "revenue_from_operations", "other_income"],
     lambda v, y: (v["total_income"], v["revenue_from_operations"] + v["other_income"]), TOLERANCE),
    ("profit_before_tax_adds_up",
     ["profit_before_tax", "total_income", "total_expenses"],
     lambda v, y: (v["profit_before_tax"],
                   v["total_income"] - v["total_expenses"] - v.get("exceptional_items", 0)), TOLERANCE),
    ("profit_after_tax_adds_up",
     ["profit_after_tax", "profit_before_tax", "current_tax", "deferred_tax"],
     lambda v, y: (v["profit_after_tax"],
                   v["profit_before_tax"] - v["current_tax"] - v["deferred_tax"]), TOLERANCE),
    ("ebitda_matches_ebit_and_depreciation",
     ["ebitda_excl_other_income", "profit_before_tax", "depreciation_amortisation", "other_income"],
     lambda v, y: (v["ebitda_excl_other_income"],
                   v["profit_before_tax"] + v.get("exceptional_items", 0)
                   + FINANCE_COST_EX_LEASE[y] + v["depreciation_amortisation"]
                   - v["other_income"]), TOLERANCE),
    ("borrowings_ratio_matches_report",
     ["non_current_borrowings", "current_borrowings", "total_equity"],
     lambda v, y: (REPORTED["borrowings_to_equity_pct"][1 + YEARS.index(y)],
                   100 * (v["non_current_borrowings"] + v["current_borrowings"]) / v["total_equity"]), 0.01),
    ("interest_coverage_matches_report",
     ["ebitda_excl_other_income"],
     lambda v, y: (REPORTED["interest_coverage"][1 + YEARS.index(y)],
                   v["ebitda_excl_other_income"] / FINANCE_COST_EX_LEASE[y]), 0.01),
]


def check_record(row):
    """Return the reason a single row is unusable, or '' if it is fine."""
    data = {k: (None if pd.isna(v) else v) for k, v in row.items()}
    try:
        Record(**data)
    except ValidationError as error:
        return "; ".join(f"wrong {e['loc'][0]}: {e['input']}" for e in error.errors())
    if data["value"] is not None and data["metric"] in NOT_NEGATIVE and data["value"] < 0:
        return "value cannot be negative"
    return ""


def retry(row):
    """Read the source line again and say what to do next."""
    for metric, page, _, label in FIELDS:
        if metric == row["metric"] and row["financial_year"] in YEARS:
            raw = find_values(page, label)[YEARS.index(row["financial_year"])]
            source = parse_number(raw)
            if source is None:
                return "abstain: source has no value, keep it empty"
            if pd.isna(row["value"]) or abs(source - row["value"]) > TOLERANCE:
                return f"retry found {source} on page {page}: send to manual review"
            return "retry gave the same value: send to manual review"
    return "abstain: no source line available"


def validate(table):
    """Validate a table. Returns (table with status, list of check results)."""
    table = table.reset_index(drop=True).copy()
    table["status"], table["reason"] = "accepted", ""

    for i, row in table.iterrows():
        problem = check_record(row.drop(["status", "reason"]).to_dict())
        if problem:
            table.loc[i, ["status", "reason"]] = ["rejected", problem]
        elif pd.isna(row["value"]):
            table.loc[i, ["status", "reason"]] = ["flagged", "value not available"]

    results = []
    for year in YEARS:
        usable = table[(table.financial_year == year) & (table.status != "rejected")]
        values = usable.dropna(subset=["value"]).set_index("metric")["value"].to_dict()
        for name, needed, rule, allowed in CHECKS:
            missing = [m for m in needed if m not in values]
            if missing:
                results.append({"check": name, "financial_year": year, "expected": None,
                                "found": None, "result": "not checked: " + ", ".join(missing)})
                continue
            expected, found = rule(values, year)
            passed = abs(expected - found) <= allowed
            results.append({"check": name, "financial_year": year, "expected": round(expected, 2),
                            "found": round(found, 2), "result": "pass" if passed else "fail"})
            if not passed:
                rows = usable[usable.metric.isin(needed)].index
                for i in rows:
                    table.loc[i, "status"] = "flagged"
                    if name not in table.loc[i, "reason"]:
                        table.loc[i, "reason"] = (table.loc[i, "reason"] + " failed " + name).strip()

    table["action"] = "none"
    for i, row in table[table.status != "accepted"].iterrows():
        table.loc[i, "action"] = retry(row)
    return table, pd.DataFrame(results)


# --- injected errors (made-up test cases, NOT real report data) ---------------

# name, metric, year, column to change, wrong value, likely source, consequence
INJECTED = [
    ("standalone_in_consolidated", "total_assets", "FY2025-26", "value", 3806.74,
     "Picked from the standalone balance sheet", "All ratios using total assets become wrong"),
    ("wrong_unit", "inventories", "FY2024-25", "unit", "INR lakh",
     "Unit heading read wrongly", "Value would be off by 100 times"),
    ("net_worth_as_total_equity", "total_equity", "FY2025-26", "value", 5837.0,
     "Net worth leaves out non-controlling interest", "Balance sheet and X4 are slightly wrong"),
    ("total_income_as_revenue", "revenue_from_operations", "FY2025-26", "value", 7946.94,
     "Headline total income taken as revenue", "Revenue and margins are overstated"),
    ("unclear_year", "profit_after_tax", "FY2025-26", "financial_year", "FY26",
     "Short year label in a heading or chart", "Value may be put in the wrong year"),
    ("swapped_year", "total_current_assets", "FY2025-26", "value", 3297.11,
     "Columns read in the wrong order", "Liquidity and the Z score become wrong"),
]


def run_injected_tests(clean):
    rows = []
    for name, metric, year, column, wrong, source, consequence in INJECTED:
        bad = clean.copy()
        i = bad[(bad.metric == metric) & (bad.financial_year == year)].index[0]
        bad.loc[i, column] = wrong
        checked, _ = validate(bad)
        result = checked.loc[i]
        rows.append({"test": name, "data_type": "injected (simulated error)", "metric": metric,
                     "financial_year": year, "changed_column": column, "wrong_value": wrong,
                     "status": result.status, "evidence": result.reason,
                     "action": result.action, "detected": result.status != "accepted",
                     "likely_source": source, "consequence": consequence})
    return pd.DataFrame(rows)


# --- comparison with the gold set --------------------------------------------

def evaluate(checked, gold):
    m = gold.merge(checked[["metric", "financial_year", "value", "unit", "scope", "status"]],
                   on=["metric", "financial_year"], how="left", suffixes=("_gold", "_extracted"))
    m["answered"] = m.value_extracted.notna()
    m["correct"] = (m.answered & ((m.value_gold - m.value_extracted).abs() <= 0.005)
                    & (m.unit_gold == m.unit_extracted) & (m.scope_gold == m.scope_extracted))
    m["silent_error"] = m.answered & ~m.correct & (m.status == "accepted")

    total, answered, correct = len(m), int(m.answered.sum()), int(m.correct.sum())
    unchecked = int((gold.verification_status != "verified").sum())
    metrics = pd.DataFrame([
        ("gold_fields", total, "Number of fields in the gold set"),
        ("overall_accuracy", round(correct / total, 4), "correct / all gold fields"),
        ("coverage", round(answered / total, 4), "answered / all gold fields"),
        ("accuracy_on_answered", round(correct / answered, 4) if answered else None, "correct / answered"),
        ("silent_error_rate", round(int(m.silent_error.sum()) / answered, 4) if answered else None,
         "wrong but accepted / answered"),
        ("cohens_kappa", "not calculated", "There are no two independent human annotations"),
        ("gold_fields_not_yet_verified", unchecked, "Check these against the report"),
    ], columns=["metric", "value", "meaning"])
    return m, metrics


def main():
    OUT.mkdir(exist_ok=True)
    data = pd.read_csv(DATA / "normalised_data.csv")
    gold = pd.read_csv(DATA / "gold_set.csv")

    checked, checks = validate(data)
    checked.to_csv(OUT / "validation_results.csv", index=False)
    checks.to_csv(OUT / "check_results.csv", index=False)

    comparison, metrics = evaluate(checked, gold)
    comparison.to_csv(OUT / "gold_comparison.csv", index=False)
    metrics.to_csv(OUT / "evaluation_metrics.csv", index=False)

    injected = run_injected_tests(data)
    injected.to_csv(OUT / "error_analysis.csv", index=False)

    print(checked.status.value_counts().to_string())
    print(checks.result.value_counts().to_string())
    print(metrics[["metric", "value"]].to_string(index=False))
    print(injected[["test", "status", "detected"]].to_string(index=False))


if __name__ == "__main__":
    main()

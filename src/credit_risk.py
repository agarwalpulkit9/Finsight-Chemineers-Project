"""Altman Z'' score for each year.

Run from the project folder:  python src/credit_risk.py
Creates: outputs/credit_risk_results.csv

Z'' = 6.56*X1 + 3.26*X2 + 6.72*X3 + 1.05*X4
Safe: above 2.6    Grey: 1.1 to 2.6    Distress: below 1.1

Choices made here:
  EBIT              = profit before tax (after exceptional items) + finance costs
  Book value equity = total equity (includes non-controlling interest)
"""
from pathlib import Path

import pandas as pd

from validation import validate

ROOT = Path(__file__).resolve().parents[1]

# Published rating, used only for comparison
RATING = {
    "published_rating": "[ICRA]AA (Stable), long term",
    "rating_date": "27 August 2026",
    "rating_source": "ICRA rationale, Deepak Nitrite Limited: Ratings reaffirmed and assigned for enhanced amount (www.icra.in)",
}

NEEDED = ["total_current_assets", "total_current_liabilities", "total_assets",
          "retained_earnings", "profit_before_tax", "finance_costs",
          "total_equity", "total_liabilities"]


def z_score(x1, x2, x3, x4):
    return 6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * x4


def zone(z):
    if z > 2.6:
        return "Safe"
    if z >= 1.1:
        return "Grey"
    return "Distress"


def calculate(values):
    """values: dict of metric -> number for one year. No value, no score."""
    missing = [m for m in NEEDED if m not in values or pd.isna(values[m])]
    if missing:
        return {"z_score": None, "zone": "unavailable", "missing": ", ".join(missing)}
    if values["total_assets"] == 0 or values["total_liabilities"] == 0:
        return {"z_score": None, "zone": "unavailable", "missing": "zero denominator"}

    ebit = values["profit_before_tax"] + values["finance_costs"]
    x1 = (values["total_current_assets"] - values["total_current_liabilities"]) / values["total_assets"]
    x2 = values["retained_earnings"] / values["total_assets"]
    x3 = ebit / values["total_assets"]
    x4 = values["total_equity"] / values["total_liabilities"]
    z = z_score(x1, x2, x3, x4)
    return {"ebit": round(ebit, 2), "x1": round(x1, 4), "x2": round(x2, 4),
            "x3": round(x3, 4), "x4": round(x4, 4), "z_score": round(z, 2),
            "zone": zone(z), "missing": ""}


def main():
    checked, _ = validate(pd.read_csv(ROOT / "data" / "normalised_data.csv"))
    accepted = checked[checked.status == "accepted"]  # only trusted values

    rows = []
    for year in ["FY2024-25", "FY2025-26"]:
        values = accepted[accepted.financial_year == year].set_index("metric")["value"].to_dict()
        rows.append({"company": "Deepak Nitrite Limited", "financial_year": year,
                     **calculate(values), **RATING})

    result = pd.DataFrame(rows)
    (ROOT / "outputs").mkdir(exist_ok=True)
    result.to_csv(ROOT / "outputs" / "credit_risk_results.csv", index=False)
    print(result[["financial_year", "x1", "x2", "x3", "x4", "z_score", "zone"]].to_string(index=False))


if __name__ == "__main__":
    main()

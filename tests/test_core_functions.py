"""Tests for normalisation, validation and the Z'' score.

Run from the project folder:  python -m pytest
All wrong values used here are made up for testing.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from credit_risk import calculate, zone
from normalisation import label_year, parse_number, to_crore
from validation import validate


@pytest.fixture
def data():
    """A fresh copy of the clean data for every test."""
    return pd.read_csv(ROOT / "data" / "normalised_data.csv")


def change(table, metric, column, new_value, year="FY2025-26"):
    """Put one wrong value in the table, check it, and return that row."""
    i = table[(table.metric == metric) & (table.financial_year == year)].index[0]
    table.loc[i, column] = new_value
    checked, _ = validate(table)
    return checked.loc[i]


# --- normalisation -----------------------------------------------------------

def test_number_with_commas_and_decimals():
    assert parse_number("8,680.68") == 8680.68


def test_number_in_brackets_is_negative():
    assert parse_number("(55.25)") == -55.25


@pytest.mark.parametrize("marker", ["-", "", "NA", "Nil", None])
def test_missing_value_is_not_turned_into_zero(marker):
    assert parse_number(marker) is None


def test_words_are_not_accepted_as_numbers():
    with pytest.raises(ValueError):
        parse_number("see note")


def test_units_are_converted_to_crore():
    assert to_crore(100, "lakh") == 1
    assert to_crore(10, "million") == 1
    assert to_crore(1, "billion") == 100


def test_unknown_unit_gives_an_error():
    with pytest.raises(ValueError):
        to_crore(5, "dozen")


def test_year_label_from_report_heading():
    assert label_year("March 31, 2026") == "FY2025-26"


def test_unclear_year_is_flagged():
    assert label_year("FY26") == "AMBIGUOUS"


# --- validation --------------------------------------------------------------

def test_clean_data_passes_all_checks(data):
    _, checks = validate(data)
    assert (checks.result == "pass").all()


def test_missing_value_is_flagged(data):
    checked, _ = validate(data)
    row = checked[(checked.metric == "exceptional_items") & (checked.financial_year == "FY2024-25")].iloc[0]
    assert row.status == "flagged"
    assert pd.isna(row.value)


@pytest.mark.parametrize("column, wrong", [
    ("unit", "INR lakh"),
    ("scope", "standalone"),
    ("company", "Some Other Company"),
    ("financial_year", "FY26"),
])
def test_wrong_label_is_rejected(data, column, wrong):
    assert change(data, "total_assets", column, wrong).status == "rejected"


def test_balance_sheet_mismatch_is_flagged(data):
    row = change(data, "total_assets", "value", 9999.0)
    assert row.status == "flagged"
    assert "balance_sheet_balances" in row.reason


def test_negative_inventory_is_rejected(data):
    assert change(data, "inventories", "value", -10.0).status == "rejected"


# --- credit risk -------------------------------------------------------------

@pytest.mark.parametrize("score, expected", [
    (3.0, "Safe"), (2.6, "Grey"), (1.1, "Grey"), (1.0, "Distress"),
])
def test_zone_limits(score, expected):
    assert zone(score) == expected


def test_z_score_with_simple_numbers():
    values = {"total_current_assets": 40, "total_current_liabilities": 20,
              "total_assets": 100, "retained_earnings": 30, "profit_before_tax": 9,
              "finance_costs": 1, "total_equity": 60, "total_liabilities": 40}
    # X1=0.2, X2=0.3, X3=0.1, X4=1.5
    assert calculate(values)["z_score"] == pytest.approx(4.54, abs=0.01)


def test_no_score_when_an_input_is_missing():
    result = calculate({"total_assets": 100})
    assert result["z_score"] is None
    assert result["zone"] == "unavailable"

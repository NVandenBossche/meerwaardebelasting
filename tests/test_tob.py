"""Beurstaks (TOB). Tarieven en plafonds van de FOD Financiën."""
from datetime import date
from decimal import Decimal as D

import pytest

from meerwaarde.tob import deadline, tob_amount


@pytest.mark.parametrize("amount, rate, expected", [
    (1000, "0.0035", "3.50"), (56123, "0.0012", "67.35"),
    (2000000, "0.0012", "1300"), (500000, "0.0035", "1600"), (400000, "0.0132", "4000")])
def test_tax_is_capped_per_transaction(amount, rate, expected):
    assert tob_amount(D(amount), D(rate)) == D(expected)


@pytest.mark.parametrize("traded, expected", [
    (date(2026, 12, 17), date(2027, 2, 26)),  # 28 februari 2027 is een zondag
    (date(2026, 11, 5), date(2027, 1, 29)), (date(2026, 4, 1), date(2026, 6, 30))])
def test_declaration_is_due_on_the_last_working_day_of_the_second_month(traded, expected):
    assert deadline(traded) == expected

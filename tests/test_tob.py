"""Beurstaks (TOB). Tarieven en plafonds van de FOD Financiën."""
from decimal import Decimal as D

import pytest

from meerwaarde.tob import tob_amount


@pytest.mark.parametrize("amount, rate, expected", [
    (1000, "0.0035", "3.50"), (56123, "0.0012", "67.35"),
    (2000000, "0.0012", "1300"), (500000, "0.0035", "1600"), (400000, "0.0132", "4000")])
def test_tax_is_capped_per_transaction(amount, rate, expected):
    assert tob_amount(D(amount), D(rate)) == D(expected)

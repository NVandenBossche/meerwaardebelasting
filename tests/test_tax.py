from decimal import Decimal as D

import pytest

from meerwaarde.models import Ownership
from meerwaarde.tax import YEAR_2026, assess, next_year_supplement, shares


def test_common_property_is_split_in_half():  # rn. 15
    assert shares(Ownership.COMMON) == (D("0.5"), D("0.5"))


def test_own_property_belongs_to_one_partner():  # rn. 15
    assert shares(Ownership.PARTNER_A) == (1, 0)
    assert shares(Ownership.PARTNER_B) == (0, 1)


def test_losses_are_deducted_before_the_exemption():  # rn. 171-174
    result = assess([D(12000), D(-1500)])
    assert (result.gains, result.losses, result.net) == (12000, 1500, 10500)
    assert (result.exempt, result.taxable, result.tax) == (10000, 500, 50)


def test_unused_exemption_remains_available():
    assert assess([D(4000)]).room == 6000


def test_net_loss_is_not_taxed_and_does_not_enlarge_the_exemption():
    result = assess([D(-800)])
    assert (result.net, result.exempt, result.taxable, result.tax) == (-800, 0, 0, 0)
    assert result.room == 10800  # eerst het verlies goedmaken, dan de vrijstelling


@pytest.mark.parametrize("used, supplement", [(0, 1000), (200, 800), (1000, 0), (1500, 0)])
def test_supplement_for_next_year(used, supplement):  # rn. 96; 200 euro = voorbeeld FOD-site
    assert next_year_supplement(D(used)) == supplement


def test_parameters_of_income_year_2026():
    assert (YEAR_2026.exemption, YEAR_2026.rate, YEAR_2026.assessment_year) == (10000, D("0.10"), 2027)

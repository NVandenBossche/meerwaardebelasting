"""Belastingregels per belastingplichtige voor het algemene regime (art. 90, 9°, c) WIB 92)."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from .models import Ownership


@dataclass(frozen=True)
class TaxYear:
    income_year: int
    assessment_year: int
    exemption: Decimal
    supplement: Decimal  # extra vrijstelling die je naar volgend jaar kunt meenemen
    rate: Decimal


# rn. 92 en 94. De aanvullende vrijstelling telt pas vanaf inkomstenjaar 2027 (rn. 93).
YEAR_2026 = TaxYear(2026, 2027, Decimal(10000), Decimal(1000), Decimal("0.10"))


@dataclass(frozen=True)
class Assessment:
    gains: Decimal
    losses: Decimal
    net: Decimal
    exempt: Decimal
    taxable: Decimal
    tax: Decimal
    room: Decimal  # zoveel nettowinst kan er nog belastingvrij bij


def shares(ownership: Ownership) -> tuple[Decimal, Decimal]:
    """Deel van elke meer- of minderwaarde voor partner A en partner B (rn. 15)."""
    return {
        Ownership.COMMON: (Decimal("0.5"), Decimal("0.5")),
        Ownership.PARTNER_A: (Decimal(1), Decimal(0)),
        Ownership.PARTNER_B: (Decimal(0), Decimal(1)),
    }[ownership]


def assess(results: Iterable[Decimal], year: TaxYear = YEAR_2026) -> Assessment:
    results = list(results)
    gains = sum((r for r in results if r > 0), Decimal(0))
    losses = -sum((r for r in results if r < 0), Decimal(0))
    net = gains - losses
    exempt = min(max(net, Decimal(0)), year.exemption)
    taxable = max(net - year.exemption, Decimal(0))
    return Assessment(gains, losses, net, exempt, taxable, taxable * year.rate,
                      max(year.exemption - net, Decimal(0)))


def next_year_supplement(used: Decimal, year: TaxYear = YEAR_2026) -> Decimal:
    """Wat boven 1.000 euro gebruikt is, doet de extra vrijstelling volledig vervallen (rn. 96)."""
    return max(year.supplement - used, Decimal(0))

"""Taks op de beursverrichtingen (TOB, "beurstaks"): tarief en plafond.

Bron: https://financien.belgium.be/nl/experten_partners/investeerders/taks-op-beursverrichtingen
"""
import re
from decimal import Decimal

FUND = Decimal("0.0012")  # fondsen uit de EER, ook kapitaliserende die niet in België geregistreerd zijn
OTHER = Decimal("0.0035")  # aandelen, turbo's en al de rest
REGISTERED_FUND = Decimal("0.0132")  # kapitaliserende fondsen die wel in België geregistreerd zijn
CAPS = {FUND: Decimal(1300), OTHER: Decimal(1600), REGISTERED_FUND: Decimal(4000)}  # per verrichting
# Uitgevers die enkel fondsen hebben; DEGIRO laat "ETF" soms weg uit de naam.
FUND_NAME = re.compile(r"\b(ETF|UCITS|ISHARES|VANGUARD|SPDR|XTRACKERS|LYXOR|VANECK)\b", re.I)


def tob_amount(amount: Decimal, rate: Decimal) -> Decimal:
    """Taks op één verkoop of één aankoop, op het bedrag zonder makelaarskosten."""
    return min(amount * rate, CAPS.get(rate, amount)).quantize(Decimal("0.01"))

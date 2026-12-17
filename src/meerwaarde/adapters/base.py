"""Een adapter vertaalt één soort export naar `Account`-objecten.

Nieuw platform toevoegen: schrijf een module met `matches` en `read`, en zet die in `ADAPTERS`
(zie `__init__.py`). De rest van de toepassing hoeft er niets van te weten.
"""
import io
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

import pdfplumber

from ..models import Account, Trade

TOB_RATES = (Decimal("0.0012"), Decimal("0.0035"), Decimal("0.0132"))


@dataclass
class Upload:
    name: str
    content: bytes
    text: str  # eerste pagina van een pdf, of de eerste regels van een tekstbestand


class Adapter(Protocol):
    def matches(self, upload: Upload) -> bool: ...

    def read(self, upload: Upload) -> list[Account]: ...


class UnknownFile(ValueError):
    """Geen enkele adapter herkent het bestand."""


class NotNeeded(ValueError):
    """Herkend, maar dit rapport bevat niets extra's."""


def open_upload(name: str, content: bytes) -> Upload:
    if content[:5] == b"%PDF-":
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            text = " ".join((page.extract_text(x_tolerance=1.5) or "") for page in pdf.pages[:1])
    else:
        text = content[:4000].decode("utf-8-sig", errors="replace")
    return Upload(name, content, text)


def number(text: str) -> Decimal:
    """Nederlandse notatie: 1.234,56"""
    return Decimal(text.replace(".", "").replace(",", "."))


def nearest_tob(tax: Decimal, amount: Decimal) -> Decimal | None:
    if not amount or not tax:
        return None
    return min(TOB_RATES, key=lambda rate: abs(rate - tax / amount))


def suggested_holdings(trades: list[Trade]) -> dict[str, Decimal]:
    """Som van alle verrichtingen; klopt als het bestand vanaf de opening van de rekening loopt."""
    totals: dict[str, Decimal] = {}
    for trade in trades:
        totals[trade.instrument] = totals.get(trade.instrument, Decimal(0)) + trade.quantity
    return {key: total for key, total in totals.items() if total >= 0}

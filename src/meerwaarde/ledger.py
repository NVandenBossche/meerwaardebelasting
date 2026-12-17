"""Van transacties naar gerealiseerde meerwaarden en resterende loten, met FIFO per rekening."""
from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal
from math import prod

from .models import Account, Split, Trade

PHOTO_DATE = date(2025, 12, 31)  # "fotomoment", rn. 156
HISTORICAL_UNTIL = date(2030, 12, 31)  # rn. 167
DUST = Decimal("0.000001")


class LedgerError(ValueError):
    """De gegevens spreken elkaar tegen; de boodschap is voor de gebruiker bedoeld."""


@dataclass
class Reference:
    price: Decimal | None = None  # slotkoers op het fotomoment, in euro en in huidige stuks
    historical: Decimal | None = None  # gemiddelde aankoopprijs van vóór 2026, optioneel (rn. 168)
    splits: list[Split] = field(default_factory=list)


@dataclass
class Lot:
    quantity: Decimal
    cost: Decimal
    acquired: date | None  # None: al in bezit op het fotomoment
    historical: Decimal | None = None

    def gain_per_unit(self, price: Decimal, on: date) -> Decimal:
        gain = price - self.cost
        if self.historical is not None and gain > 0 and on <= HISTORICAL_UNTIL:
            return max(Decimal(0), price - max(self.cost, self.historical))
        return gain

    def locked_per_unit(self, price: Decimal) -> Decimal:
        """Winst die je later niet meer belast ziet als je nu verkoopt en aan `price` terugkoopt.

        Na de verkoop vervalt een hogere historische aankoopprijs. Lag die boven de koers, dan is dit negatief: je betaalt
        later dan meer. Verkoop je pas na 2030, dan telt de historische prijs sowieso niet meer en win je iets meer dan dit.
        """
        return price - max(self.cost, self.historical or self.cost)


@dataclass
class Sale:
    """Eén verkoop is één verrichting met één resultaat, ook over meerdere loten (rn. 145)."""

    account: str
    instrument: str
    date: date
    quantity: Decimal
    price: Decimal
    gain: Decimal
    parts: list[tuple[Lot, Decimal]]


@dataclass
class Ledger:
    opening: dict[str, Decimal]
    sales: list[Sale]
    lots: dict[str, list[Lot]]


def consume(lots: list[Lot], quantity: Decimal, price: Decimal, on: date):
    """Haal `quantity` stuks uit de oudste loten. Geeft (meerwaarde, gebruikte delen) terug."""
    gain, parts = Decimal(0), []
    while quantity > DUST and lots:
        lot = lots[0]
        taken = min(quantity, lot.quantity)
        gain += taken * lot.gain_per_unit(price, on)
        parts.append((lot, taken))
        lot.quantity -= taken
        quantity -= taken
        if lot.quantity <= DUST:
            lots.pop(0)
    if quantity > DUST:
        raise LedgerError("Er worden meer stuks verkocht dan er in bezit zijn.")
    return gain, parts


def split_ratio(since: date, splits: list[Split]) -> Decimal:
    """Zoveel huidige stukken werd één stuk van die dag."""
    return prod((split.ratio for split in splits if since < split.date), start=Decimal(1))


def _in_todays_units(trade: Trade, splits: list[Split]) -> Trade:
    ratio = split_ratio(trade.date, splits)
    return trade.model_copy(update={"quantity": trade.quantity * ratio, "price": trade.price / ratio})


def replay(account: Account, references: dict[str, Reference]) -> Ledger:
    opening, sales, remaining = {}, [], {}
    for key, instrument in account.instruments.items():
        reference = references.get(key) or Reference()
        trades = sorted(
            (_in_todays_units(t, reference.splits)
             for t in account.trades if t.instrument == key and t.date > PHOTO_DATE),
            key=lambda t: (t.date, t.at or time.min, t.quantity < 0),  # zonder uur: aankopen eerst
        )
        start = account.holdings.get(key, Decimal(0)) - sum((t.quantity for t in trades), Decimal(0))
        if abs(start) <= DUST:
            start = Decimal(0)
        if start < 0:
            raise LedgerError(
                f"{instrument.name} ({account.label}): met dit huidige aantal zou je eind 2025 "
                f"{start.normalize():f} stuks gehad hebben. Kijk het aantal of de export na.")
        if start > 0 and reference.price is None:
            raise LedgerError(
                f"{instrument.name} ({account.label}): de slotkoers van 31/12/2025 ontbreekt.")

        lots = [Lot(start, reference.price, None, reference.historical)] if start else []
        for trade in trades:
            if trade.quantity > 0:
                lots.append(Lot(trade.quantity, trade.price, trade.date))
                continue
            try:
                gain, parts = consume(lots, -trade.quantity, trade.price, trade.date)
            except LedgerError as error:
                raise LedgerError(f"{instrument.name} ({account.label}), {trade.date:%d/%m/%Y}: {error}")
            sales.append(Sale(account.id, key, trade.date, -trade.quantity, trade.price, gain, parts))
        opening[key], remaining[key] = start, lots
    sales.sort(key=lambda s: s.date)
    return Ledger(opening, sales, remaining)

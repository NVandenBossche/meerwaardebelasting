"""Koersen opzoeken bij Yahoo Finance. Enkel de ISIN, naam of beurscode gaat naar buiten.

Yahoo is geen officiële bron: de webpagina toont waar een koers vandaan komt en laat je hem aanpassen.
De koersen zijn al omgerekend naar het huidige aantal stuks, dus na eventuele splits.
"""
from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from statistics import median

import httpx
from pydantic import BaseModel, Field

from .ledger import PHOTO_DATE, split_ratio
from .models import Instrument, Split

BASE = "https://query1.finance.yahoo.com"
SUFFIX = {"xpar": ".PA", "xbru": ".BR", "xams": ".AS", "xetr": ".DE", "xmil": ".MI", "xlon": ".L",
          "xhkg": ".HK", "xnys": "", "xnas": "", "xlis": ".LS", "xmad": ".MC", "xswx": ".SW"}
EURO_LISTINGS = (".AS", ".DE", ".PA", ".BR", ".MI")
MAX_DEVIATION = Decimal("0.30")  # ten opzichte van de laatst bekende koers in je export


class KnownPrice(BaseModel):
    """Koers uit de export, in stukken van die dag."""

    price: Decimal
    date: date


class Quote(BaseModel):
    year_end: Decimal | None
    now: Decimal | None
    splits: list[Split] = Field(default_factory=list)
    source: str


def new_client() -> httpx.Client:
    return httpx.Client(timeout=15, headers={"User-Agent": "Mozilla/5.0"})


def lookup(instrument: Instrument, client: httpx.Client, expected: KnownPrice | None = None,
           early: KnownPrice | None = None) -> Quote | None:
    """`expected` is de laatst bekende koers uit de export, `early` die van een verrichting in januari 2026."""
    for symbol in _candidates(instrument, client):
        quote = _quote(symbol, client)
        if quote is None:
            continue
        if _deviates(quote.now, expected, quote.splits):
            continue
        if _deviates(quote.year_end, early, quote.splits):
            quote.year_end = None
        return quote
    return None


def _deviates(price: Decimal | None, known: KnownPrice | None, splits: list[Split]) -> bool:
    if not price or not known:
        return False
    reference = known.price / split_ratio(known.date, splits)
    return abs(price - reference) > reference * MAX_DEVIATION


def _candidates(instrument: Instrument, client: httpx.Client) -> Iterator[str]:
    ticker, _, exchange = (instrument.symbol or "").partition(":")
    suffix = SUFFIX.get(exchange)
    if suffix is not None:
        yield ticker + suffix
    data = _get(client, "/v1/finance/search", {"q": instrument.isin or instrument.name})
    found = [q["symbol"] for q in (data or {}).get("quotes", []) if "symbol" in q]
    if suffix is not None:  # het platform schrijft de beurscode soms anders, bv. VBIb voor VBI-B
        yield from sorted(found, key=lambda symbol: symbol[len(symbol.split(".")[0]):] != suffix)
        return
    in_euro = [symbol.split(".")[0] + ending for symbol in found[:1] if "." in symbol for ending in EURO_LISTINGS]
    yield from dict.fromkeys([s for s in in_euro if s in found] + in_euro + found)


def _quote(symbol: str, client: httpx.Client) -> Quote | None:
    chart = _chart(symbol, client)
    if chart is None:
        return None
    currency, year_end, now, splits = chart
    if currency == "GBp":  # Londen noteert aandelen in pence
        currency, year_end, now = "GBP", year_end and year_end / 100, now and now / 100
    if currency != "EUR":
        rate = _chart(f"{currency}EUR=X", client)
        if rate is None:
            return None
        year_end = year_end * rate[1] if year_end and rate[1] else None
        now = now * rate[2] if now and rate[2] else None
    return Quote(year_end=year_end, now=now, splits=splits, source=f"Yahoo Finance, {symbol}")


def _chart(symbol: str, client: httpx.Client):
    start = datetime(2025, 12, 15, tzinfo=UTC)
    data = _get(client, f"/v8/finance/chart/{symbol}", {
        "period1": int(start.timestamp()), "period2": int(datetime.now(UTC).timestamp()) + 86400,
        "interval": "1d", "events": "split"})
    try:
        result = data["chart"]["result"][0]
        closes = [(_day(t), c) for t, c in zip(result["timestamp"], result["indicators"]["quote"][0]["close"]) if c]
    except (KeyError, IndexError, TypeError):
        return None
    before = [c for day, c in closes if day <= PHOTO_DATE]
    around = [c for day, c in closes if abs((day - PHOTO_DATE).days) <= 10]
    if before and abs(before[-1] - median(around)) > median(around) * 0.25:
        before = []  # foute dagkoers in de bron: liever geen koers dan een verkeerde
    now = result["meta"].get("regularMarketPrice")
    splits = [Split(date=_day(s["date"]), ratio=Decimal(str(s["numerator"])) / Decimal(str(s["denominator"])))
              for s in (result.get("events") or {}).get("splits", {}).values()]
    return (result["meta"].get("currency"), _decimal(before[-1]) if before else None, _decimal(now),
            sorted((s for s in splits if s.date > PHOTO_DATE and _is_real_split(s.ratio)), key=lambda s: s.date))


def _is_real_split(ratio: Decimal) -> bool:
    """Yahoo boekt ook afsplitsingen als split, met een verhouding als 1,086. Die verandert je aantal niet."""
    larger = max(ratio, 1 / ratio)
    return abs(larger * 2 - round(larger * 2)) < Decimal("0.0001")


def _day(timestamp: int) -> date:
    return datetime.fromtimestamp(timestamp, UTC).date()


def _decimal(value) -> Decimal | None:
    return None if value is None else Decimal(str(round(value, 6)))


def _get(client: httpx.Client, path: str, params: dict):
    try:
        response = client.get(BASE + path, params=params)
        return response.json() if response.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None

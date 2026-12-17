"""Rekenvoorbeelden uit circulaire 2026/C/74, letterlijk overgenomen (rn. = randnummer)."""
from datetime import date, time
from decimal import Decimal as D

import pytest

from meerwaarde.ledger import LedgerError, Reference, replay
from meerwaarde.models import Account, Instrument, Split, Trade

KEY = "IE00TEST0001"


def account(trades, holdings):
    return Account(
        id="test", platform="test", label="test",
        instruments={KEY: Instrument(key=KEY, name="Testfonds", isin=KEY, currency="EUR")},
        trades=[Trade(instrument=KEY, date=d, quantity=D(str(q)), price=D(str(p))) for d, q, p in trades],
        holdings={KEY: D(str(holdings))},
    )


def gains(acc, ref=None, hist=None, splits=()):
    reference = Reference(price=D(str(ref)) if ref is not None else None,
                          historical=D(str(hist)) if hist is not None else None,
                          splits=list(splits))
    return replay(acc, {KEY: reference})


@pytest.mark.parametrize("buys, sold, expected", [
    ([(100, 10), (150, 20), (200, 70)], 25, 1750),   # rn. 144, voorbeeld 1
    ([(100, 10), (210, 20), (220, 70)], 25, 850),    # rn. 144, voorbeeld 2
    ([(100, 10), (210, 20), (200, 70)], 100, 800),   # rn. 144, voorbeeld 3
])
def test_fifo_examples_from_circular(buys, sold, expected):
    days = [date(2026, 3, 1), date(2027, 3, 1), date(2028, 1, 5)]
    trades = [(d, q, p) for d, (p, q) in zip(days, buys)] + [(date(2028, 2, 1), -sold, 200)]
    result = gains(account(trades, 100 - sold))
    assert [s.gain for s in result.sales] == [expected]


def test_units_from_before_2026_use_year_end_value_and_go_first():
    # rn. 176, voorbeeld 4: 60 oude stukken (waarde 200), daarna 35 @180 en 5 @210
    trades = [(date(2026, 2, 1), 35, 180), (date(2027, 1, 5), 5, 210),
              (date(2029, 5, 1), -50, 190), (date(2030, 5, 1), -15, 210), (date(2031, 5, 1), -35, 205)]
    result = gains(account(trades, 0), ref=200)
    assert [s.gain for s in result.sales] == [-500, 250, 725]


def test_higher_historical_price_lowers_gain_but_never_creates_loss():
    # rn. 176, voorbeeld 3: waarde 200, gemiddelde aankoop 208
    trades = [(date(2029, 5, 1), -50, 190), (date(2030, 5, 1), -25, 210), (date(2031, 5, 1), -25, 205)]
    result = gains(account(trades, 0), ref=200, hist=208)
    assert [s.gain for s in result.sales] == [-500, 50, 125]


def test_historical_price_above_sale_price_gives_zero():
    # rn. 167, voorbeeld 1
    result = gains(account([(date(2029, 12, 7), -1, "13.5")], 0), ref=5, hist="14.5")
    assert result.sales[0].gain == 0


def test_opening_quantity_is_derived_from_todays_holdings():
    trades = [(date(2026, 1, 20), 10, 100), (date(2026, 5, 11), -60, 120)]
    result = gains(account(trades, 150), ref=90)
    assert result.opening[KEY] == 200
    assert sum(lot.quantity for lot in result.lots[KEY]) == 150


def test_trades_before_2026_are_not_counted_twice():
    trades = [(date(2025, 12, 5), 10, 100), (date(2026, 1, 20), 5, 100)]
    result = gains(account(trades, 15), ref=90)
    assert result.opening[KEY] == 10
    assert result.sales == []


def test_negative_opening_quantity_is_an_error():
    with pytest.raises(LedgerError, match="Testfonds"):
        gains(account([(date(2026, 1, 20), 10, 100)], 4))


def test_missing_reference_price_is_an_error():
    with pytest.raises(LedgerError, match="31/12/2025"):
        gains(account([], 4))


def test_split_converts_older_trades_to_todays_units():
    trades = [(date(2026, 1, 20), 2, 250), (date(2026, 3, 2), 10, 11)]
    result = gains(account(trades, 110), ref=10, splits=[Split(date=date(2026, 2, 23), ratio=D(25))])
    assert result.opening[KEY] == 50
    assert [(lot.quantity, lot.cost) for lot in result.lots[KEY]] == [(50, 10), (50, 10), (10, 11)]


def test_trades_on_one_day_follow_the_clock_and_not_the_order_in_the_file():
    # 9 u.: 10 aan 100; 10 u.: 10 aan 200; 11 u.: 10 verkocht aan 150. Het bestand begint met de nieuwste.
    acc = account([], 10)
    acc.trades = [Trade(instrument=KEY, date=date(2026, 5, 11), at=time(hour), quantity=D(q), price=D(p))
                  for hour, q, p in [(11, -10, 150), (10, 10, 200), (9, 10, 100)]]
    assert [s.gain for s in gains(acc).sales] == [500]

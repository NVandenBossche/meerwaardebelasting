"""Saxo België en Nederland. Alle gegevens zijn verzonnen."""
from datetime import date
from decimal import Decimal as D

import pytest

from fakes import saxo_pdf, saxo_portfolio_pdf
from meerwaarde.adapters import NotNeeded, read_file

WORLD = ("Voorbeeld Wereld\nUCITS ETF", "IE00TEST0001", "VBLD:xpar", "EUR", "02-nov-2026", "1.250,5", "1,0000",
         "8,0000", "12,0000", "*")
ID = "11111/2222222EUR"


def read(positions=(), transactions=(), branch="BE", **layout):
    [account] = read_file("rapport.pdf", saxo_pdf("Spaarpot", ID, positions, transactions, branch, **layout))
    return account


def buy(name, quantity, price, booked, costs="0", day="10-aug-2026", currency="EUR", fx="1,0000", product="ETF"):
    return (day, product, name, currency, f"Koop {quantity}\n@ {price}", quantity, price, fx, booked, costs)


def test_account_is_identified_by_number_and_branch():
    account = read([WORLD], branch="NL")
    assert (account.id, account.label, account.platform) == (ID, "Spaarpot", "Saxo NL")


def test_holdings_come_from_the_positions():
    account = read([WORLD])
    assert account.holdings_known
    assert account.holdings == {"IE00TEST0001": D("1250.5")}
    assert account.instruments["IE00TEST0001"].name == "Voorbeeld Wereld UCITS ETF"
    assert account.instruments["IE00TEST0001"].symbol == "VBLD:xpar"


def test_the_first_position_on_every_page_is_read():
    positions = [(f"Voorbeeld {n}", f"US00TEST000{n}", f"VB{n}:xnys", "EUR", "15-mrt-2022", "10", "1,0000", "10,00", "20,00")
                 for n in range(1, 6)]
    account = read(positions, per_page=2)
    assert list(account.holdings) == [f"US00TEST000{n}" for n in range(1, 6)]
    assert account.warnings == []


def test_a_total_that_does_not_match_the_positions_is_reported():
    [warning] = read([WORLD], total=3).warnings
    assert "€ 3" in warning and "€ 1" in warning


def test_report_price_is_kept_as_fallback_in_euro():
    dollar = ("Voorbeeld Inc.", "US00TEST0001", "VBI:xnys", "USD", "15-mrt-2022", "10", "0,9000", "100,00", "200,00")
    assert read([dollar]).last_prices == {"US00TEST0001": D(180)}


def test_trades_are_linked_to_the_isin_by_name():
    account = read([WORLD], [buy("Voorbeeld Wereld\nUCITS ETF", "10", "11,500", "-115,00")])
    [trade] = account.trades
    assert (trade.instrument, trade.date, trade.quantity, trade.price) == (
        "IE00TEST0001", date(2026, 8, 10), D(10), D("11.5"))


def test_sale_has_negative_quantity():
    sale = ("11-mei-2026", "ETF", "Voorbeeld Wereld\nUCITS ETF", "EUR", "Verkoop -1000\n@ 12,25 EUR", "-1.000",
            "12,250", "1,0000", "12.250,00", "-5,00")
    assert read([WORLD], [sale]).trades[0].quantity == -1000


def test_price_excludes_costs_but_uses_the_exact_booking():
    # 40 x 12,3455 = 493,82; het rapport toont de koers afgerond op 12,346
    account = read([WORLD], [buy("Voorbeeld Wereld\nUCITS ETF", "40", "12,346", "-495,32", "-1,50")])
    assert account.trades[0].price == D("493.82") / 40


def test_foreign_currency_is_converted_at_the_rate_of_the_trade():
    dollar = ("Voorbeeld Inc.", "US00TEST0001", "VBI:xnys", "USD", "14-sep-2026", "4", "0,9100", "50,00", "55,00")
    account = read([dollar], [buy("Voorbeeld Inc.", "4", "50,000", "-182,60", "-2,60", "14-sep-2026", "USD",
                                  "0,9000", "Aandelen")])
    assert round(account.trades[0].price, 2) == D("45.00")


def test_expired_turbo_counts_as_a_sale_of_the_whole_position():
    name = "Voorbeeld Turbo\nLong 50 Saxo"
    expiry = ("20-okt-2026", "MiniFuture", name, "EUR", "Aflossing op\neindvervaldag", "-", "0,000", "-", "30,00", "0")
    account = read([WORLD], [expiry, buy(name, "100", "2,500", "-252,00", "-2,00", "05-okt-2026",
                                         product="MiniFuture")])
    last = min(account.trades, key=lambda t: t.quantity)
    assert (last.date, last.quantity, last.price) == (date(2026, 10, 20), D(-100), D("30.00") / 100)
    assert any("100 stuks" in w and "vóór 2026" in w for w in account.warnings)  # het rapport toont het aantal niet


@pytest.mark.parametrize("label", ["Stock split", "Aandelensplitsin\ng"])  # Saxo breekt lange woorden af
def test_split_is_reported_because_the_ratio_is_missing(label):
    split = ("23-feb-2026", "ETF", "Voorbeeld Wereld\nUCITS ETF", "EUR", label, "-", "0,000", "-", "0,00", "0")
    account = read([WORLD], [split])
    assert (account.split_dates, account.warnings) == ({"IE00TEST0001": date(2026, 2, 23)}, [])


def test_units_from_a_split_are_not_seen_as_received_units():
    # 10 gekocht, daarna 25 voor 1: de 240 extra stukken komen uit de splitsing en niet uit een afsplitsing
    name = "Voorbeeld Groei\nUCITS ETF"
    position = (name, "IE00TEST0003", "VBG:xpar", "EUR", "10-feb-2026", "250", "1,0000", "40,0000", "44,0000")
    split = ("23-feb-2026", "ETF", name, "EUR", "Stock split", "-", "0,000", "-", "0,00", "0")
    account = read([position], [split, buy(name, "10", "1.000,000", "-10.000,00", day="10-feb-2026")])
    assert [(t.quantity, t.price) for t in account.trades] == [(10, 1000)]
    assert account.warnings == []


def test_units_received_from_a_spin_off_are_not_seen_as_old_holdings():
    received = ("Dochter Inc.", "US00TEST0002", "DOC:xnas", "USD", "10-aug-2026", "3", "0,9000", "40,00", "30,00")
    account = read([received])
    [trade] = account.trades
    assert (trade.quantity, trade.price, trade.date) == (D(3), D(36), date(2026, 8, 10))
    assert any("Dochter Inc." in w for w in account.warnings)


def test_an_old_position_that_grew_this_year_is_not_seen_as_received_units():
    # Saxo geeft de hele positie dan de datum van de laatste aankoop, met een gemiddelde openingskoers
    share = ("Voorbeeld NV", "BE00TEST0001", "VBN:xbru", "EUR", "10-aug-2026", "100", "1,0000", "20,0000", "40,0000")
    account = read([share], [buy("Voorbeeld NV", "10", "38,000", "-380,00", product="Aandelen")])
    assert ([t.quantity for t in account.trades], account.warnings) == ([10], [])


def test_units_from_a_reinvested_dividend_are_reported():
    share = ("Voorbeeld NV", "BE00TEST0001", "VBN:xbru", "EUR", "10-aug-2026", "100", "1,0000", "20,0000", "40,0000")
    dividend = ("10-aug-2026", "Aandelen", "Voorbeeld NV", "EUR", "Herbeleggingsdi\nvidend", "-", "0,000", "1,0000", "2,00", "0")
    account = read([share], [dividend])
    assert account.trades == []
    [warning] = account.warnings
    assert "Voorbeeld NV" in warning and "dividend" in warning


def test_dividends_and_cash_are_ignored():
    rows = [("01-sep-2026", "ETF", "Voorbeeld Wereld\nUCITS ETF", "EUR", "Cashdividend", "-", "0,000", "1,0000", "5,00", "0"),
            ("01-sep-2026", "Kas", "", "EUR", "Service fee", "-", "0,000", "1,0000", "-10,00", "0")]
    account = read([WORLD], rows)
    assert (account.trades, account.warnings) == ([], [])


def test_portfolio_report_is_politely_refused():
    with pytest.raises(NotNeeded, match="Transactie- en saldorapport"):
        read_file("portefeuille.pdf", saxo_portfolio_pdf())


def test_trades_are_returned_oldest_first():
    # het rapport begint met de nieuwste verrichting en toont geen uur
    account = read([WORLD], [buy("Voorbeeld Wereld\nUCITS ETF", "10", "12,000", "-120,00"),
                             buy("Voorbeeld Wereld\nUCITS ETF", "10", "11,000", "-110,00")])
    assert [t.price for t in account.trades] == [11, 12]


@pytest.mark.parametrize("branch, costs, expected", [
    ("BE", "-3,20", D("0.0012")),  # 0,32% kosten op 1.000 euro: 1,32% beurstaks past daar niet in
    ("BE", "-15,20", None),  # kan 1,32% zijn, of een minimumkost op een klein order
    ("BE", "0,00", None),
    ("NL", "-3,20", None),  # zonder Belgische inhouding zegt de kost niets over de beurstaks
])
def test_stock_exchange_tax_of_a_fund_is_only_known_when_the_costs_prove_it(branch, costs, expected):
    account = read([WORLD], [buy("Voorbeeld Wereld\nUCITS ETF", "100", "10,000", "-1.000,00", costs)], branch)
    assert account.instruments["IE00TEST0001"].tob == expected


def test_the_cap_on_stock_tax_does_not_make_an_expensive_fund_look_cheap():
    # 500.000 euro aan 1,32% stopt bij 4.000 euro taks: 4.400 euro kosten bewijst dus geen laag tarief
    large = lambda costs: read([WORLD], [buy("Voorbeeld Wereld\nUCITS ETF", "50.000", "10,000", "-500.000,00", costs)])
    assert large("-4.400,00").instruments["IE00TEST0001"].tob is None
    assert large("-1.000,00").instruments["IE00TEST0001"].tob == D("0.0012")


def test_shares_always_pay_the_middle_rate():
    share = ("Voorbeeld Inc.", "US00TEST0001", "VBI:xnys", "EUR", "15-mrt-2026", "10", "1,0000", "100,00", "200,00")
    account = read([share], [buy("Voorbeeld Inc.", "10", "100,000", "-1.000,00", product="Aandelen")])
    assert account.instruments["US00TEST0001"].tob == D("0.0035")

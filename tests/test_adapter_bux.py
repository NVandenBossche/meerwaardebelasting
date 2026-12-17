"""BUX. Alle gegevens zijn verzonnen."""
from datetime import date, time
from decimal import Decimal as D

import pytest

from fakes import bux_csv
from meerwaarde.adapters import UnknownFile, read_file


def test_bux_trades_are_counted_once_and_without_costs():
    [account] = read_file("bux.csv", bux_csv([
        ("2026-01-02", "BUY", "IE00TEST0001", "Testfonds Wereld", "2.5", "100"),
        ("2026-05-11", "SELL", "IE00TEST0001", "Testfonds Wereld", "1", "120"),
    ]))
    assert account.platform == "BUX"
    assert [(t.date, t.quantity, t.price) for t in account.trades] == [
        (date(2026, 1, 2), D("2.5"), D(100)), (date(2026, 5, 11), D(-1), D(120))]


def test_bux_learns_the_stock_exchange_tax_from_the_file():
    [account] = read_file("bux.csv", bux_csv([
        ("2026-01-02", "BUY", "IE00TEST0001", "Testfonds Wereld", "10", "100")]))
    assert account.instruments["IE00TEST0001"].tob == D("0.0012")


def test_bux_asks_for_todays_holdings():
    [account] = read_file("bux.csv", bux_csv([
        ("2026-01-02", "BUY", "IE00TEST0001", "Testfonds Wereld", "10", "100")]))
    assert account.holdings_known is False
    assert account.holdings == {"IE00TEST0001": D(10)}  # voorstel op basis van het bestand


def test_unknown_file_gives_a_readable_error():
    with pytest.raises(UnknownFile, match="vakantie.csv"):
        read_file("vakantie.csv", b"a,b\n1,2\n")


def test_bux_partial_fills_of_one_order_are_one_trade():
    [account] = read_file("bux.csv", bux_csv([
        ("2026-05-11", "SELL", "IE00TEST0001", "Testfonds Wereld", "1", "120", "order-a - 1"),
        ("2026-05-11", "SELL", "IE00TEST0001", "Testfonds Wereld", "3", "124", "order-a - 2"),
        ("2026-05-11", "SELL", "IE00TEST0001", "Testfonds Wereld", "1", "120", "order-b - 1"),
    ]))
    assert [(t.quantity, t.price) for t in account.trades] == [(-4, 123), (-1, 120)]


def test_bux_keeps_the_time_of_the_first_fill():
    [account] = read_file("bux.csv", bux_csv([
        ("2026-05-11 15:30:02.500000", "BUY", "IE00TEST0001", "Testfonds Wereld", "1", "120", "order-a - 2"),
        ("2026-05-11 15:30:01.000000", "BUY", "IE00TEST0001", "Testfonds Wereld", "1", "120", "order-a - 1")]))
    assert [t.at for t in account.trades] == [time(15, 30, 1)]


def test_amounts_in_another_currency_and_unknown_entries_are_reported():
    text = bux_csv([("2026-03-02", "BUY", "US00TEST0001", "Voorbeeld Inc.", "2", "100")]).decode()
    [account] = read_file("bux.csv", text.replace(",EUR,", ",USD,").encode())
    assert any("USD" in w and "Voorbeeld Inc." in w for w in account.warnings)
    [account] = read_file("bux.csv", text.replace(",tax,Tob,", ",others,Iets Nieuws,").encode())
    assert any("Iets Nieuws" in w for w in account.warnings)

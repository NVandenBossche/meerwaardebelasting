"""DEGIRO. Alle gegevens zijn verzonnen."""
from datetime import date, time
from decimal import Decimal as D

from fakes import degiro_pdf
from meerwaarde.adapters import read_file


def test_degiro_pdf():
    [account] = read_file("Transactions.pdf", degiro_pdf([
        ("11-05-2026", "VOORBEELD WERELD ETF", "IE00TEST0001", -40, "120,5000"),
        ("20-01-2026", "VOORBEELD WERELD ETF", "IE00TEST0001", 1200, "1.050,2500"),
    ]))
    assert account.platform == "DEGIRO"
    assert account.instruments["IE00TEST0001"].symbol == "XET"
    assert "VOORBEELD WERELD ETF" in account.instruments["IE00TEST0001"].name
    assert [(t.date, t.quantity, t.price) for t in account.trades] == [
        (date(2026, 1, 20), D(1200), D("1050.25")), (date(2026, 5, 11), D(-40), D("120.5"))]


def test_degiro_keeps_the_time_of_each_trade():
    [account] = read_file("Transactions.pdf", degiro_pdf([
        ("11-05-2026", "VOORBEELD WERELD ETF", "IE00TEST0001", 10, "200,0000", "10:05"),
        ("11-05-2026", "VOORBEELD WERELD ETF", "IE00TEST0001", 10, "100,0000", "09:00")]))
    assert [t.at for t in account.trades] == [time(9), time(10, 5)]

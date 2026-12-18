"""IBKR. Alle gegevens zijn verzonnen."""
from datetime import date, time
from decimal import Decimal as D

from fakes import ibkr_csv, ibkr_position, ibkr_trade
from meerwaarde.adapters import read_file


def test_ibkr_reads_eur_executions_without_costs():
    [account] = read_file("ibkr.csv", ibkr_csv([
        ibkr_trade("2026-01-02;093005", "BUY", "10", "101.25"),
        ibkr_trade("2026-05-11;153000", "SELL", "4", "120.5"),
    ]))
    assert (account.id, account.platform, account.label) == ("U0000001", "IBKR", "Interactive Brokers")
    instrument = account.instruments["IE00TEST0001"]
    assert (instrument.isin, instrument.name, instrument.currency) == ("IE00TEST0001", "TESTFONDS WERELD", "EUR")
    assert [(t.instrument, t.date, t.at, t.quantity, t.price) for t in account.trades] == [
        ("IE00TEST0001", date(2026, 1, 2), time(9, 30, 5), D(10), D("101.25")),
        ("IE00TEST0001", date(2026, 5, 11), time(15, 30), D(-4), D("120.5"))]


def test_ibkr_extra_sections_change_nothing():
    trades = [ibkr_trade("2026-01-02", "BUY", "5", "100")]
    positions = [ibkr_position("5")]
    assert (read_file("ibkr.csv", ibkr_csv(trades, positions, extra_sections=True))
            == read_file("ibkr.csv", ibkr_csv(trades, positions)))

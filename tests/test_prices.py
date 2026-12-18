from datetime import UTC, date, datetime
from decimal import Decimal as D

import httpx

from meerwaarde.models import Instrument
from meerwaarde.prices import KnownPrice, lookup


def stamp(day):
    return int(datetime.fromisoformat(day).replace(hour=9, tzinfo=UTC).timestamp())


def chart(currency, closes, now, splits=None):
    result = {"meta": {"currency": currency, "regularMarketPrice": now},
              "timestamp": [stamp(d) for d in closes],
              "indicators": {"quote": [{"close": list(closes.values())}]}}
    if splits:
        result["events"] = {"splits": {str(i): {"date": stamp(d), "numerator": n, "denominator": 1.0}
                                       for i, (d, n) in enumerate(splits.items())}}
    return {"chart": {"result": [result]}}


def client(charts, search=None):
    """Een nagebootste koersbron: enkel het netwerk is vervangen, niet de logica."""
    def handle(request):
        if "/search" in request.url.path:
            return httpx.Response(200, json={"quotes": [{"symbol": s} for s in (search or {}).get(
                request.url.params["q"], [])]})
        symbol = request.url.path.rsplit("/", 1)[1]
        return httpx.Response(200, json=charts[symbol]) if symbol in charts else httpx.Response(404, json={})
    return httpx.Client(transport=httpx.MockTransport(handle))


def known(price, day="2026-11-02"):
    return KnownPrice(price=D(str(price)), date=date.fromisoformat(day))


YEAR_END = {"2025-12-30": 9.98, "2025-12-31": 9.96, "2026-01-02": 9.95}


def test_uses_the_last_close_of_2025_and_the_exchange_of_the_platform():
    quote = lookup(Instrument(key="X", name="Fonds", symbol="VBLD:xpar"), client({"VBLD.PA": chart("EUR", YEAR_END, 11.1)}))
    assert (quote.year_end, quote.now, quote.source) == (D("9.96"), D("11.1"), "Yahoo Finance, VBLD.PA")


def test_exchange_closed_on_31_december_uses_the_day_before():
    quote = lookup(Instrument(key="X", name="Fonds", symbol="VBLD:xetr"),
                   client({"VBLD.DE": chart("EUR", {"2025-12-30": 9.98, "2026-01-02": 9.95}, 11.1)}))
    assert quote.year_end == D("9.98")


def test_splits_since_2026_are_returned():
    quote = lookup(Instrument(key="X", name="Fonds", symbol="VBLD:xpar"),
                   client({"VBLD.PA": chart("EUR", YEAR_END, 11.1, {"2026-02-23": 25.0})}))
    assert [(s.date, s.ratio) for s in quote.splits] == [(date(2026, 2, 23), 25)]


def test_a_trade_before_a_split_is_compared_in_todays_units():
    # gekocht aan 1.005, daarna 25 voor 1: dat is 40,20 per huidig stuk
    source = client({"VBLD.PA": chart("EUR", {"2025-12-31": 40.0, "2026-01-02": 40.1}, 44.0, {"2026-02-23": 25.0})})
    bought = known(1005, "2026-01-10")
    quote = lookup(Instrument(key="X", name="Fonds", symbol="VBLD:xpar"), source, expected=bought, early=bought)
    assert (quote.year_end, quote.now, len(quote.splits)) == (40, 44, 1)
    late = known(1005, "2026-02-23")  # op de dag van de splitsing zijn het al nieuwe stukken
    assert lookup(Instrument(key="X", name="Fonds", symbol="VBLD:xpar"), source, expected=late) is None


def test_foreign_currency_is_converted_with_the_rate_of_the_same_day():
    source = client({"VBI": chart("USD", {"2025-12-31": 100.0}, 200.0),
                     "USDEUR=X": chart("EUR", {"2025-12-31": 0.85}, 0.9)})
    quote = lookup(Instrument(key="X", name="Voorbeeld Inc.", symbol="VBI:xnys"), source)
    assert (quote.year_end, quote.now) == (D("85.0"), D("180.0"))


def test_british_price_in_pence_is_converted_to_pounds_first():
    source = client({"VBB.L": chart("GBp", {"2025-12-31": 100.0}, 120.0), "GBPEUR=X": chart("EUR", {"2025-12-31": 1.15}, 1.2),
                     "GBpEUR=X": chart("EUR", {"2025-12-31": 1.15}, 1.2)})  # Yahoo geeft voor pence de koers van het pond
    quote = lookup(Instrument(key="X", name="Voorbeeld plc", symbol="VBB:xlon"), source)
    assert (quote.year_end, quote.now) == (D("1.15"), D("1.44"))


def test_isin_search_prefers_a_listing_in_euro():
    source = client({"VBLD.L": chart("USD", {"2025-12-31": 130.0}, 140.0),
                     "VBLD.AS": chart("EUR", {"2025-12-31": 111.5}, 124.0)}, {"IE00TEST0001": ["VBLD.L"]})
    quote = lookup(Instrument(key="X", isin="IE00TEST0001", name="Fonds"), source, expected=known(124))
    assert (quote.year_end, quote.source) == (D("111.5"), "Yahoo Finance, VBLD.AS")


def test_a_symbol_the_source_does_not_know_is_searched_by_isin():
    # sommige platformen schrijven een beurscode anders, bv. VBIb in plaats van VBI-B
    source = client({"VBI-B": chart("EUR", YEAR_END, 11.1), "VBI.SG": chart("EUR", {"2026-01-02": 9.0}, 11.0)},
                    {"US00TEST0001": ["VBI.SG", "VBI-B"]})
    quote = lookup(Instrument(key="X", isin="US00TEST0001", name="Voorbeeld Inc. B", symbol="VBIb:xnys"), source)
    assert (quote.year_end, quote.source) == (D("9.96"), "Yahoo Finance, VBI-B")  # zelfde beurs eerst


def test_price_far_from_the_last_trade_is_rejected():
    # dezelfde beurscode kan op een andere beurs een heel ander effect zijn
    source = client({"VBLD.L": chart("USD", {"2025-12-31": 1.0}, 1.0),
                     "VBLD.AS": chart("EUR", {"2025-12-31": 5.0}, 5.0)}, {"IE00TEST0001": ["VBLD.L"]})
    assert lookup(Instrument(key="X", isin="IE00TEST0001", name="Fonds"), source, expected=known(124)) is None


def test_no_network_gives_no_price_instead_of_a_crash():
    def broken(request):
        raise httpx.ConnectError("geen internet")
    assert lookup(Instrument(key="X", name="Fonds", symbol="VBLD:xpar"),
                  httpx.Client(transport=httpx.MockTransport(broken))) is None


def test_implausible_year_end_close_is_left_blank():
    # kwam echt voor: één foute dagkoers in de bron
    closes = {"2025-12-29": 56.0, "2025-12-30": 56.5, "2025-12-31": 18.8, "2026-01-02": 56.8, "2026-01-05": 57.0}
    quote = lookup(Instrument(key="X", name="Fonds", symbol="VBLD:xams"), client({"VBLD.AS": chart("EUR", closes, 35.2)}))
    assert (quote.year_end, quote.now) == (None, D("35.2"))


def test_spin_off_recorded_as_odd_split_is_ignored():
    source = client({"VBI": chart("EUR", YEAR_END, 11.1, {"2026-10-05": 1.086, "2026-11-02": 1.5})})
    quote = lookup(Instrument(key="X", name="Voorbeeld", symbol="VBI:xnys"), source)
    assert [s.ratio for s in quote.splits] == [D("1.5")]


def test_year_end_close_far_from_your_first_trade_of_january_is_left_blank():
    # kwam echt voor: alle koersen rond de jaarwisseling waren fout in de bron
    source = client({"VBLD.AS": chart("EUR", {"2025-12-30": 18.7, "2025-12-31": 18.8, "2026-01-02": 18.9}, 35.2)})
    quote = lookup(Instrument(key="X", name="Zilver", symbol="VBLD:xams"), source, early=known("56.8"))
    assert (quote.year_end, quote.now) == (None, D("35.2"))

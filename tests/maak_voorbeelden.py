"""Schrijft verzonnen exports naar voorbeelden/, om de toepassing mee uit te proberen.

De fondsen bestaan echt (zodat koersen opzoeken werkt); aantallen, prijzen en rekeningen zijn verzonnen.
Gebruik: uv run python tests/maak_voorbeelden.py
"""
from pathlib import Path

from fakes import bux_csv, degiro_pdf, saxo_pdf

WORLD = ("Vanguard FTSE All-World\nUCITS ETF", "IE00BK5BQT80", "VWCE:xetr", "EUR")
FOLDER = Path(__file__).parent.parent / "voorbeelden"


def examples() -> dict[str, bytes]:
    return {
        "voorbeeld-saxo-belgie.pdf": saxo_pdf("Spaarpot", "11111/2222222EUR", [
            (*WORLD, "02-nov-2026", "900", "1,0000", "120,0000", "155,0000", "*")], [
            ("02-nov-2026", "ETF", WORLD[0], "EUR", "Koop 20\n@ 152,00 EUR", "20", "152,000", "1,0000", "-3.045,65", "-5,65"),
            ("15-jun-2026", "ETF", WORLD[0], "EUR", "Verkoop -100\n@ 150,00 EUR", "-100", "150,000", "1,0000", "14.980,00", "-20,00"),
            ("12-mei-2026", "MiniFuture", "Voorbeeldbedrijf\nTurbo Long 50", "EUR", "Aflossing op\neindvervaldag", "-", "0,000", "-", "20,00", "0"),
            ("04-mrt-2026", "MiniFuture", "Voorbeeldbedrijf\nTurbo Long 50", "EUR", "Koop 100\n@ 3,00 EUR", "100", "3,000", "1,0000", "-303,05", "-3,05")]),
        "voorbeeld-degiro.pdf": degiro_pdf([
            ("10-08-2026", "ISHARES CORE S&P 500", "IE00B5BMR087", 5, "640,0000"),
            ("11-05-2026", "ISHARES CORE S&P 500", "IE00B5BMR087", -8, "620,0000")]),
        "voorbeeld-bux.csv": bux_csv([
            ("2026-01-05", "BUY", "IE00B4ND3602", "iShares Physical Gold", "3.5", "72"),
            ("2026-04-07", "BUY", "IE00BK5BQT80", "Vanguard FTSE All-World", "2.25", "144"),
            ("2026-09-07", "SELL", "IE00BK5BQT80", "Vanguard FTSE All-World", "1", "151")]),
    }


def main() -> None:
    FOLDER.mkdir(exist_ok=True)
    for name, content in examples().items():
        (FOLDER / name).write_bytes(content)
        print(f"voorbeelden/{name}")


if __name__ == "__main__":
    main()

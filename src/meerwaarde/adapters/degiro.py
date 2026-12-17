"""DEGIRO: het pdf-overzicht "Transacties". Het bevat geen posities, enkel verrichtingen."""
import io
import re
from datetime import datetime

import pdfplumber

from ..models import Account, Instrument, Trade
from .base import Upload, number, suggested_holdings

AMOUNT = r"-?[\d.]+(?:,\d+)?"
ROW = re.compile(
    rf"^(?P<moment>\d\d-\d\d-\d{{4}} \d\d:\d\d) (?P<name>.+?) (?P<isin>[A-Z]{{2}}[A-Z0-9]{{9}}\d) "
    rf"(?P<exchange>\S+) \S+ (?P<quantity>{AMOUNT}) (?P<price>{AMOUNT}) (?P<currency>[A-Z]{{3}}) "
    rf"{AMOUNT} [A-Z]{{3}} (?P<euro>{AMOUNT}) ")


def matches(upload: Upload) -> bool:
    return "DEGIRO" in upload.text and "Transacties van" in upload.text


def read(upload: Upload) -> list[Account]:
    account = Account(id="DEGIRO", platform="DEGIRO", label="DEGIRO")
    with pdfplumber.open(io.BytesIO(upload.content)) as pdf:
        lines = [line for page in pdf.pages for line in page.extract_text(x_tolerance=1.5).splitlines()]
    for line in lines:
        if not (row := ROW.match(line + " ")):
            if re.match(r"^\d\d-\d\d-\d{4} \d\d:\d\d ", line):
                account.warnings.append(f"Deze regel kon niet gelezen worden: {line}")
            continue
        key, quantity = row["isin"], number(row["quantity"])
        price = number(row["price"])
        if row["currency"] != "EUR":
            price = abs(number(row["euro"]) / quantity)
        account.instruments.setdefault(key, Instrument(
            key=key, isin=key, name=row["name"], symbol=row["exchange"]))
        moment = datetime.strptime(row["moment"], "%d-%m-%Y %H:%M")
        account.trades.append(Trade(
            instrument=key, date=moment.date(), at=moment.time(),
            quantity=quantity, price=price))
    account.trades.reverse()  # het overzicht begint met de nieuwste verrichting; het uur toont geen seconden
    account.holdings = suggested_holdings(account.trades)
    return [account]

"""BUX: "transaction history" als csv. Het bestand bevat geen posities, enkel verrichtingen."""
import csv
import io
from collections import defaultdict
from datetime import date
from decimal import Decimal

from ..models import Account, Instrument, Trade
from .base import Upload, nearest_tob, suggested_holdings

SIDES = {"ASSET_TRADE_BUY": 1, "ASSET_TRADE_SELL": -1}
KNOWN = {"trades", "tax", "fees", "interest", "others", "deposits", "withdrawals", "dividends"}


def matches(upload: Upload) -> bool:
    return "Transaction Time (CET)" in upload.text and "Transfer Type" in upload.text


def read(upload: Upload) -> list[Account]:
    account = Account(id="BUX", platform="BUX", label="BUX")
    traded, taxed = defaultdict(Decimal), defaultdict(Decimal)
    for row in csv.DictReader(io.StringIO(upload.content.decode("utf-8-sig"))):
        key = row["Asset Id"]
        amount = abs(Decimal(row["Transaction Amount"] or 0))
        if row["Transaction Type"] == "Tob":
            taxed[key] += amount
        elif side := SIDES.get(row["Transfer Type"]):
            quantity = abs(Decimal(row["Asset Quantity"]))
            account.instruments.setdefault(key, Instrument(key=key, isin=key, name=row["Asset Name"]))
            account.trades.append(Trade(
                instrument=key, date=date.fromisoformat(row["Transaction Time (CET)"][:10]),
                quantity=side * quantity, price=amount / quantity))
            traded[key] += amount
        elif key and row["Transaction Category"] not in KNOWN:
            account.warnings.append(
                f"Onbekende verrichting '{row['Transaction Type']}' voor {row['Asset Name']}: kijk die zelf na.")
    for key, instrument in account.instruments.items():
        instrument.tob = nearest_tob(taxed[key], traded[key])
    account.holdings = suggested_holdings(account.trades)
    return [account]

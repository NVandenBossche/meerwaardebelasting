"""BUX: "transaction history" als csv. Het bestand bevat geen posities, enkel verrichtingen."""
import csv
import io
from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from ..models import Account, Instrument, Trade
from .base import Upload, nearest_tob, suggested_holdings

SIDES = {"ASSET_TRADE_BUY": 1, "ASSET_TRADE_SELL": -1}
KNOWN = {"trades", "tax", "fees", "dividends"}  # van verrichtingen die bij een effect horen


def matches(upload: Upload) -> bool:
    return "Transaction Time (CET)" in upload.text and "Transfer Type" in upload.text


def read(upload: Upload) -> list[Account]:
    account = Account(id="BUX", platform="BUX", label="BUX")
    orders: dict[tuple[str, str, int], list] = {}
    traded, taxed, foreign = defaultdict(Decimal), defaultdict(Decimal), {}
    for row in csv.DictReader(io.StringIO(upload.content.decode("utf-8-sig"))):
        key = row["Asset Id"]
        amount = abs(Decimal(row["Transaction Amount"] or 0))
        if row["Transaction Type"] == "Tob":
            taxed[key] += amount
        elif side := SIDES.get(row["Transfer Type"]):
            quantity = abs(Decimal(row["Asset Quantity"]))
            account.instruments.setdefault(key, Instrument(key=key, isin=key, name=row["Asset Name"]))
            # "Order Partial Id: <order> - 2": deeluitvoeringen van één order zijn samen één verrichting
            order = row["Transaction Description"].rpartition(" - ")[0] or f"rij {len(orders)}"
            moment = datetime.fromisoformat(row["Transaction Time (CET)"])
            fill = orders.setdefault((order, key, side), [moment, Decimal(0), Decimal(0)])
            fill[0] = min(fill[0], moment)
            fill[1] += quantity
            fill[2] += amount
            traded[key] += amount
            if (currency := row["Transaction Currency"]) != "EUR":
                foreign[row["Asset Name"]] = currency
        elif key and row["Transaction Category"] not in KNOWN:
            account.warnings.append(
                f"Onbekende verrichting '{row['Transaction Type']}' voor {row['Asset Name']}: kijk die zelf na.")
    account.warnings += [f"{name}: de bedragen staan in {currency}, maar ik lees ze als euro. Reken dit effect zelf na."
                         for name, currency in foreign.items()]
    account.trades = [Trade(instrument=key, date=moment.date(), at=moment.time(), quantity=side * quantity,
                            price=amount / quantity)
                      for (_, key, side), (moment, quantity, amount) in orders.items()]
    for key, instrument in account.instruments.items():
        instrument.tob = nearest_tob(taxed[key], traded[key])
    account.holdings = suggested_holdings(account.trades)
    return [account]

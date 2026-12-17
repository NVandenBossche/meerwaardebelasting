"""Maakt verzonnen exports die er technisch uitzien als de echte. Bevat geen echte gegevens."""
import csv
import io

from reportlab.pdfgen.canvas import Canvas

BUX_COLUMNS = ["Transaction Time (CET)", "Transaction Category", "Transaction Type", "Transfer Type",
               "Transaction Amount", "Transaction Currency", "Cash Balance Amount", "Asset Id", "Asset Name",
               "Asset Quantity", "Asset Price", "Asset Currency", "Currency Pair", "Exchange Rate",
               "Profit And Loss Amount", "Profit And Loss Currency", "Dividend Currency",
               "Dividend Gross Amount", "Dividend Net Amount", "Dividend Tax Amount", "Transaction Description"]


def bux_csv(trades, tob="0.0012") -> bytes:
    out = io.StringIO()
    writer = csv.DictWriter(out, BUX_COLUMNS)
    writer.writeheader()
    writer.writerow({"Transaction Time (CET)": "2026-01-01 10:00:00.000000", "Transaction Category": "deposits",
                     "Transaction Type": "Sepa Deposit", "Transfer Type": "CASH_CREDIT",
                     "Transaction Amount": "1000.0", "Transaction Currency": "EUR"})
    for day, side, isin, name, quantity, price in trades:
        amount = float(quantity) * float(price)
        cash = -amount if side == "BUY" else amount
        base = {"Transaction Time (CET)": f"{day} 10:00:00.000000", "Transaction Currency": "EUR",
                "Asset Id": isin, "Asset Name": name}
        trade = {"Transaction Category": "trades", "Asset Quantity": quantity, "Asset Price": price,
                 "Asset Currency": "EUR", "Transaction Type": "Buy Trade" if side == "BUY" else "Sell Trade"}
        writer.writerow({**base, **trade, "Transaction Amount": cash,
                         "Transfer Type": "CASH_DEBIT" if side == "BUY" else "CASH_CREDIT"})
        writer.writerow({**base, "Transaction Category": "tax", "Transaction Type": "Tob",
                         "Transfer Type": "CASH_DEBIT", "Transaction Amount": -round(amount * float(tob), 2)})
        writer.writerow({**base, **trade, "Transaction Amount": -cash, "Transfer Type": f"ASSET_TRADE_{side}"})
    return out.getvalue().encode()


def _canvas(size):
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=size)
    canvas.setTitle("VOORBEELD - verzonnen gegevens")
    return buffer, canvas


def _text(canvas, height, x, top, text, size=6):
    canvas.setFont("Helvetica", size)
    canvas.drawString(x, height - top - size, str(text))


def degiro_pdf(trades) -> bytes:
    width, height = 802, 565
    buffer, canvas = _canvas((width, height))
    _text(canvas, height, 20, 40, "VOORBEELD - verzonnen gegevens", 9)
    _text(canvas, height, 20, 60, "Transacties van 01-01-2026 t/m 16-12-2026", 9)
    top = 110
    columns = [20, 60, 85, 200, 260, 290, 340, 380, 440, 500, 550, 590, 640]
    for x, title in zip(columns, ["Datum", "Tijd", "Product", "ISIN", "Beurs", "Plaats", "Aantal", "Koers",
                                  "Lokale waarde", "Waarde EUR", "Wisselkoers", "Kosten", "Totaal EUR"]):
        _text(canvas, height, x, 90, title)
    for day, name, isin, quantity, price in trades:
        cells = [day, "12:55", name, isin, "XET", "XETA", quantity, f"{price} EUR", "1,00 EUR", "1,00",
                 "0,0000", "-3,00", "1,00"]
        for x, cell in zip(columns, cells):
            _text(canvas, height, x, top, cell)
        _text(canvas, height, 85, top + 8, "UCITS ETF (ACC)")
        top += 22
    _text(canvas, height, 20, 520, "flatexDEGIRO Bank Dutch Branch, handelend onder de naam DEGIRO")
    canvas.save()
    return buffer.getvalue()

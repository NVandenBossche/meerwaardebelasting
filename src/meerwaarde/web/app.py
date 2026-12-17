"""Kleine lokale webserver. Bewaart niets: de pagina stuurt bij elke berekening alle gegevens mee."""
import threading
import webbrowser
from decimal import Decimal
from pathlib import Path

import uvicorn
from fastapi import FastAPI, UploadFile
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..adapters import NotNeeded, UnknownFile, read_file
from ..advice import DEFAULT_FEES, Request, advise
from ..models import Instrument
from ..prices import Quote, lookup, new_client

STATIC = Path(__file__).parent / "static"
PORT = 8026


class PriceRequest(BaseModel):
    instruments: list[Instrument]
    expected: dict[str, Decimal] = Field(default_factory=dict)  # laatst bekende koers, om missers te herkennen
    early: dict[str, Decimal] = Field(default_factory=dict)  # koers van een verrichting in januari 2026


def create_app() -> FastAPI:
    app = FastAPI(title="Meerwaardebelasting", docs_url=None, redoc_url=None, openapi_url=None)
    # Zo kan een website in je browser deze server niet via een eigen domeinnaam bereiken.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.post("/api/bestanden")
    def files(files: list[UploadFile]) -> dict:
        accounts, messages = [], []
        for file in files:
            name = file.filename or "bestand"
            try:
                accounts += [account.model_dump(mode="json") for account in read_file(name, file.file.read())]
            except NotNeeded as info:
                messages.append({"level": "info", "text": str(info)})
            except UnknownFile as error:
                messages.append({"level": "fout", "text": str(error)})
            except Exception:  # een beschadigd of gewijzigd formaat mag de rest niet tegenhouden
                messages.append({"level": "fout", "text": f"{name}: dit bestand kon niet gelezen worden. "
                                                          "Maak de export opnieuw en probeer nog eens."})
        return {"accounts": accounts, "messages": messages,
                "fees": {platform: [str(v) for v in fees] for platform, fees in DEFAULT_FEES.items()}}

    @app.post("/api/koersen")
    def prices(request: PriceRequest) -> dict[str, Quote]:
        with new_client() as http:
            found = {i.key: lookup(i, http, request.expected.get(i.key), request.early.get(i.key)) for i in request.instruments}
        return {key: quote for key, quote in found.items() if quote}

    @app.post("/api/berekening")
    def advice(request: Request) -> dict:
        return advise(request)

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def main() -> None:
    url = f"http://127.0.0.1:{PORT}"
    print(f"Open {url} in je browser. Stoppen: Ctrl+C.")
    threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(create_app(), host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()

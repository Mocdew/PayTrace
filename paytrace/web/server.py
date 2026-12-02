"""FastAPI app: JSON API + the static pages.

Run:  .venv/bin/python scripts/serve.py   then open http://127.0.0.1:8000
"""
from __future__ import annotations

import json
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from paytrace import ask, db
from paytrace.agent import Investigator
from paytrace.cases import CaseStore, to_json
from paytrace.protect import Protector
from paytrace.web import trace as tr

STATIC = Path(__file__).parent / "static"
PAGES = {"/": "index.html", "/investigate": "investigate.html", "/protect": "protect.html", "/cases": "cases.html",
         "/history": "history.html"}

app = FastAPI(title="PayTrace", docs_url="/api/docs", redoc_url=None)


def _conn(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise HTTPException(503, "No data yet. Run scripts/build_world.py first.")
    # Read-only: the web app never changes the data.
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@lru_cache(maxsize=1)
def agent() -> Investigator:
    """Load the data and train the linking model once (about 2 seconds), on first use."""
    if not db.VISIBLE_DB.exists():
        raise HTTPException(503, "No data yet. Run scripts/build_world.py first.")
    return Investigator()


@lru_cache(maxsize=1)
def protector() -> Protector:
    return Protector(agent())


@lru_cache(maxsize=1)
def history() -> CaseStore:
    return CaseStore()


def _json(obj) -> Response:
    return Response(to_json(obj), media_type="application/json")


@app.get("/api/meta")
def get_meta() -> dict:
    with _conn(db.VISIBLE_DB) as conn:
        return {**tr.meta(conn), "claude": ask.claude_available()}


@app.get("/api/cases")
def get_cases() -> list[dict]:
    with _conn(db.VISIBLE_DB) as conn:
        truth = _conn(db.TRUTH_DB) if db.TRUTH_DB.exists() else None
        try:
            return tr.showcase(conn, truth)
        finally:
            if truth is not None:
                truth.close()


@app.get("/api/investigate")
def investigate(q: str = ""):
    """Run the agent. Returns a full report, a list of matching payments, or a message."""
    result = agent().investigate(q)
    if result["type"] == "report":
        result["case_id"] = history().save(q, result["report"])
    return _json(result)


@app.get("/api/history")
def list_history():
    return _json(history().list())


@app.get("/api/history/{case_id}")
def get_history(case_id: int):
    case = history().get(case_id)
    if not case:
        raise HTTPException(404, "No saved investigation with that number.")
    return _json(case)


class Turn(BaseModel):
    role: str
    content: str = Field(max_length=8000)


class Question(BaseModel):
    txn_id: str = Field(max_length=40)
    question: str = Field(min_length=1, max_length=1000)
    history: list[Turn] = Field(default_factory=list, max_length=20)


@app.post("/api/ask")
def ask_agent(q: Question):
    """Chat about one payment. Claude answers if an API key is set; otherwise the offline helper does."""
    txn_id = q.txn_id.strip().upper()
    if txn_id not in agent().store.ledger:
        raise HTTPException(404, f"No payment {q.txn_id} in your books.")
    return _json(ask.answer(agent().report(txn_id), q.question, [t.model_dump() for t in q.history]))


# ------------------------------------------------------------------ Stage 3: protect
def _checked(result: dict):
    if "error" in result:
        raise HTTPException(404, result["error"])
    return _json(result)


@app.get("/api/protect/watchlist")
def watchlist():
    return _json(protector().watchlist())


@app.get("/api/protect/demo")
def protect_demo() -> list[dict]:
    path = db.DATA_DIR / "protect_shortcuts.json"
    return json.loads(path.read_text()) if path.exists() else []


@app.get("/api/protect/suppliers")
def suppliers() -> list[dict]:
    s = agent().store
    return sorted((dict(id=c["id"], name=c["name"]) for c in s.counterparties.values() if c["kind"] == "supplier"),
                  key=lambda c: c["name"])


@app.get("/api/protect/bills")
def open_bills():
    return _json(protector().open_bills())


@app.get("/api/protect/bill/{bill_id}")
def check_bill(bill_id: str):
    return _checked(protector().check_bill(bill_id.strip().upper()))


class NewPayment(BaseModel):
    supplier_id: str
    amount: float = Field(gt=0)
    supplier_ref: Optional[str] = None
    bank: Optional[str] = None
    account: Optional[str] = None


@app.post("/api/protect/pay")
def check_payment(p: NewPayment):
    return _checked(protector().check_new_payment(p.supplier_id, p.amount, (p.supplier_ref or "").strip() or None,
                                                  p.bank, (p.account or "").strip() or None))


@app.get("/api/protect/receipts")
def receipts():
    return _json(protector().receipt_inbox())


@app.get("/api/protect/receipt/{receipt_id}")
def check_receipt_id(receipt_id: str):
    return _checked(protector().check_receipt_id(receipt_id.strip().upper()))


class Receipt(BaseModel):
    text: str = Field(max_length=5000)
    order: Optional[str] = None   # invoice or transaction ID the receipt is meant to pay


@app.post("/api/protect/receipt")
def check_receipt(r: Receipt):
    p = protector()
    inv = None
    q = (r.order or "").strip().upper().replace(" ", "")
    if q:
        if q.startswith("TXN") and q in p.s.ledger:
            inv = p.s.ledger[q]["invoice_id"]
        elif q.isdigit() and f"TXN{q}" in p.s.ledger:
            inv = p.s.ledger[f"TXN{q}"]["invoice_id"]
        else:
            q = q if q.startswith("INV-") else "INV-" + q.removeprefix("INV")
            inv = q if q in p.s.invoices else None
        if not inv:
            raise HTTPException(404, f"No order {r.order} in your books.")
    return _checked(p.check_receipt(r.text, invoice_id=inv))


@app.get("/api/protect/changes")
def changes():
    return _json(protector().change_inbox())


@app.get("/api/protect/change/{request_id}")
def check_change_id(request_id: str):
    return _checked(protector().check_change(request_id.strip().upper()))


class ChangeRequest(BaseModel):
    supplier_id: str
    from_email: str = Field(max_length=200)
    new_bank: str
    new_account: str = Field(max_length=40)
    account_name: Optional[str] = None
    body: str = Field(default="", max_length=8000)


@app.post("/api/protect/change")
def check_change(c: ChangeRequest):
    return _checked(protector().check_change_fields(c.supplier_id, c.from_email, c.body, c.new_bank,
                                                    c.new_account.strip(), account_name=c.account_name or ""))


def _page(name: str):
    return lambda: FileResponse(STATIC / name)


for route, file in PAGES.items():
    app.add_api_route(route, _page(file), include_in_schema=False)

app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.on_event("startup")
def warm_up() -> None:
    # Train the linking model before the first visitor arrives.
    if db.VISIBLE_DB.exists():
        protector().watchlist()


@app.middleware("http")
async def no_stale_pages(request, call_next):
    # Small local app: always revalidate, so edits to pages and styles show up on reload.
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-cache")
    return response

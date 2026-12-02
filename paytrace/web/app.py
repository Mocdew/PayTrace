"""PayTrace web app: a small JSON API plus a single-page front end."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from ..agent import Investigator
from ..cases import CaseStore, to_json

STATIC = Path(__file__).parent / "static"

app = FastAPI(title="PayTrace")


@app.middleware("http")
async def no_cache(request, call_next):
    """Always serve fresh files - this is a local demo, not a CDN."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


investigator = Investigator()
cases = CaseStore()


def json_response(obj) -> Response:
    return Response(to_json(obj), media_type="application/json")


@app.get("/api/meta")
def meta():
    s = investigator.store
    return json_response(dict(business=s.meta["business_name"], now=s.now, currency=s.currency,
                              shortcuts=s.demo_shortcuts, payments=len(s.ledger),
                              providers=["Harbor Bank", "Gatewise", "MoWallet"]))


@app.get("/api/investigate")
def investigate(q: str = ""):
    result = investigator.investigate(q)
    if result["type"] == "report":
        result["case_id"] = cases.save(q, result["report"])
    return json_response(result)


@app.get("/api/cases")
def list_cases():
    return json_response(cases.list())


@app.get("/api/cases/{case_id}")
def get_case(case_id: int):
    case = cases.get(case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    return json_response(case)


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")

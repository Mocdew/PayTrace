"""FastAPI app: JSON API + the static pages.

Run:  .venv/bin/python scripts/serve.py   then open http://127.0.0.1:8000
"""
from __future__ import annotations

import sqlite3
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from paytrace import db
from paytrace.agent import Investigator
from paytrace.cases import CaseStore, to_json
from paytrace.web import trace as tr

STATIC = Path(__file__).parent / "static"
PAGES = {"/": "index.html", "/investigate": "investigate.html", "/cases": "cases.html", "/history": "history.html"}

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
def history() -> CaseStore:
    return CaseStore()


def _json(obj) -> Response:
    return Response(to_json(obj), media_type="application/json")


@app.get("/api/meta")
def get_meta() -> dict:
    with _conn(db.VISIBLE_DB) as conn:
        return tr.meta(conn)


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


def _page(name: str):
    return lambda: FileResponse(STATIC / name)


for route, file in PAGES.items():
    app.add_api_route(route, _page(file), include_in_schema=False)

app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.on_event("startup")
def warm_up() -> None:
    # Train the linking model before the first visitor arrives.
    if db.VISIBLE_DB.exists():
        agent()


@app.middleware("http")
async def no_stale_pages(request, call_next):
    # Small local app: always revalidate, so edits to pages and styles show up on reload.
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-cache")
    return response

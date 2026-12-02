"""FastAPI app: JSON API + the static pages.

Run:  .venv/bin/python scripts/serve.py   then open http://127.0.0.1:8000
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from paytrace import db
from paytrace.web import trace as tr

STATIC = Path(__file__).parent / "static"
PAGES = {"/": "index.html", "/investigate": "investigate.html", "/cases": "cases.html"}

app = FastAPI(title="PayTrace", docs_url="/api/docs", redoc_url=None)


def _conn(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise HTTPException(503, "No data yet. Run scripts/build_world.py first.")
    # Read-only: the web app never changes the data.
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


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


@app.get("/api/trace/{txn_id}")
def get_trace(txn_id: str) -> dict:
    with _conn(db.VISIBLE_DB) as conn:
        result = tr.trace(conn, txn_id)
    if result is None:
        raise HTTPException(404, f"No payment called {tr.normalise_id(txn_id)} in your books.")
    return result


def _page(name: str):
    return lambda: FileResponse(STATIC / name)


for route, file in PAGES.items():
    app.add_api_route(route, _page(file), include_in_schema=False)

app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def no_stale_pages(request, call_next):
    # Small local app: always revalidate, so edits to pages and styles show up on reload.
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-cache")
    return response

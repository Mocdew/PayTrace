"""Case history: every investigation is saved so it can be reopened later."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime

from . import db

CASES_DB = db.DATA_DIR / "cases.db"


def _default(o):
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    raise TypeError(type(o))


def to_json(obj) -> str:
    return json.dumps(obj, default=_default)


class CaseStore:
    def __init__(self, path=CASES_DB):
        db.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("""CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY, opened_at TEXT, query TEXT, txn_id TEXT, headline TEXT, tone TEXT,
            location TEXT, amount REAL, direction TEXT, counterparty TEXT, report_json TEXT)""")
        self.conn.commit()

    def save(self, query: str, report: dict) -> int:
        cur = self.conn.execute(
            "INSERT INTO cases (opened_at, query, txn_id, headline, tone, location, amount, direction, counterparty,"
            " report_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), query, report["txn_id"], report["verdict"]["headline"],
             report["verdict"]["tone"], report["location"]["headline"], report["payment"]["amount"],
             report["payment"]["direction"], report["payment"]["counterparty"]["name"], to_json(report)))
        self.conn.commit()
        return cur.lastrowid

    def list(self, limit: int = 200) -> list[dict]:
        rows = self.conn.execute("SELECT id, opened_at, query, txn_id, headline, tone, location, amount, direction,"
                                 " counterparty FROM cases ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def get(self, case_id: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not r:
            return None
        out = dict(r)
        out["report"] = json.loads(out.pop("report_json"))
        return out

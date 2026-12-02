"""Small read-only helpers for the web pages: shop details and the demo-case list.

Finding a payment's records and judging them is the agent's job (paytrace/agent.py).
"""
from __future__ import annotations

import sqlite3


def meta(conn: sqlite3.Connection) -> dict:
    return {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}


def showcase(conn: sqlite3.Connection, truth: sqlite3.Connection | None) -> list[dict]:
    """The demo cases. Only each case's title and story come from the answer-key file, never its outcome."""
    if truth is None:
        return []
    cases = []
    for s in truth.execute("SELECT txn_id, title, story FROM truth_showcase ORDER BY txn_id"):
        led = conn.execute(
            "SELECT l.*, c.name AS counterparty_name, c.kind AS counterparty_kind FROM ledger_payments l "
            "JOIN counterparties c ON c.id = l.counterparty_id WHERE l.txn_id = ?", (s["txn_id"],)).fetchone()
        if led:
            cases.append({"title": s["title"], "story": s["story"], **dict(led)})
    return cases

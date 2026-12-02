"""In-memory view of everything the business can see (data/paytrace.db).

The agent only ever reads from this store - never from the answer key.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from . import db

TIME_FIELDS = {"created_at", "booked_at", "at", "issued_at", "due_at"}


def _parse(row) -> dict:
    out = dict(row)
    for k in TIME_FIELDS & out.keys():
        if out[k]:
            out[k] = datetime.fromisoformat(out[k])
    return out


class Store:
    def __init__(self, path: Path = db.VISIBLE_DB):
        if not path.exists():
            raise FileNotFoundError(f"{path} not found - run scripts/build_world.py first")
        conn = db.connect(path)
        rows = lambda table: [_parse(r) for r in conn.execute(f"SELECT * FROM {table}")]  # noqa: E731

        self.meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
        self.now: datetime = datetime.fromisoformat(self.meta["now"])
        self.currency = self.meta["currency"]

        self.counterparties = {r["id"]: r for r in rows("counterparties")}
        self.invoices = {r["id"]: r for r in rows("invoices")}
        self.ledger = {r["txn_id"]: r for r in rows("ledger_payments")}
        self.bank = {r["bank_ref"]: r for r in rows("bank_transactions")}
        self.charges = {r["charge_id"]: r for r in rows("gateway_charges")}
        self.payouts = {r["payout_id"]: r for r in rows("gateway_payouts")}
        self.wallet = {r["wallet_ref"]: r for r in rows("wallet_transactions")}

        self.events: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for e in rows("status_events"):
            self.events[(e["system"], e["system_ref"])].append(e)
        for evs in self.events.values():
            evs.sort(key=lambda e: e["at"])

        self.ledger_by_invoice: dict[str, list[dict]] = defaultdict(list)
        self.ledger_by_party: dict[str, list[dict]] = defaultdict(list)
        for r in self.ledger.values():
            self.ledger_by_invoice[r["invoice_id"]].append(r)
            self.ledger_by_party[r["counterparty_id"]].append(r)

        self.bank_by_related: dict[str, list[dict]] = defaultdict(list)
        self.bank_by_payout: dict[str, dict] = {}
        for b in self.bank.values():
            if b["related_ref"]:
                self.bank_by_related[b["related_ref"]].append(b)
            m = re.match(r"GATEWISE PAYOUT (po_\w+)", b["narration"] or "")
            if m:
                self.bank_by_payout[m.group(1)] = b
        self.charges_by_payout: dict[str, list[dict]] = defaultdict(list)
        for c in self.charges.values():
            if c["payout_id"]:
                self.charges_by_payout[c["payout_id"]].append(c)

        shortcuts = db.DATA_DIR / "demo_shortcuts.json"
        self.demo_shortcuts = json.loads(shortcuts.read_text()) if shortcuts.exists() else []

    def events_for(self, system: str, ref: str | None) -> list[dict]:
        return self.events.get((system, ref), []) if ref else []

    def party(self, txn: dict) -> dict:
        return self.counterparties[txn["counterparty_id"]]

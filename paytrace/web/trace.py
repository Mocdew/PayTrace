"""Look a payment up in the business's books and in every provider's records.

This is plain record-finding, not the agent: it reports what each system says and how each record was
matched (by reference, or a likely match by amount, party and date). Judging what it means is Stage 2.
Only the visible database is used here; the answer key is never read.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta

SYSTEMS = {
    "books": "Your books",
    "bank": "Harbor Bank",
    "gateway": "Gatewise",
    "wallet": "MoWallet",
}

TXN_RE = re.compile(r"^TXN\d+$")


def _rows(conn: sqlite3.Connection, sql: str, args=()) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def _window(created: str, before_days: float, after_days: float) -> tuple[str, str]:
    t = _dt(created)
    return (str(t - timedelta(days=before_days)), str(t + timedelta(days=after_days)))


def _first_word(name: str) -> str:
    words = [w for w in re.split(r"[^A-Za-z]+", name.upper()) if len(w) > 2]
    return words[0] if words else name.upper()


def meta(conn: sqlite3.Connection) -> dict:
    return {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}


def normalise_id(raw: str) -> str:
    s = raw.strip().upper().replace(" ", "")
    if s.isdigit():
        s = "TXN" + s
    return s


def trace(conn: sqlite3.Connection, raw_id: str) -> dict | None:
    txn_id = normalise_id(raw_id)
    if not TXN_RE.match(txn_id):
        return None
    led = conn.execute("SELECT * FROM ledger_payments WHERE txn_id = ?", (txn_id,)).fetchone()
    if led is None:
        return None
    led = dict(led)
    cp = dict(conn.execute("SELECT * FROM counterparties WHERE id = ?", (led["counterparty_id"],)).fetchone())
    inv = None
    if led["invoice_id"]:
        r = conn.execute("SELECT * FROM invoices WHERE id = ?", (led["invoice_id"],)).fetchone()
        inv = dict(r) if r else None

    bank = _find_bank(conn, led, cp)
    gateway, payouts = _find_gateway(conn, led, cp)
    wallet = _find_wallet(conn, led, cp)

    # A gateway payout lands in the bank as one batched credit.
    for po in payouts:
        for r in _rows(conn, "SELECT * FROM bank_transactions WHERE kind = 'payout_in' AND narration LIKE ?",
                       (f"%{po['payout_id']}%",)):
            r["match"] = "linked"
            r["match_note"] = f"Gatewise payout {po['payout_id']} paid into the bank"
            bank.append(r)

    # Returns and recalls point back at the original transfer.
    refs = [b["bank_ref"] for b in bank]
    for ref in refs:
        for r in _rows(conn, "SELECT * FROM bank_transactions WHERE related_ref = ?", (ref,)):
            if r["bank_ref"] not in refs:
                r["match"] = "linked"
                r["match_note"] = f"Points back at {ref}"
                bank.append(r)

    timeline = [{
        "at": led["created_at"], "system": "books", "ref": led["txn_id"], "stage": "recorded",
        "code": None, "message": f"Recorded by {led['created_by']}",
    }]
    for system, recs, key in (("bank", bank, "bank_ref"), ("gateway", gateway, "charge_id"),
                              ("gateway", payouts, "payout_id"), ("wallet", wallet, "wallet_ref")):
        for rec in recs:
            kind = rec.get("kind") or {"charge_id": "card_charge", "payout_id": "payout"}.get(key, "wallet_payment")
            evs = _rows(conn, "SELECT at, stage, code, message FROM status_events WHERE system = ? AND system_ref = ? "
                              "ORDER BY at, id", (system, rec[key]))
            rec["events"] = evs
            for e in evs:
                timeline.append({"system": system, "ref": rec[key], "kind": kind, "match": rec.get("match"), **e})
    timeline.sort(key=lambda e: e["at"])

    return {
        "now": meta(conn)["now"],
        "txn": led,
        "counterparty": cp,
        "invoice": inv,
        "systems": {
            "bank": {"name": SYSTEMS["bank"], "records": bank},
            "gateway": {"name": SYSTEMS["gateway"], "records": gateway, "payouts": payouts},
            "wallet": {"name": SYSTEMS["wallet"], "records": wallet},
        },
        "timeline": timeline,
    }


def _find_bank(conn, led, cp) -> list[dict]:
    exact = _rows(conn, "SELECT * FROM bank_transactions WHERE narration LIKE ? AND kind IN "
                        "('transfer_out', 'transfer_in') ORDER BY created_at", (f"%{led['txn_id']}%",))
    for r in exact:
        r["match"] = "reference"
        r["match_note"] = f"Narration mentions {led['txn_id']}"
    if exact or led["rail"] != "bank":
        return exact
    lo, hi = _window(led["created_at"], 1, 6)
    kind = "transfer_out" if led["direction"] == "out" else "transfer_in"
    cands = _rows(conn, "SELECT * FROM bank_transactions WHERE kind = ? AND created_at BETWEEN ? AND ? "
                        "AND amount BETWEEN ? AND ?",
                  (kind, lo, hi, led["amount"] - 40, led["amount"] * 1.02 + 0.01))
    word = _first_word(cp["name"])
    likely = [r for r in cands if word in (r["counterparty_name"] or "").upper()
              or word in (r["narration"] or "").upper()]
    for r in likely[:3]:
        r["match"] = "likely"
        r["match_note"] = "Similar amount, name and date. No reference."
    return likely[:3]


def _find_gateway(conn, led, cp) -> tuple[list[dict], list[dict]]:
    charges = _rows(conn, "SELECT * FROM gateway_charges WHERE merchant_order = ? ORDER BY created_at",
                    (led["txn_id"],))
    for r in charges:
        r["match"] = "reference"
        r["match_note"] = f"Order number is {led['txn_id']}"
    if not charges and led["rail"] == "gateway":
        lo, hi = _window(led["created_at"], 0.5, 1)
        charges = _rows(conn, "SELECT * FROM gateway_charges WHERE customer_email = ? AND amount = ? "
                              "AND created_at BETWEEN ? AND ?", (cp["email"], led["amount"], lo, hi))[:3]
        for r in charges:
            r["match"] = "likely"
            r["match_note"] = "Same customer email and amount. No order number."
    payouts = []
    for pid in sorted({c["payout_id"] for c in charges if c["payout_id"]}):
        r = conn.execute("SELECT * FROM gateway_payouts WHERE payout_id = ?", (pid,)).fetchone()
        if r:
            p = dict(r)
            p["match"] = "linked"
            p["match_note"] = "Batch payout that includes this charge"
            payouts.append(p)
    return charges, payouts


def _find_wallet(conn, led, cp) -> list[dict]:
    exact = _rows(conn, "SELECT * FROM wallet_transactions WHERE message LIKE ? ORDER BY created_at",
                  (f"%{led['txn_id']}%",))
    for r in exact:
        r["match"] = "reference"
        r["match_note"] = f"Message mentions {led['txn_id']}"
    if exact or led["rail"] != "wallet":
        return exact
    lo, hi = _window(led["created_at"], 0.5, 2)
    likely = _rows(conn, "SELECT * FROM wallet_transactions WHERE direction = ? AND created_at BETWEEN ? AND ? "
                         "AND ABS(amount - ?) < 0.02 * ? + 0.01 AND (msisdn = ? OR UPPER(counterparty_name) = ?)",
                   (led["direction"], lo, hi, led["amount"], led["amount"], cp["phone"], cp["name"].upper()))[:3]
    for r in likely:
        r["match"] = "likely"
        r["match_note"] = "Same phone or name and amount. Message is cut short."
    return likely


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

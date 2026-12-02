"""Generate the simulated payment world and print a summary.

Usage:  .venv/bin/python scripts/build_world.py [--seed 7]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from paytrace import db  # noqa: E402
from paytrace.sim.world import WorldBuilder  # noqa: E402

PROBLEM_LABELS = {
    "normal": "Normal",
    "declined": "Card declined",
    "payout_held": "Gateway held payout for review",
    "chargeback": "Customer chargeback",
    "never_arrived": "Customer's transfer never arrived",
    "delayed": "Delayed",
    "recalled": "Sender bank recalled funds (fraud)",
    "wrong_amount": "Customer sent wrong amount",
    "short_paid": "Short-paid (sender deducted fee)",
    "failed": "Failed",
    "reversed": "Reversed after completing",
    "outage_delayed": "Delayed by provider outage",
    "outage_reversed": "Reversed during provider outage",
    "insufficient_funds": "Rejected: insufficient funds",
    "invalid_account": "Rejected: invalid account",
    "name_mismatch": "Returned: name mismatch",
    "stuck": "Stuck in transit for days",
    "compliance_hold": "Held for compliance review",
    "duplicate": "Duplicate payment (paid twice)",
    "duplicate_copy_bill": "Paid a copy of an already-paid bill",
    "bec_fraud": "Sent to fraudster's account",
    "account_typo": "Account number typo",
    "legit_bank_change": "Supplier really changed bank (not fraud)",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    world = WorldBuilder(seed=args.seed).build()
    visible = db.create_fresh(db.VISIBLE_DB, db.VISIBLE_SCHEMA)
    truth = db.create_fresh(db.TRUTH_DB, db.TRUTH_SCHEMA)
    stats = world.write(visible, truth)

    print(f"\nSimulated world built (seed {args.seed}). 'Now' is {world.now:%a %d %b %Y, %H:%M}.\n")
    print("What the business and the agent can see (data/paytrace.db):")
    for table in ["counterparties", "invoices", "ledger_payments", "bank_transactions", "gateway_charges",
                  "gateway_payouts", "wallet_transactions", "status_events"]:
        n = visible.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table:<22} {n:>7,}")
    print(f"  (events still in the future, hidden: {stats['events_total'] - stats['events_visible']:,})")

    rows = truth.execute("SELECT * FROM truth_payments").fetchall()
    ledger = {r["txn_id"]: r for r in visible.execute("SELECT * FROM ledger_payments")}
    by_dir = Counter(ledger[r["txn_id"]]["direction"] for r in rows)
    print(f"\nPayments: {len(rows):,} total ({by_dir['in']:,} incoming from customers, {by_dir['out']:,} outgoing to suppliers)")

    print("\nPlanted scenarios (answer key, data/ground_truth.db):")
    counts = Counter(r["scenario"] for r in rows)
    for scen, n in counts.most_common():
        print(f"  {PROBLEM_LABELS.get(scen, scen):<44} {n:>6,}")

    now = world.now.isoformat(sep=" ")
    open_rows = [r for r in rows if r["outcome_at"] is None or r["outcome_at"] > now]
    live = [r for r in open_rows if ledger[r["txn_id"]]["created_at"] >= "2026-11-25"]
    live_problems = Counter(r["scenario"] for r in live if r["scenario"] != "normal")
    print(f"\nRight now: {len(live)} recent payments are unresolved. Of those, the answer key says:")
    print(f"  {sum(1 for r in live if r['scenario'] == 'normal')} are just normally in progress (should NOT be flagged)")
    for scen, n in live_problems.most_common():
        print(f"  {n} × {PROBLEM_LABELS.get(scen, scen)}")

    print("\nProvider outages planted:")
    for o in truth.execute("SELECT * FROM truth_outages"):
        print(f"  {o['start_at']} → {o['end_at']}  {o['description']}")

    print("\nShowcase cases planted around 'now' (also written to DEMO_CASES.md):")
    cases = truth.execute("SELECT * FROM truth_showcase").fetchall()
    by_txn = {r["txn_id"]: r for r in rows}
    md = ["# Demo cases", "",
          f"The simulated 'now' is **{world.now:%A %d %B %Y, %H:%M}**. Paste these transaction IDs into the demo.",
          "The *answer key* column is what really happens (including the future) - the agent never sees it.", "",
          "| Transaction | Situation | Story | Answer key |", "|---|---|---|---|"]
    for c in cases:
        r, led = by_txn[c["txn_id"]], ledger[c["txn_id"]]
        key = f"{r['outcome']} at {r['outcome_at'] or 'never'}; cause: {r['cause'] or '-'}"
        md.append(f"| `{c['txn_id']}` | {c['title']} | {c['story']} | {key} |")
        print(f"\n  ▸ {c['txn_id']}  {c['title']}")
        print(f"      {led['direction']} ${led['amount']:,.2f} via {led['rail']}, created {led['created_at']} "
              f"by {led['created_by']}; books say '{led['internal_status']}'" + (f"; note: {led['note']}" if led['note'] else ""))
        shown = 0
        for system, ref in [("bank", r["bank_ref"]), ("bank", r["extra_bank_ref"]), ("gateway", r["charge_id"]),
                            ("wallet", r["wallet_ref"])]:
            if not ref:
                continue
            for e in visible.execute("SELECT * FROM status_events WHERE system=? AND system_ref=? ORDER BY at",
                                     (system, ref)):
                code = f" [{e['code']}]" if e["code"] else ""
                print(f"      {e['at']}  {system}:{ref}  {e['stage']}{code}")
                shown += 1
        if not shown:
            print("      (no provider has any record of it)")
        print(f"      answer key → {key}")
    # Shortcut list for the app: IDs and the customer's/supplier's story only - no answers.
    (db.DATA_DIR / "demo_shortcuts.json").write_text(json.dumps(
        [dict(txn_id=c["txn_id"], title=c["title"], story=c["story"]) for c in cases], indent=1))

    # ------------------------------------------------------------- Stage 3
    print("\nStage 3 protection material:")
    for table, label in [("receipts", "proofs of payment from customers"),
                         ("change_requests", "emails asking to change bank details"),
                         ("name_check", "accounts in the bank's name-check register")]:
        print(f"  {visible.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]:>4}  {label}")
    for r in truth.execute("SELECT kind, COUNT(*) n FROM truth_bills GROUP BY kind"):
        print(f"  {r['n']:>4}  bills: {r['kind'].replace('_', ' ')}")
    protect = truth.execute("SELECT * FROM truth_protect_showcase").fetchall()
    features = {"pay": "Before you pay (bill numbers)", "receipt": "Receipt checker (receipt numbers)",
                "change": "Bank-detail change emails (request numbers)"}
    md += ["", "## Stage 3: Protect", "",
           "Open these on the **Protect** screen. The *answer key* column is what a careful person who knew the "
           "whole story would do.", ""]
    for feat, title in features.items():
        md += [f"### {title}", "", "| Item | Situation | Story | Answer key |", "|---|---|---|---|"]
        for c in protect:
            if c["feature"] == feat:
                md.append(f"| `{c['ref']}` | {c['title']} | {c['story']} | {c['answer']} |")
        md.append("")
    (Path(__file__).resolve().parent.parent / "DEMO_CASES.md").write_text("\n".join(md) + "\n")
    (db.DATA_DIR / "protect_shortcuts.json").write_text(json.dumps(
        [dict(feature=c["feature"], ref=c["ref"], title=c["title"], story=c["story"]) for c in protect], indent=1))

if __name__ == "__main__":
    main()

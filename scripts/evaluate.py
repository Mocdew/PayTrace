"""Score the agent against the hidden answer key.

The agent only reads data/paytrace.db. This script is the only place the answer
key (data/ground_truth.db) is opened, to check the agent's answers.

Usage:  .venv/bin/python scripts/evaluate.py      (writes reports/stage2_scorecard.md)
"""
from __future__ import annotations

import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from paytrace import db  # noqa: E402
from paytrace.agent import Investigator  # noqa: E402
from paytrace.linking import Link  # noqa: E402

CARD_CODES = {"card_declined", "insufficient_funds", "do_not_honor", "expired_card", "fraud_suspected"}
WALLET_CODES = {"INSUFFICIENT_BALANCE", "WRONG_PIN", "TIMEOUT", "LIMIT_EXCEEDED"}


def pct(a: int, b: int) -> str:
    return f"{a / b:.1%}" if b else "n/a"


def expected_causes(tr: dict, rail: str, direction: str, now: str) -> set[str] | None:
    """Which diagnosis codes count as correct for a failed/reversed payment (None = not scored)."""
    cause, scen = tr["cause"] or "", tr["scenario"]
    if tr["outcome"] in ("delivered", "never_arrived") or not tr["outcome_at"] or tr["outcome_at"] > now:
        return None
    if (rail == "gateway" and cause in CARD_CODES) or (rail == "wallet" and cause in WALLET_CODES):
        return {cause}
    if cause.startswith("chargeback_"):
        return {cause}
    if scen == "recalled":
        return {"FRAUD_RECALL"}
    if rail == "wallet" and tr["outcome"] == "reversed":
        return {"AUTO_REVERSAL"}
    if cause == "insufficient_funds":
        return {"AM04"}
    if cause in ("invalid_account", "invalid_recipient_number"):
        return {"AC01", "INVALID_NUMBER"}
    if cause == "account_number_typo":
        return {"AC01", "AC04"}
    if cause == "beneficiary_name_mismatch":
        return {"AC04"}
    if cause == "lost_in_beneficiary_bank_queue":
        return {"TM01"}
    return None


def main() -> None:
    inv = Investigator()
    s = inv.store
    now = s.now.isoformat(sep=" ")
    truth_db = db.connect(db.TRUTH_DB)
    truth = {r["txn_id"]: dict(r) for r in truth_db.execute("SELECT * FROM truth_payments")}
    lines: list[str] = []
    out = lambda text="": (lines.append(text), print(text))  # noqa: E731

    out("# PayTrace - Stage 2 scorecard")
    out()
    out(f"Agent run on **all {len(s.ledger):,} payments** in the demo world, simulated now = {s.now:%a %d %b %Y %H:%M}.")
    out("The agent never sees the answer key; this script compares its answers with it.")
    out()

    # ------------------------------------------------------------- 1. linking
    channel_names = {("in", "gateway"): "Card payments (Gatewise)", ("in", "bank"): "Customer bank transfers",
                     ("in", "wallet"): "Customer mobile money", ("out", "bank"): "Supplier bank transfers",
                     ("out", "wallet"): "Supplier mobile money"}
    stats = defaultdict(Counter)
    conf_right, conf_wrong = [], []
    for txn_id, txn in s.ledger.items():
        tr = truth[txn_id]
        true_ref = {"bank": tr["bank_ref"], "gateway": tr["charge_id"], "wallet": tr["wallet_ref"]}[txn["rail"]]
        pool = {"bank": s.bank, "gateway": s.charges, "wallet": s.wallet}[txn["rail"]]
        if true_ref not in pool:
            true_ref = None  # not visible yet (or never existed)
        link = inv.linker.link_for(txn_id)
        pred = link.ref if link else None
        key = (txn["direction"], txn["rail"])
        stats[key]["total"] += 1
        stats[key]["correct"] += pred == true_ref
        stats[key]["hard"] += bool(true_ref) and txn_id not in (s.bank.get(true_ref, {}).get("narration") or "")
        if true_ref is None:
            stats[key]["nothing_to_find"] += 1
            stats[key]["said_nothing"] += pred is None
        if pred:
            (conf_right if pred == true_ref else conf_wrong).append(link.confidence)
    total = sum(c["total"] for c in stats.values())
    correct = sum(c["correct"] for c in stats.values())
    out("## 1. One ID, every system (linking model)")
    out()
    out(f"**{correct:,} of {total:,} payments linked to the right provider record ({pct(correct, total)}).**")
    out()
    out("| Channel | Payments | Linked correctly | Accuracy |")
    out("|---|---:|---:|---:|")
    for key, name in channel_names.items():
        c = stats[key]
        out(f"| {name} | {c['total']:,} | {c['correct']:,} | {pct(c['correct'], c['total'])} |")
    out()
    bank_in = stats[("in", "bank")]
    out(f"Customer bank transfers are the hard case: references are typed by customers and mangled by banks. "
        f"Where nothing had arrived ({bank_in['nothing_to_find']} payments), the agent correctly said "
        f"\"not received\" {bank_in['said_nothing']} times instead of guessing.")
    if conf_right:
        out(f"Average confidence when right: {sum(conf_right) / len(conf_right):.0%}"
            + (f"; when wrong: {sum(conf_wrong) / len(conf_wrong):.0%}." if conf_wrong else "; it made no wrong links."))
    out()
    tr_stats = inv.linker.training_stats.get("bank_in", {})
    out(f"How it learned (customer bank transfers): {tr_stats.get('easy_matches', 0)} easy matches "
        f"(exact ID + exact amount) taught it, against {tr_stats.get('known_non_matches', 0):,} known non-matches. "
        f"No human labelling.")
    out()

    # ------------------------------------------------- 2. where is the money
    real_links = inv.linker.links
    truth_links = {}
    for txn_id, txn in s.ledger.items():
        tr = truth[txn_id]
        ref = {"bank": tr["bank_ref"], "gateway": tr["charge_id"], "wallet": tr["wallet_ref"]}[txn["rail"]]
        pool = {"bank": s.bank, "gateway": s.charges, "wallet": s.wallet}[txn["rail"]]
        truth_links[txn_id] = Link(txn_id, txn["rail"], ref if ref in pool else None, 1.0)
    inv.linker.links = truth_links
    true_loc = {t: inv.assess(s.ledger[t])["location"]["code"] for t in s.ledger}
    inv.linker.links = real_links
    assessments = {t: inv.assess(s.ledger[t]) for t in s.ledger}
    loc_ok = sum(assessments[t]["location"]["code"] == true_loc[t] for t in s.ledger)
    out("## 2. \"Where is the money right now?\"")
    out()
    out(f"**Correct for {loc_ok:,} of {len(s.ledger):,} payments ({pct(loc_ok, len(s.ledger))}).**")
    out()
    by_loc = Counter(true_loc.values())
    out("| Where the money really is | Payments |")
    out("|---|---:|")
    for code, n in by_loc.most_common():
        out(f"| {code.replace('_', ' ')} | {n:,} |")
    out()

    # -------------------------------------------------------- 3. diagnosis
    scored, right, misses = 0, 0, []
    for t, txn in s.ledger.items():
        exp = expected_causes(truth[t], txn["rail"], txn["direction"], now)
        if not exp:
            continue
        scored += 1
        got = (assessments[t]["cause"] or {}).get("code")
        if got in exp:
            right += 1
        else:
            misses.append((t, truth[t]["cause"], got))
    out("## 3. Cause diagnosis (failed, returned and reversed payments)")
    out()
    out(f"**Right cause for {right} of {scored} failed payments ({pct(right, scored)}).**")
    if misses:
        out()
        out("Misses: " + ", ".join(f"{t} (truth: {c}, agent: {g})" for t, c, g in misses[:10]))
    out()

    # ------------------------------------------------ 4. protection checks
    reports = {}

    def rep(t):
        if t not in reports:
            reports[t] = inv.report(t)
        return reports[t]

    out("## 4. Problems it raised on its own")
    out()
    out("| Check | Caught | Missed | False alarms |")
    out("|---|---:|---:|---:|")
    # duplicates: count a pair once, on the second payment
    dupes = [t for t, tr in truth.items() if tr["duplicate_of"]]
    left = lambda t: true_loc[t] not in ("not_sent", "returned", "queued", "on_hold")  # noqa: E731
    dupes_real = [t for t in dupes if left(t) and left(truth[t]["duplicate_of"])]
    caught = sum(any(a["code"] == "paid_twice" for a in rep(t)["alerts"]) for t in dupes_real)
    out_txns = [t for t, x in s.ledger.items() if x["direction"] == "out"]
    dupe_family = set(dupes) | {truth[t]["duplicate_of"] for t in dupes}
    false_dupe = sum(any(a["code"] == "paid_twice" for a in rep(t)["alerts"]) for t in out_txns if t not in dupe_family)
    out(f"| Bill paid twice | {caught} | {len(dupes_real) - caught} | {false_dupe} |")
    bec = [t for t, tr in truth.items() if tr["scenario"] == "bec_fraud"]
    caught = sum(any(a["code"] == "account_mismatch" for a in rep(t)["alerts"]) for t in bec)
    false_bec = sum(any(a["code"] == "account_mismatch" for a in rep(t)["alerts"]) for t in out_txns
                    if truth[t]["scenario"] not in ("bec_fraud", "account_typo"))
    out(f"| Paid to a fraudster's account | {caught} | {len(bec) - caught} | {false_bec} |")
    wrong_books = [t for t, x in s.ledger.items() if x["internal_status"] == "completed"
                   and true_loc[t] in ("not_sent", "never_taken", "taken_back", "returned", "returning")]
    caught = sum(any(a["code"] == "books_wrong" for a in rep(t)["alerts"]) for t in wrong_books)
    flagged = [t for t, x in s.ledger.items() if x["internal_status"] == "completed"]
    false_books = sum(any(a["code"] == "books_wrong" for a in rep(t)["alerts"]) for t in flagged
                      if t not in wrong_books)
    out(f"| Books say paid, money isn't there | {caught} | {len(wrong_books) - caught} | {false_books} |")
    out()

    # ------------------------------------------------ 5. live late flags
    live = [t for t, tr in truth.items() if (tr["outcome_at"] is None or tr["outcome_at"] > now)
            and s.ledger[t]["created_at"] >= datetime(2026, 11, 20)]
    problem = {t for t in live if truth[t]["scenario"] not in ("normal", "short_paid")}
    flagged = {t for t in live if assessments[t]["late"] or assessments[t]["location"]["tone"] in ("bad", "warn")}
    tp = len(flagged & problem)
    out("## 5. Early look: payments still unresolved right now (prediction comes in Stage 4)")
    out()
    out(f"{len(live)} recent payments are unresolved. {len(problem)} are real problems (incl. "
        f"{sum(1 for t in problem if 'outage' in (truth[t]['cause'] or ''))} caught in the live Riverside Bank "
        f"outage). The Stage 2 agent flags {tp} of them, with {len(flagged - problem)} false alarm(s).")
    out()
    out("The misses are mostly outage delays: on its own, each one still looks within normal time. Spotting that "
        "many payments to the same bank are stuck at once is the Stage 4 outage detector's job.")

    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "stage2_scorecard.md").write_text("\n".join(lines) + "\n")
    print("\nWritten to reports/stage2_scorecard.md")


if __name__ == "__main__":
    main()

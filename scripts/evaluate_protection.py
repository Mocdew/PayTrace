"""Score the Stage 3 protection checks against the hidden answer key.

Like scripts/evaluate.py, this is the only place the answer key is opened: the
checks themselves only read data/paytrace.db.

Usage:  .venv/bin/python scripts/evaluate_protection.py   (writes reports/stage3_scorecard.md)
        add --misses to list every case it got wrong
"""
from __future__ import annotations

import sys
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from paytrace import db  # noqa: E402
from paytrace.protect import Protector  # noqa: E402

RECEIPT_LABELS = {
    "genuine": "Real, money arrived", "genuine_short": "Real, bank fee deducted", "wallet_genuine": "Real (mobile money)",
    "in_transit": "Real, still on its way", "wallet_pending": "Real, MoWallet still confirming",
    "fabricated": "Made up (never sent)", "wallet_fabricated": "Made up (mobile money)",
    "edited_amount": "Amount edited", "reused_own": "Own old receipt reused", "reused_other": "Someone else's receipt",
    "wallet_reversed": "Screenshot of a reversed payment", "impossible_wrong_format": "Wrong ID format",
    "impossible_wrong_payee": "Paid to the wrong account", "impossible_future_date": "Dated in the future",
    "impossible_id_date_mismatch": "ID date doesn't match", "impossible_totals": "Totals don't add up",
}
TACTICS = {
    "lookalike_urgent": "Lookalike address, urgent", "lookalike_calm": "Lookalike address, calm",
    "compromised_mule": "Supplier's real (hacked) mailbox", "compromised_close": "Hacked mailbox, similar account name",
    "freemail": "Free email account", "spoof_domain": "Domain containing their name",
    "legit": "Genuine change", "legit_soon": "Genuine, with a deadline", "legit_rebrand": "Genuine, new domain (rebrand)",
    "legit_trading_name": "Genuine, account in a trading name",
}


def pct(a: int, b: int) -> str:
    return f"{a / b:.0%}" if b else "n/a"


def main() -> None:
    show_misses = "--misses" in sys.argv
    p = Protector()
    s = p.s
    truth = db.connect(db.TRUTH_DB)
    tp = {r["txn_id"]: dict(r) for r in truth.execute("SELECT * FROM truth_payments")}
    lines: list[str] = []
    out = lambda text="": (lines.append(text), print(text))  # noqa: E731
    misses: list[str] = []

    out("# PayTrace - Stage 3 scorecard (protection)")
    out()
    out(f"Simulated now = {s.now:%a %d %b %Y %H:%M}. The checks never see the answer key; this script compares their "
        f"answers with it.")
    out()

    # ------------------------------------------------- 1. before you pay
    out("## 1. Before you pay: replayed on every supplier payment in the history")
    out()
    out("For each of the shop's payments to suppliers, the guard was run *at the moment just before the payment was "
        "made*, seeing only what was known then. Would it have stopped the bad ones, and let the good ones through?")
    out()
    groups: dict[str, Counter] = defaultdict(Counter)
    for t, txn in s.ledger.items():
        if txn["direction"] != "out":
            continue
        tr = tp[t]
        bill = s.invoices[txn["invoice_id"]]
        g = p.guard(bill, txn["created_at"] - timedelta(seconds=1), txn["dest_bank"], txn["dest_account"])
        v = g["verdict"]["code"]
        if tr["scenario"] == "duplicate_copy_bill":
            grp = "Paid a copy of an already-paid bill"
        elif tr["duplicate_of"]:
            grp = "Paid the same bill again"
        elif tr["scenario"] == "bec_fraud":
            grp = "Paid a fraudster's account"
        elif tr["scenario"] == "account_typo":
            grp = "Mistyped account number"
        else:
            grp = "Good payments"
        groups[grp][v] += 1
        bad = grp != "Good payments"
        if (bad and v not in ("stop", "wait")) or (not bad and v in ("stop", "wait")):
            misses.append(f"pay {t} {bill['id']} [{grp}] -> {v}: {g['verdict']['headline']}")
    out("| Payment | Count | Stopped | Asked to check | Let through |")
    out("|---|---:|---:|---:|---:|")
    order = ["Paid the same bill again", "Paid a copy of an already-paid bill", "Paid a fraudster's account",
             "Mistyped account number", "Good payments"]
    for grp in order:
        c = groups[grp]
        n = sum(c.values())
        if n:
            out(f"| {grp} | {n} | {c['stop'] + c['wait']} | {c['check']} | {c['info'] + c['ok']} |")
    good = groups["Good payments"]
    bad_total = sum(sum(groups[g].values()) for g in order[:-1])
    bad_stopped = sum(groups[g]["stop"] + groups[g]["wait"] for g in order[:-1])
    out()
    out(f"**Stopped {bad_stopped} of {bad_total} bad payments ({pct(bad_stopped, bad_total)}).** Of "
        f"{sum(good.values())} good payments, {good['stop'] + good['wait']} would have been wrongly stopped and "
        f"{good['check']} would have needed a quick check first.")
    out()

    # Bills waiting to be paid right now.
    tb = {r["bill_id"]: dict(r) for r in truth.execute("SELECT * FROM truth_bills")}
    out("Bills planted around *now*:")
    out()
    out("| Bill | What it really is | Guard says |")
    out("|---|---|---|")
    for bill_id, r in sorted(tb.items()):
        if r["kind"] in ("copy_open", "copy_both_open"):
            g = p.check_bill(bill_id)
            out(f"| {bill_id} | {r['kind'].replace('_', ' ')}: {r['note']} | {g['verdict']['headline']} |")
            if g["verdict"]["code"] not in ("stop", "wait", "check"):
                misses.append(f"bill {bill_id} {r['kind']} -> {g['verdict']['code']}")
    fixed = [b for b in s.invoices.values() if b["kind"] == "payable" and b["status"] == "open"
             and s.counterparties[b["counterparty_id"]]["name"] in
             {"Harborview Properties (Rent)", "CloudDesk Software", "SecureNet Hosting", "BrightLine Internet",
              "Atlas Insurance"}]
    flagged_fixed = [b["id"] for b in fixed if any(x["title"].startswith(("Same amount", "A copy", "Same invoice"))
                                                   for x in p.check_bill(b["id"])["findings"])]
    out()
    out(f"Monthly bills for the same amount (rent, software, insurance...) are not copies: {len(fixed)} open now, "
        f"{len(flagged_fixed)} wrongly called a copy.")
    out()

    # --------------------------------------------------- 2. receipts
    out("## 2. Receipt checker")
    out()
    tr_rec = {r["receipt_id"]: dict(r) for r in truth.execute("SELECT * FROM truth_receipts")}
    by_kind: dict[str, Counter] = defaultdict(Counter)
    summary = Counter()
    for rid, r in tr_rec.items():
        res = p.check_receipt_id(rid)
        code = res["verdict"]["code"]
        said = "real" if code in ("real", "real_short") else "wait" if code == "wait" else "fake"
        by_kind[r["kind"]][said] += 1
        summary[(r["expect"], said)] += 1
        if said != r["expect"]:
            misses.append(f"receipt {rid} {r['kind']} (expect {r['expect']}) -> {code}: {res['verdict']['detail']}")
    out("| Receipt | Count | Says real | Says wait | Says fake |")
    out("|---|---:|---:|---:|---:|")
    for kind, label in RECEIPT_LABELS.items():
        c = by_kind.get(kind)
        if c:
            out(f"| {label} | {sum(c.values())} | {c['real']} | {c['wait']} | {c['fake']} |")
    fakes = sum(v for (e, _), v in summary.items() if e == "fake")
    out()
    out(f"**Fakes caught: {summary[('fake', 'fake')]} of {fakes}** ({summary[('fake', 'wait')]} more held as "
        f"\"not here yet\", {summary[('fake', 'real')]} wrongly accepted). "
        f"**Real receipts confirmed: {summary[('real', 'real')]} of {summary[('real', 'real')] + summary[('real', 'wait')] + summary[('real', 'fake')]}**, "
        f"{summary[('real', 'fake')]} wrongly called fake. "
        f"Real payments still on their way: {summary[('wait', 'wait')]} of "
        f"{sum(v for (e, _), v in summary.items() if e == 'wait')} correctly told to wait.")
    out()

    # ------------------------------------------- 3. bank-detail changes
    out("## 3. Bank-detail change emails")
    out()
    tr_chg = {r["request_id"]: dict(r) for r in truth.execute("SELECT * FROM truth_change_requests")}
    by_tactic: dict[str, Counter] = defaultdict(Counter)
    for rid, r in tr_chg.items():
        v = p.check_change(rid)["verdict"]["code"]
        by_tactic[r["tactic"]][v] += 1
        if (r["kind"] == "fraud" and v == "fine") or (r["kind"] == "legit" and v == "stop"):
            misses.append(f"change {rid} {r['kind']}/{r['tactic']} -> {v}")
    out("| Email | Count | Don't change | Phone first | Looks genuine |")
    out("|---|---:|---:|---:|---:|")
    for tactic, label in TACTICS.items():
        c = by_tactic.get(tactic)
        if c:
            out(f"| {label} | {sum(c.values())} | {c['stop']} | {c['phone']} | {c['fine']} |")
    fraud = Counter()
    legit = Counter()
    for rid, r in tr_chg.items():
        (fraud if r["kind"] == "fraud" else legit)[p.check_change(rid)["verdict"]["code"]] += 1
    out()
    out(f"**Fraud stopped: {fraud['stop']} of {sum(fraud.values())}** ({fraud['phone']} more sent to a phone check, "
        f"{fraud['fine']} missed). **Genuine changes: {legit['fine'] + legit['phone']} of {sum(legit.values())} "
        f"allowed** ({legit['phone']} after a phone call), {legit['stop']} wrongly blocked.")
    out()
    out("These numbers are on simulated data built alongside the checks, so real-world results will be lower. Real "
        "fraudsters adapt, and real receipts come in more layouts than the six simulated here.")

    if show_misses and misses:
        print("\nMisses:")
        for m in misses:
            print("  " + m)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "stage3_scorecard.md").write_text("\n".join(lines) + "\n")
    print("\nWritten to reports/stage3_scorecard.md")


if __name__ == "__main__":
    main()

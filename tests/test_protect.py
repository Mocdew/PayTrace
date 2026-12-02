"""Stage 3 protection checks, against the answer key."""
from datetime import timedelta

from paytrace.protect import parse_receipt


def test_receipt_checker_matches_answer_key(protector, truth):
    """No fake is ever accepted and no real receipt is called fake.

    A made-up receipt from a bank that is having an outage right now can't be told apart from a real transfer
    stuck in that outage, so the checker may say "wait" (don't ship yet) for it. That is allowed, rarely."""
    rows = list(truth.execute("SELECT receipt_id, kind, expect FROM truth_receipts"))
    exact = 0
    for r in rows:
        code = protector.check_receipt_id(r["receipt_id"])["verdict"]["code"]
        said = "real" if code in ("real", "real_short") else "wait" if code == "wait" else "fake"
        ok = said == r["expect"] or (r["expect"] == "fake" and said == "wait")
        assert ok, f"{r['receipt_id']} ({r['kind']}): expected {r['expect']}, got {code}"
        exact += said == r["expect"]
    assert exact >= len(rows) - 2


def test_guard_stops_every_bad_supplier_payment(protector, truth):
    s = protector.s
    tp = {r["txn_id"]: dict(r) for r in truth.execute("SELECT * FROM truth_payments")}
    bad_scenarios = {"duplicate_copy_bill", "bec_fraud", "account_typo"}
    for t, txn in s.ledger.items():
        if txn["direction"] != "out":
            continue
        tr = tp[t]
        bad = tr["scenario"] in bad_scenarios or bool(tr["duplicate_of"])
        g = protector.guard(s.invoices[txn["invoice_id"]], txn["created_at"] - timedelta(seconds=1),
                            txn["dest_bank"], txn["dest_account"])
        code = g["verdict"]["code"]
        if bad:
            assert code in ("stop", "wait"), f"{t} ({tr['scenario']}) let through: {code}"
        else:
            assert code not in ("stop", "wait"), f"good payment {t} wrongly stopped"


def test_no_fraudulent_bank_change_is_allowed(protector, truth):
    for r in truth.execute("SELECT request_id, kind FROM truth_change_requests"):
        code = protector.check_change(r["request_id"])["verdict"]["code"]
        if r["kind"] == "fraud":
            assert code in ("stop", "phone"), f"fraud {r['request_id']} allowed: {code}"
        else:
            assert code != "stop", f"genuine {r['request_id']} blocked"


def test_parse_receipt_reads_the_basics():
    text = ("UBA · Transfer receipt\n\nSession ID: 000004260628112800417736015209\n"
            "Paid on: Jun 28, 2026 at 11:28 AM\nSender: Ngozi Okafor, acct ending 3954\n"
            "Beneficiary: Demo Shop - GTBank 0123456789\nAmount: ₦21,110.00\n"
            "Narration: INVOICE 20520\nStatus: SUCCESSFUL")
    p = parse_receipt(text)
    assert p["provider"] == "UBA"
    assert p["amount"] == 21110.00
    assert p["ref"] == "000004260628112800417736015209"
    assert p["from_name"] == "Ngozi Okafor"
    assert p["to_acct"] == "0123456789"


def test_made_up_receipt_is_caught(protector):
    text = ("UBA · Transfer receipt\nSession ID: 000004261130100000999999999999\n"
            "Paid on: Nov 30, 2026 at 10:00 AM\nSender: Test Person, acct ending 1234\n"
            "Beneficiary: Demo Shop - GTBank 0123456789\nAmount: ₦150,000.00\nStatus: SUCCESSFUL")
    assert protector.check_receipt(text)["verdict"]["code"] not in ("real", "real_short")

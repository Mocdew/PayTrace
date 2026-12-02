"""Stage 3 protection checks, against the answer key."""
from datetime import timedelta

from paytrace.protect import parse_receipt


def test_receipt_checker_matches_answer_key(protector, truth):
    for r in truth.execute("SELECT receipt_id, kind, expect FROM truth_receipts"):
        code = protector.check_receipt_id(r["receipt_id"])["verdict"]["code"]
        said = "real" if code in ("real", "real_short") else "wait" if code == "wait" else "fake"
        assert said == r["expect"], f"{r['receipt_id']} ({r['kind']}): expected {r['expect']}, got {code}"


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
    text = ("Riverside Bank · Payment receipt\n\nRef No: RVB26062829179\nPaid on: Jun 28, 2026 at 11:28 AM\n"
            "Payer: Leo Zhou, acct ending 3954\nPayee: Demo Shop - Harbor Bank 4410093317\nAmount: $70.38\n"
            "Description: INVOICE 20520\nStatus: COMPLETED")
    p = parse_receipt(text)
    assert p["amount"] == 70.38
    assert "RVB26062829179" in str(p)


def test_made_up_receipt_is_caught(protector):
    text = ("Riverside Bank · Payment receipt\nRef No: RVB26113099999\nPaid on: Nov 30, 2026 at 10:00 AM\n"
            "Payer: Test Person, acct ending 1234\nPayee: Demo Shop - Harbor Bank 4410093317\nAmount: $500.00\n"
            "Status: COMPLETED")
    assert protector.check_receipt(text)["verdict"]["code"] not in ("real", "real_short")

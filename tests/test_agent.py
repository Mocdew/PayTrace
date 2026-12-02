"""The investigator agent, checked against the hidden answer key."""
import pytest


def test_linking_accuracy(agent, truth):
    """Every payment is matched to the right bank / gateway / wallet record (at least 99.5% of the time, never wrong)."""
    s = agent.store
    tp = {r["txn_id"]: dict(r) for r in truth.execute("SELECT * FROM truth_payments")}
    right = wrong = 0
    for txn_id, txn in s.ledger.items():
        tr = tp[txn_id]
        true_ref = {"bank": tr["bank_ref"], "gateway": tr["charge_id"], "wallet": tr["wallet_ref"]}[txn["rail"]]
        pool = {"bank": s.bank, "gateway": s.charges, "wallet": s.wallet}[txn["rail"]]
        true_ref = true_ref if true_ref in pool else None
        link = agent.linker.link_for(txn_id)
        pred = link.ref if link else None
        if pred == true_ref:
            right += 1
        elif pred is not None:
            wrong += 1
    assert right / len(s.ledger) >= 0.995
    assert wrong == 0


def test_every_showcase_case_gets_a_full_report(agent, truth):
    for (txn_id,) in truth.execute("SELECT txn_id FROM truth_showcase"):
        res = agent.investigate(txn_id)
        assert res["type"] == "report", txn_id
        rep = res["report"]
        for key in ("verdict", "location", "journey", "actions", "steps"):
            assert rep[key], f"{txn_id} has no {key}"
        assert rep["verdict"]["headline"]


@pytest.mark.parametrize("form", ["{}", "{digits}", "{lower}"])
def test_lookup_forms(agent, held, form):
    res = agent.investigate(form.format(held, digits=held[3:], lower=held.lower()))
    assert res["type"] == "report"
    assert res["report"]["txn_id"] == held


def test_provider_references_find_the_payment(agent, truth):
    """A Paystack reference, an NIP session ID (with or without spaces) and an OPay number all lead to the payment."""
    rows = truth.execute("SELECT txn_id, charge_id, bank_ref, wallet_ref FROM truth_payments").fetchall()
    card = next(r for r in rows if r["charge_id"] and r["txn_id"] in agent.store.ledger
                and agent.linker.txn_for("gateway", r["charge_id"]))
    assert agent.investigate(card["charge_id"])["report"]["txn_id"] == card["txn_id"]
    out = next(r for r in rows if r["bank_ref"] and agent.store.ledger[r["txn_id"]]["direction"] == "out"
               and r["bank_ref"] in agent.store.bank)
    spaced = " ".join(out["bank_ref"][i:i + 6] for i in range(0, 30, 6))
    assert agent.investigate(spaced)["report"]["txn_id"] == out["txn_id"]
    wal = next(r for r in rows if r["wallet_ref"] and r["wallet_ref"] in agent.store.wallet)
    assert agent.investigate(wal["wallet_ref"])["report"]["txn_id"] == wal["txn_id"]
    assert agent.investigate("₦" + f"{agent.store.ledger[card['txn_id']]['amount']:,.2f}")["type"] in ("results", "report")


def test_gateway_hold_is_diagnosed(agent, held):
    rep = agent.investigate(held)["report"]
    assert "holding" in rep["verdict"]["headline"].lower()


def test_double_payments_are_flagged(agent, truth):
    """Bills paid twice get a 'paid twice' alert; nothing else does.

    A couple of second payments are still queued or held at the bank, so no money has left twice yet and the
    agent rightly stays quiet about those. Hence 90%, not 100%.
    """
    tp = {r["txn_id"]: dict(r) for r in truth.execute("SELECT * FROM truth_payments")}
    dups = [t for t, r in tp.items() if r["duplicate_of"]]
    family = set(dups) | {tp[t]["duplicate_of"] for t in dups}
    alerted = lambda t: any(a["code"] == "paid_twice" for a in agent.investigate(t)["report"]["alerts"])  # noqa: E731
    caught = sum(alerted(t) for t in dups)
    assert caught / len(dups) >= 0.9
    out = [t for t, x in agent.store.ledger.items() if x["direction"] == "out" and t not in family]
    assert not [t for t in out if alerted(t)]

"""The simulated world is built the same way every time, so the demo and the scores are repeatable."""
from paytrace import db


def test_world_has_expected_shape(agent):
    s = agent.store
    assert s.now.strftime("%Y-%m-%d %H:%M") == "2026-12-02 09:00"
    assert len(s.ledger) > 3500
    kinds = {c["kind"] for c in s.counterparties.values()}
    assert kinds == {"customer", "supplier"}


def test_agent_cannot_see_answer_key():
    tables = {r[0] for r in db.connect(db.VISIBLE_DB).execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert not any(t.startswith("truth_") for t in tables)


def test_showcase_cases_exist(truth, agent):
    ids = [r["txn_id"] for r in truth.execute("SELECT txn_id FROM truth_showcase")]
    assert len(ids) == 15
    assert all(i in agent.store.ledger for i in ids)

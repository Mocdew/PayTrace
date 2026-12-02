"""One ID, every system: link each payment in the books to its provider records.

The bank, the gateway and the wallet each use their own reference numbers, and
customers mangle the shop's transaction ID ("TXN1040", "inv 20045", typos...).

How the model learns - without anyone labelling data:
1. *Easy cases* teach it. When a record contains the exact transaction ID and
   the exact amount, we know it's a match. Other candidates around those easy
   matches are known non-matches.
2. To learn the *hard* cases, each easy match is also shown to the model with
   its reference hidden or reduced to just the invoice number. That forces it
   to learn what else gives a match away: the sender's account, name, amount,
   fee patterns and timing.
3. A logistic-regression model per system scores every candidate pair, then
   each record is assigned to at most one payment (best scores first).

The answer key is only used afterwards, by scripts/evaluate.py, to score this.
"""
from __future__ import annotations

import bisect
import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .region import NIP_FEES, money
from .store import Store
from .text import compact, digit_runs, name_similarity, ref_similarity

FEATURES = ["ref_exact", "ref_sim", "inv_match", "name_sim", "party_match", "amt_exact", "amt_logdiff",
            "fee_like", "lag_log", "lag_neg"]
FEE_AMOUNTS = NIP_FEES  # what the sender's bank charges for an NIP transfer
THRESHOLD = 0.5


@dataclass
class SystemSpec:
    key: str           # bank_in | bank_out | gateway | wallet_in | wallet_out
    system: str        # bank | gateway | wallet (provider)
    direction: str
    rail: str
    window: tuple[timedelta, timedelta]


SPECS = [
    SystemSpec("bank_in", "bank", "in", "bank", (timedelta(hours=-1), timedelta(days=20))),
    SystemSpec("bank_out", "bank", "out", "bank", (timedelta(hours=-1), timedelta(hours=6))),
    SystemSpec("gateway", "gateway", "in", "gateway", (timedelta(hours=-1), timedelta(hours=1))),
    SystemSpec("wallet_in", "wallet", "in", "wallet", (timedelta(hours=-1), timedelta(hours=3))),
    SystemSpec("wallet_out", "wallet", "out", "wallet", (timedelta(hours=-1), timedelta(hours=3))),
]


@dataclass
class Link:
    txn_id: str
    system: str
    ref: str | None
    confidence: float
    reasons: list[str] = field(default_factory=list)
    closest: dict | None = None  # best rejected candidate, when nothing matched


class Linker:
    def __init__(self, store: Store, seed: int = 0):
        self.store = store
        self.rng = random.Random(seed)
        self.models: dict[str, object] = {}
        self.links: dict[str, Link] = {}         # txn_id -> Link
        self.by_ref: dict[tuple[str, str], str] = {}  # (system, ref) -> txn_id
        self.training_stats: dict[str, dict] = {}

    # ------------------------------------------------------------------ records
    def records(self, spec: SystemSpec) -> list[dict]:
        s = self.store
        if spec.key == "bank_in":
            recs = [b for b in s.bank.values() if b["kind"] == "transfer_in"]
            return [dict(ref=b["bank_ref"], time=b["booked_at"] or b["created_at"], amount=b["amount"],
                          text=b["narration"], name=b["counterparty_name"], party=b["counterparty_account"])
                    for b in recs]
        if spec.key == "bank_out":
            recs = [b for b in s.bank.values() if b["kind"] == "transfer_out"]
            return [dict(ref=b["bank_ref"], time=b["created_at"], amount=b["amount"], text=b["narration"],
                         name=b["counterparty_name"], party=b["counterparty_account"]) for b in recs]
        if spec.key == "gateway":
            return [dict(ref=c["charge_id"], time=c["created_at"], amount=c["amount"],
                         text=f"{c['merchant_order'] or ''} {c['description'] or ''}", name=None,
                         party=c["customer_email"]) for c in s.charges.values()]
        direction = "in" if spec.key == "wallet_in" else "out"
        return [dict(ref=w["wallet_ref"], time=w["created_at"], amount=w["amount"], text=w["message"],
                     name=w["counterparty_name"], party=w["msisdn"])
                for w in s.wallet.values() if w["direction"] == direction]

    def party_value(self, spec: SystemSpec, txn: dict) -> str | None:
        cp = self.store.party(txn)
        if spec.key == "bank_in":
            return cp["account_no"]
        if spec.key == "gateway":
            return cp["email"]
        if spec.key == "wallet_in":
            return cp["phone"]
        return txn["dest_account"]  # outgoing: what we instructed

    # ---------------------------------------------------------------- features
    def features(self, spec: SystemSpec, txn: dict, rec: dict) -> list[float]:
        cp = self.store.party(txn)
        digits = txn["txn_id"][3:]
        inv_digits = (txn["invoice_id"] or "-").split("-")[-1]
        sim, _ = ref_similarity(digits, rec["text"])
        lag_h = (rec["time"] - txn["created_at"]).total_seconds() / 3600
        a, b = txn["amount"], rec["amount"]
        diff = round(a - b, 2)
        return [
            1.0 if txn["txn_id"] in compact(rec["text"]) else 0.0,
            sim,
            1.0 if inv_digits in digit_runs(rec["text"]) else 0.0,
            name_similarity(cp["name"], rec["name"], rec["text"]),
            1.0 if rec["party"] and rec["party"] == self.party_value(spec, txn) else 0.0,
            1.0 if abs(diff) < 0.005 else 0.0,
            abs(math.log(max(b, 0.01) / max(a, 0.01))),
            1.0 if diff in FEE_AMOUNTS else 0.0,
            math.log1p(max(lag_h, 0.0)),
            1.0 if lag_h < 0 else 0.0,
        ]

    def candidates(self, spec: SystemSpec) -> tuple[list[dict], list[dict], list[tuple[int, int]]]:
        txns = [t for t in self.store.ledger.values() if t["direction"] == spec.direction and t["rail"] == spec.rail]
        recs = sorted(self.records(spec), key=lambda r: r["time"])
        times = [r["time"] for r in recs]
        pairs = []
        for i, t in enumerate(txns):
            lo = bisect.bisect_left(times, t["created_at"] + spec.window[0])
            hi = bisect.bisect_right(times, t["created_at"] + spec.window[1])
            pairs.extend((i, j) for j in range(lo, hi))
        return txns, recs, pairs

    # ------------------------------------------------------------------- train
    def fit(self) -> "Linker":
        for spec in SPECS:
            txns, recs, pairs = self.candidates(spec)
            if not pairs:
                continue
            X = np.array([self.features(spec, txns[i], recs[j]) for i, j in pairs])
            model = self.train(spec, X, pairs)
            probs = model.predict_proba(X)[:, 1] if model is not None else X[:, 0] * X[:, 5]
            self.assign(spec, txns, recs, pairs, X, probs)
        return self

    def train(self, spec: SystemSpec, X: np.ndarray, pairs: list[tuple[int, int]]):
        anchor = (X[:, 0] == 1) & (X[:, 5] == 1)
        anchor_txn = {pairs[k][0] for k in np.flatnonzero(anchor)}
        anchor_rec = {pairs[k][1] for k in np.flatnonzero(anchor)}
        pos_idx = list(np.flatnonzero(anchor))
        neg_idx = [k for k, (i, j) in enumerate(pairs) if not anchor[k] and (i in anchor_txn or j in anchor_rec)]
        self.training_stats[spec.key] = dict(candidate_pairs=len(pairs), easy_matches=len(pos_idx),
                                             known_non_matches=len(neg_idx))
        if len(pos_idx) < 5 or len(neg_idx) < 5:
            return None
        rows, labels = [X[k] for k in neg_idx], [0] * len(neg_idx)
        for k in pos_idx:
            rows.append(X[k])
            labels.append(1)
            # Hide the reference, the way a customer who didn't type it would look.
            for style in ("blank", "invoice", "prefix", "typo"):
                v = X[k].copy()
                v[0] = 0.0
                v[1] = {"blank": 0.0, "invoice": 0.0, "prefix": self.rng.uniform(0.6, 0.75), "typo": 0.85}[style]
                v[2] = 1.0 if style == "invoice" else 0.0
                rows.append(v)
                labels.append(1)
            # Right reference, wrong amount (customer typed the amount wrong).
            v = X[k].copy()
            v[5], v[6], v[7] = 0.0, self.rng.uniform(0.01, 2.3), 0.0
            rows.append(v)
            labels.append(1)
            # No reference at all, but a bank fee was shaved off the amount.
            v = X[k].copy()
            v[0] = v[1] = v[2] = 0.0
            v[5], v[6], v[7] = 0.0, self.rng.uniform(0.00002, 0.02), 1.0
            rows.append(v)
            labels.append(1)
        model = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000))
        model.fit(np.array(rows), np.array(labels))
        self.models[spec.key] = model
        return model

    def assign(self, spec: SystemSpec, txns, recs, pairs, X, probs) -> None:
        order = np.argsort(-probs)
        used_t, used_r = set(), set()
        best_rejected: dict[int, int] = {}
        for k in order:
            i, j = pairs[k]
            if probs[k] < THRESHOLD:
                best_rejected.setdefault(i, k)
                continue
            if i in used_t or j in used_r:
                continue
            used_t.add(i)
            used_r.add(j)
            txn, rec = txns[i], recs[j]
            self.links[txn["txn_id"]] = Link(txn["txn_id"], spec.system, rec["ref"], float(probs[k]),
                                             self.reasons(spec, txn, rec, X[k]))
            self.by_ref[(spec.system, rec["ref"])] = txn["txn_id"]
        # Leftovers pass: an unmatched payment and an unmatched record from the same account,
        # each the other's only option, are almost certainly the same money with a wrong amount.
        left_t: dict[int, list[int]] = {}
        left_r: dict[int, list[int]] = {}
        for k, (i, j) in enumerate(pairs):
            if i not in used_t and j not in used_r and X[k][4] == 1 and X[k][9] == 0:
                left_t.setdefault(i, []).append(k)
                left_r.setdefault(j, []).append(k)
        for i, ks in left_t.items():
            if len(ks) != 1 or len(left_r[pairs[ks[0]][1]]) != 1:
                continue
            k = ks[0]
            j = pairs[k][1]
            used_t.add(i)
            used_r.add(j)
            txn, rec = txns[i], recs[j]
            reasons = self.reasons(spec, txn, rec, X[k]) + [
                "Only unmatched payment from this account at the time — please confirm"]
            self.links[txn["txn_id"]] = Link(txn["txn_id"], spec.system, rec["ref"], max(float(probs[k]), 0.6),
                                             reasons)
            self.by_ref[(spec.system, rec["ref"])] = txn["txn_id"]
        assigned_refs = {r for (sys_, r) in self.by_ref if sys_ == spec.system}
        for i, txn in enumerate(txns):
            if txn["txn_id"] in self.links:
                continue
            closest = None
            if i in best_rejected:
                k = best_rejected[i]
                rec = recs[pairs[k][1]]
                if rec["ref"] not in assigned_refs:
                    closest = dict(ref=rec["ref"], confidence=float(probs[k]), amount=rec["amount"],
                                   reasons=self.reasons(spec, txn, rec, X[k]))
            self.links[txn["txn_id"]] = Link(txn["txn_id"], spec.system, None, 0.0, [], closest)

    # ----------------------------------------------------------------- explain
    def reasons(self, spec: SystemSpec, txn: dict, rec: dict, f) -> list[str]:
        out = []
        _, kind = ref_similarity(txn["txn_id"][3:], rec["text"])
        if f[0]:
            out.append("Reference contains the transaction ID")
        elif kind == "typo":
            out.append("Reference is the transaction ID with a typo")
        elif kind == "prefix":
            out.append("Reference contains the start of the transaction ID")
        if f[2]:
            out.append(f"Reference mentions invoice {txn['invoice_id']}")
        if f[3] >= 0.5 and spec.key != "gateway":
            out.append("Name matches " + ("the customer" if spec.direction == "in" else "the supplier"))
        if f[4]:
            out.append({"bank_in": "Sent from the customer's bank account on file",
                        "bank_out": "Same destination account you instructed",
                        "gateway": "Same customer email",
                        "wallet_in": "Same phone number as the customer",
                        "wallet_out": "Same phone number you paid"}[spec.key])
        diff = round(txn["amount"] - rec["amount"], 2)
        if f[5]:
            out.append("Same amount")
        elif f[7]:
            out.append(f"{money(diff)} less than invoiced — looks like an NIP transfer charge")
        else:
            out.append(f"Amount differs: {money(rec['amount'])} vs {money(txn['amount'])} expected")
        lag_h = (rec["time"] - txn["created_at"]).total_seconds() / 3600
        if spec.key == "bank_in":
            out.append(f"Arrived {_humanize_hours(lag_h)} after checkout")
        return out

    # ------------------------------------------------------------------ lookup
    def link_for(self, txn_id: str) -> Link | None:
        return self.links.get(txn_id)

    def txn_for(self, system: str, ref: str) -> str | None:
        return self.by_ref.get((system, ref))


def _humanize_hours(h: float) -> str:
    if h < 1:
        return f"{max(int(h * 60), 1)} min"
    if h < 48:
        return f"{h:.0f} h"
    return f"{h / 24:.1f} days"

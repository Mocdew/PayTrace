"""How long payments normally take, learned from the business's own history.

Stage 2 uses simple percentiles per route. Stage 4 replaces this with a proper
prediction model ("is it actually late?").
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .linking import Linker
from .store import Store


@dataclass
class Expect:
    p50_h: float
    p90_h: float
    n: int


def _stage_time(events: list[dict], stage: str):
    return next((e["at"] for e in events if e["stage"] == stage), None)


class Timing:
    def __init__(self, store: Store, linker: Linker):
        samples: dict[tuple[str, str], list[float]] = {}

        def add(route: str, key: str, hours: float) -> None:
            if hours >= 0:
                samples.setdefault((route, key), []).append(hours)
                samples.setdefault((route, "*"), []).append(hours)

        for txn in store.ledger.values():
            link = linker.link_for(txn["txn_id"])
            if not link or not link.ref:
                continue
            if txn["rail"] == "bank" and txn["direction"] == "out":
                evs = store.events_for("bank", link.ref)
                sent, done = _stage_time(evs, "sent_to_network"), _stage_time(evs, "credited_at_beneficiary")
                if sent and done:
                    add("bank_out", txn["dest_bank"], (done - sent).total_seconds() / 3600)
            elif txn["rail"] == "bank":
                line = store.bank[link.ref]
                add("bank_in", line["counterparty_bank"] or "*",
                    (line["booked_at"] - txn["created_at"]).total_seconds() / 3600)
            elif txn["rail"] == "gateway":
                evs = store.events_for("gateway", link.ref)
                cap, paid = _stage_time(evs, "captured"), _stage_time(evs, "paid_out")
                if cap and paid:
                    add("gateway_payout", "*", (paid - cap).total_seconds() / 3600)
            else:
                evs = store.events_for("wallet", link.ref)
                start, done = _stage_time(evs, "initiated"), _stage_time(evs, "completed")
                if start and done:
                    add("wallet", "*", (done - start).total_seconds() / 3600)

        self.table = {k: Expect(float(np.percentile(v, 50)), float(np.percentile(v, 90)), len(v))
                      for k, v in samples.items() if len(v) >= 5}

    def expect(self, route: str, key: str | None = None) -> Expect | None:
        return self.table.get((route, key or "*")) or self.table.get((route, "*"))

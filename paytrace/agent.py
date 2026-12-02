"""The investigator agent.

Given a transaction ID (or a provider reference, invoice, amount or name), it
works the case the way a payments specialist would:

1. look the payment up in the business's books
2. find the matching record at the right provider (using the linking model)
3. follow the money: payouts, returns, recalls
4. work out where the money is right now
5. compare with how long such payments normally take
6. diagnose the cause from status codes and context
7. check for other payments for the same bill, and whether the books are right
8. recommend next steps and draft the letter to send

It runs fully offline. Every step is logged so the user can see how it reached
its conclusion.
"""
from __future__ import annotations

import re
from datetime import datetime, time, timedelta

from . import knowledge
from .linking import Linker
from .sim.calendar import add_business_days, is_business_day, next_business_day, processing_start
from .store import Store
from .text import invoice_key, name_check
from .timing import Timing

PROVIDER = {"bank": "Harbor Bank", "gateway": "Gatewise", "wallet": "MoWallet"}
BUSINESS = "Demo Shop"

# location code -> (position on the money map, default tone, money is heading back?)
LOCATIONS = {
    "queued": (0, "info", False), "on_hold": (0, "warn", False), "not_sent": (0, "bad", False),
    "returned": (0, "warn", True), "leaving": (1, "info", False), "in_transit": (1, "info", False),
    "returning": (1, "warn", True), "delivered": (2, "good", False),
    "never_taken": (0, "bad", False), "not_arrived": (0, "info", False), "taken_back": (0, "bad", True),
    "at_gateway": (1, "info", False), "held_at_gateway": (1, "warn", False), "payout_in_transit": (1, "info", False),
    "pending": (1, "info", False), "in_your_bank": (2, "good", False), "in_your_wallet": (2, "good", False),
    "not_found": (0, "bad", False),
}
FAILED = {"not_sent", "never_taken", "taken_back", "returned", "returning", "not_found"}
ARRIVED = {"delivered", "in_your_bank", "in_your_wallet"}
FEES = (10.0, 15.0, 20.0, 25.0)


def money(x: float) -> str:
    return f"-${-x:,.2f}" if x < 0 else f"${x:,.2f}"


def when(dt: datetime) -> str:
    return dt.strftime("%a %d %b, %H:%M")


def day(dt) -> str:
    return dt.strftime("%a %d %b")


def dur(hours: float) -> str:
    if hours < 1:
        return f"{max(round(hours * 60), 1)} min"
    if hours < 36:
        return f"{hours:.0f} hour{'s' if round(hours) != 1 else ''}" if hours >= 10 else f"{hours:.1f} hours"
    return f"{hours / 24:.1f} days" if hours < 240 else f"{hours / 24:.0f} days"


def bank_time(dt: datetime) -> datetime:
    """Banks credit between 08:00 and 19:00 on business days."""
    if is_business_day(dt.date()) and time(8) <= dt.time() < time(19):
        return dt
    d = dt.date() if dt.time() < time(8) and is_business_day(dt.date()) else next_business_day(dt.date())
    return datetime.combine(d, time(10))


def hours_between(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 3600


class Investigator:
    def __init__(self, store: Store | None = None):
        self.store = store or Store()
        self.linker = Linker(self.store).fit()
        self.timing = Timing(self.store, self.linker)

    @property
    def now(self) -> datetime:
        return self.store.now

    # =================================================================== query
    def investigate(self, query: str) -> dict:
        kind, value = self.resolve(query)
        if kind == "txn":
            return dict(type="report", report=self.report(value))
        if kind == "results":
            return dict(type="results", query=query, results=value)
        return dict(type="none", query=query, message=value)

    def resolve(self, query: str):
        q = (query or "").strip()
        s = self.store
        if not q:
            return "none", "Type a transaction ID, provider reference, invoice number, amount or name."
        if q.isdigit() and f"TXN{q}" in s.ledger:  # the number alone works too
            return "txn", f"TXN{q}"
        m = re.fullmatch(r"(?i)txn[\s\-_]*(\d{4,})", q)
        if m:
            txn = f"TXN{m.group(1)}"
            return ("txn", txn) if txn in s.ledger else ("none", f"No payment {txn} in your books.")
        if re.fullmatch(r"(?i)hb\d{10}", q):
            ref = q.upper()
            line = s.bank.get(ref)
            if not line:
                return "none", f"Harbor Bank has no record {ref}."
            if line["kind"] == "payout_in":
                po = re.search(r"po_\w+", line["narration"]).group(0)
                return "results", self.summaries(c_txn for c_txn in self._payout_txns(po))
            target = line["related_ref"] or ref
            txn = self.linker.txn_for("bank", target)
            return ("txn", txn) if txn else ("none", f"{ref} is a bank record that doesn't match any payment in "
                                                     f"your books: {line['narration']} ({money(line['amount'])}).")
        if re.fullmatch(r"(?i)ch_[0-9a-f]+", q):
            txn = self.linker.txn_for("gateway", q.lower())
            return ("txn", txn) if txn else ("none", f"No payment in your books matches Gatewise charge {q}.")
        if re.fullmatch(r"(?i)po_[0-9a-f]+", q):
            txns = list(self._payout_txns(q.lower()))
            return ("results", self.summaries(txns)) if txns else ("none", f"No Gatewise payout {q}.")
        if re.fullmatch(r"(?i)mw\d+", q):
            txn = self.linker.txn_for("wallet", q.upper())
            return ("txn", txn) if txn else ("none", f"No payment in your books matches MoWallet {q.upper()}.")
        m = re.fullmatch(r"(?i)(inv|bill)[\s\-]*(\d+)", q)
        if m:
            inv = f"{m.group(1).upper()}-{m.group(2)}"
            txns = s.ledger_by_invoice.get(inv, [])
            if len(txns) == 1:
                return "txn", txns[0]["txn_id"]
            return ("results", self.summaries(t["txn_id"] for t in txns)) if txns else \
                ("none", f"No payments recorded for {inv}.")
        amount = re.fullmatch(r"\$?\s*([\d,]+(?:\.\d{1,2})?)", q)
        if amount:
            target = float(amount.group(1).replace(",", ""))
            hits = [t for t in s.ledger.values() if abs(t["amount"] - target) <= max(0.01, target * 0.005)]
            hits.sort(key=lambda t: t["created_at"], reverse=True)
            return ("results", self.summaries(t["txn_id"] for t in hits[:40])) if hits else \
                ("none", f"No payments of about {money(target)}.")
        words = q.lower().split()
        parties = [p for p in s.counterparties.values() if all(w in p["name"].lower() for w in words)]
        if parties:
            txns = sorted((t for p in parties for t in s.ledger_by_party[p["id"]]), key=lambda t: t["created_at"],
                          reverse=True)
            return "results", self.summaries(t["txn_id"] for t in txns[:40])
        return "none", f"Nothing found for “{q}”."

    def _payout_txns(self, po: str):
        for c in self.store.charges_by_payout.get(po, []):
            txn = self.linker.txn_for("gateway", c["charge_id"])
            if txn:
                yield txn

    def summaries(self, txn_ids) -> list[dict]:
        out = []
        for t in txn_ids:
            txn = self.store.ledger[t]
            a = self.assess(txn)
            out.append(dict(txn_id=t, created_at=txn["created_at"], direction=txn["direction"], amount=txn["amount"],
                            counterparty=self.store.party(txn)["name"], rail=txn["rail"],
                            invoice_id=txn["invoice_id"], location=a["location"]["headline"],
                            tone=a["location"]["tone"]))
        return out

    # ================================================================== assess
    def assess(self, txn: dict) -> dict:
        """Core analysis of one payment: records, journey, location, timing, cause."""
        s = self.store
        cp = s.party(txn)
        link = self.linker.link_for(txn["txn_id"])
        a = dict(txn=txn, party=cp, link=link, records=[], journey=[], location=None, timing=None, cause=None,
                 late=False, alerts=[], follow=[])
        first = ("Recorded in your books" if txn["direction"] == "out"
                 else f"Customer checked out ({txn['invoice_id']})")
        detail = f"by {txn['created_by']}" if txn["direction"] == "out" else f"chose to pay by {self._rail_name(txn)}"
        a["journey"].append(dict(at=txn["created_at"], system="books", title=first, detail=detail, state="done"))
        if txn["rail"] == "bank" and txn["direction"] == "out":
            self._out_bank(a)
        elif txn["rail"] == "bank":
            self._in_bank(a)
        elif txn["rail"] == "gateway":
            self._gateway(a)
        else:
            self._wallet(a)
        pos, tone, back = LOCATIONS[a["location"]["code"]]
        a["location"].setdefault("tone", tone)
        a["location"].update(position=pos, back=back, nodes=self._nodes(txn))
        if a["location"]["code"] == "delivered" and any(x["code"] == "account_mismatch" for x in a["alerts"]):
            a["location"]["nodes"][2] = "Unknown account"
            a["location"].update(tone="bad", headline=f"Delivered - but not to {cp['name']}'s account on file",
                                 detail=a["location"]["detail"] + " That account may belong to a fraudster.")
            for j in a["journey"]:  # the bank's "credited" is true, but not to the person we meant to pay
                if j["system"] == "bank" and j["title"].startswith(f"Credited to {cp['name']}"):
                    j.update(title=f"Credited to account …{txn['dest_account'][-4:]} at {txn['dest_bank']}",
                             detail=f"not {cp['name']}'s account on file", state="bad")
        a["journey"].sort(key=lambda j: (j["at"] is None, j["at"] or datetime.max))
        return a

    def copy_bills(self, bill_id: str) -> list[str]:
        """Other bills from the same supplier with the same invoice number (a copy or reminder)."""
        bill = self.store.invoices.get(bill_id)
        key = invoice_key(bill.get("supplier_ref")) if bill else ""
        if not key:
            return []
        return [b["id"] for b in self.store.bills_by_party[bill["counterparty_id"]]
                if b["id"] != bill_id and invoice_key(b["supplier_ref"]) == key]

    def _rail_name(self, txn: dict) -> str:
        return {"bank": "bank transfer", "gateway": "card (Gatewise)", "wallet": "mobile money (MoWallet)"}[txn["rail"]]

    def _nodes(self, txn: dict) -> list[str]:
        if txn["direction"] == "out":
            return ["Your wallet" if txn["rail"] == "wallet" else "Your account",
                    "MoWallet" if txn["rail"] == "wallet" else "On the way", "Supplier"]
        middle = {"bank": "Banking network", "gateway": "Gatewise", "wallet": "MoWallet"}[txn["rail"]]
        return ["Customer", middle, "Your wallet" if txn["rail"] == "wallet" else "Your account"]

    def _record(self, a: dict, system: str, ref: str, label: str, amount: float, status: str, at: datetime,
                confidence: float | None = None, reasons: list[str] | None = None) -> None:
        a["records"].append(dict(system=system, provider=PROVIDER[system], ref=ref, label=label, amount=amount,
                                 status=status.replace("_", " "), at=at, confidence=confidence, reasons=reasons or []))

    def _event(self, a: dict, system: str, e: dict, title: str, state: str, detail: str | None = None) -> None:
        a["journey"].append(dict(at=e["at"], system=system, title=title, state=state,
                                 detail=detail or (knowledge.cause(e["code"])["title"] if e["code"] else None)))

    def _late(self, elapsed_h: float, exp) -> bool:
        if not exp:
            return False
        return elapsed_h > max(exp.p90_h * 1.25, exp.p90_h + 1)

    def _timing(self, a: dict, route: str, key: str | None, start: datetime, label: str) -> None:
        exp = self.timing.expect(route, key)
        elapsed = hours_between(start, self.now)
        late = self._late(elapsed, exp)
        a["late"] = late
        if exp:
            norm = f"{label} usually take {dur(exp.p50_h)}; 90% are done within {dur(exp.p90_h)}."
            by = start + timedelta(hours=exp.p90_h)
            if route.startswith("bank"):
                by = bank_time(by)
            a["timing"] = dict(status="late" if late else "on_track", elapsed_h=elapsed, p50_h=exp.p50_h,
                               p90_h=exp.p90_h, expected_by=by,
                               text=(f"It has been {dur(elapsed)}. {norm}" +
                                     ("" if late else f" Expect it by {when(by)}.")))

    def _done_timing(self, a: dict, route: str, key: str | None, start: datetime, end: datetime, label: str) -> None:
        exp = self.timing.expect(route, key)
        took = hours_between(start, end)
        if not exp:
            return
        slow = self._late(took, exp)
        a["timing"] = dict(status="late_done" if slow else "done", elapsed_h=took, p50_h=exp.p50_h, p90_h=exp.p90_h,
                           text=f"Took {dur(took)}. {label} usually take {dur(exp.p50_h)}"
                                f"{' - this one was unusually slow' if slow else ''}.")

    # ---------------------------------------------------------- outgoing bank
    def _out_bank(self, a: dict) -> None:
        s, txn, cp, link = self.store, a["txn"], a["party"], a["link"]
        if not link or not link.ref:
            a["location"] = dict(code="not_found", headline="Harbor Bank has no record of this payment",
                                 detail="It's in your books, but it never reached the bank - it may not have been "
                                        "submitted.")
            a["cause"] = dict(code="not_submitted", title="Never reached the bank",
                              explain="The payment exists in your books only.",
                              fix="Check the bank portal and submit it again.")
            return
        ref, dest, name = link.ref, txn["dest_bank"], cp["name"]
        line = s.bank[ref]
        self._record(a, "bank", ref, "Outgoing transfer", line["amount"], line["status"], line["created_at"],
                     link.confidence, link.reasons)
        evs = s.events_for("bank", ref)
        st = {e["stage"]: e for e in evs}
        titles = {
            "initiated": ("Payment order received by Harbor Bank", "done"),
            "held": ("Paused for a compliance check", "warn"),
            "released": ("Cleared the compliance check", "done"),
            "rejected": ("Rejected by Harbor Bank", "bad"),
            "debited": ("Money left your account", "done"),
            "sent_to_network": (f"Sent to {dest}", "done"),
            "beneficiary_pending": (f"{dest} reported a processing delay", "warn"),
            "credited_at_beneficiary": (f"Credited to {name} at {dest}", "good"),
            "rejected_by_beneficiary": (f"Rejected by {dest}", "bad"),
            "returned": ("Money returned to your account", "warn"),
        }
        for e in evs:
            title, state = titles.get(e["stage"], (e["stage"], "done"))
            self._event(a, "bank", e, title, state)
        returns = s.bank_by_related.get(ref, [])
        for r in returns:
            self._record(a, "bank", r["bank_ref"], "Returned funds", r["amount"], r["status"], r["created_at"])
        code_of = lambda stage: st[stage]["code"] if stage in st else None  # noqa: E731

        if "rejected" in st:
            a["location"] = dict(code="not_sent", headline="Still in your account - the payment was refused",
                                 detail=f"Harbor Bank rejected it on {when(st['rejected']['at'])} before any money moved.")
            a["cause"] = knowledge.cause(code_of("rejected"))
        elif "returned" in st:
            back = returns[0] if returns else None
            fee = round(txn["amount"] - back["amount"], 2) if back else 0
            a["location"] = dict(code="returned", headline="Back in your account",
                                 detail=f"{dest} refused it and {money(back['amount'] if back else txn['amount'])} came "
                                        f"back on {when(st['returned']['at'])}"
                                        + (f" ({money(fee)} return fee kept)." if fee > 0 else "."))
            a["cause"] = knowledge.cause(code_of("rejected_by_beneficiary"))
        elif "rejected_by_beneficiary" in st:
            exp_back = add_business_days(st["rejected_by_beneficiary"]["at"].date(), 3)
            a["location"] = dict(code="returning", headline="Rejected - on its way back to you",
                                 detail=f"{dest} refused it on {when(st['rejected_by_beneficiary']['at'])}. Returns "
                                        f"normally reach you within 1-3 business days (by {day(exp_back)}).")
            a["cause"] = knowledge.cause(code_of("rejected_by_beneficiary"))
            a["journey"].append(dict(at=None, system="bank", title="Money back in your account", state="waiting",
                                     detail=f"expected by {day(exp_back)}"))
        elif "credited_at_beneficiary" in st:
            done = st["credited_at_beneficiary"]["at"]
            a["location"] = dict(code="delivered", headline=f"Delivered to {name}",
                                 detail=f"{dest} credited it to account …{txn['dest_account'][-4:]} on {when(done)}.")
            if "sent_to_network" in st:
                self._done_timing(a, "bank_out", dest, st["sent_to_network"]["at"], done, f"Transfers to {dest}")
            if "held" in st:
                a["follow"].append(f"It was paused for a compliance check on {day(st['held']['at'])}.")
        elif "sent_to_network" in st:
            sent = st["sent_to_network"]["at"]
            self._timing(a, "bank_out", dest, sent, f"Transfers to {dest}")
            a["location"] = dict(code="in_transit", headline=f"Left your account - waiting for {dest}",
                                 detail=f"Sent on {when(sent)}. {dest} hasn't confirmed crediting {name} yet.",
                                 tone="bad" if a["late"] else "info")
            if a["late"]:
                a["cause"] = knowledge.cause("PROCESSING_DELAY" if "beneficiary_pending" in st else "no_confirmation")
            a["journey"].append(dict(
                at=None, system="bank", title=f"Credited to {name} at {dest}", state="late" if a["late"] else "waiting",
                detail=(f"overdue - normally done by {when(a['timing']['expected_by'])}" if a["late"] and a["timing"]
                        else f"expected by {when(a['timing']['expected_by'])}" if a["timing"] else None)))
        elif "held" in st and "released" not in st:
            a["location"] = dict(code="on_hold", headline="Still in your account - on hold",
                                 detail=f"Harbor Bank paused it for a compliance check on {when(st['held']['at'])}.")
            a["cause"] = knowledge.cause("COMPLIANCE_REVIEW")
        elif "debited" in st or "released" in st:
            a["location"] = dict(code="leaving", headline="Leaving your account now",
                                 detail="Harbor Bank is sending it out.")
        else:
            start = processing_start(txn["created_at"])
            if start <= self.now:
                start = self.now
            a["location"] = dict(code="queued", headline="Still in your account - queued at Harbor Bank",
                                 detail=f"Submitted {when(txn['created_at'])} outside banking hours (cut-off is 15:00). "
                                        f"It goes out {when(start)}.")
        # Does the destination match the supplier's account on file? An account the supplier was
        # regularly paid on (2+ other payments) is their previous account, not a red flag.
        other_uses = sum(1 for t in s.ledger_by_party[cp["id"]]
                         if t["txn_id"] != txn["txn_id"] and t["dest_account"] == txn["dest_account"])
        if txn["dest_account"] and txn["dest_account"] != cp["account_no"] and other_uses >= 2:
            a["follow"].append(f"Paid to {name}'s previous account (used for {other_uses} other payments); "
                               f"their account on file has changed since.")
        elif txn["dest_account"] and txn["dest_account"] != cp["account_no"]:
            emailed = "email" in (txn["note"] or "").lower()
            holder = s.name_check.get((dest, txn["dest_account"]))
            check = name_check(name, holder)
            a["alerts"].append(dict(
                code="account_mismatch", tone="bad",
                title="Sent to a different account than the one on file",
                detail=f"You paid account …{txn['dest_account'][-4:]} at {dest}, but {name}'s account on file is "
                       f"…{cp['account_no'][-4:]} at {cp['bank_name']}."
                       + (f" Harbor Bank's name check says that account belongs to {holder}." if check == "no_match"
                          else f" {dest} has no such account." if check == "no_account" else "")
                       + (" The note says the details were changed by email - a classic fraud trick (business "
                          "email compromise)." if emailed else "")))

    # ---------------------------------------------------------- incoming bank
    def _in_bank(self, a: dict) -> None:
        s, txn, cp, link = self.store, a["txn"], a["party"], a["link"]
        if not link or not link.ref:
            self._timing(a, "bank_in", cp["bank_name"], txn["created_at"], "Customer bank transfers")
            a["location"] = dict(code="not_arrived", headline="Not received",
                                 detail="None of your providers has any record of this payment yet.",
                                 tone="bad" if a["late"] else "info")
            if a["late"]:
                a["cause"] = knowledge.cause("not_received")
            if link and link.closest:
                c = link.closest
                a["follow"].append(f"Closest record at Harbor Bank: {c['ref']} ({money(c['amount'])}, "
                                   f"{c['confidence']:.0%} match) - not similar enough to be this payment.")
            a["journey"].append(dict(at=None, system="bank", title="Arrives in your Harbor Bank account",
                                     state="late" if a["late"] else "waiting",
                                     detail=("overdue" if a["late"] else
                                             f"usually by {when(a['timing']['expected_by'])}" if a["timing"] else None)))
            return
        line = s.bank[link.ref]
        self._record(a, "bank", link.ref, "Incoming transfer", line["amount"], line["status"], line["booked_at"],
                     link.confidence, link.reasons)
        for e in s.events_for("bank", link.ref):
            if e["stage"] == "credited":
                self._event(a, "bank", e, "Arrived in your Harbor Bank account", "good",
                            f"{money(line['amount'])} from {line['counterparty_bank']}: “{line['narration']}”")
            elif e["stage"] == "recalled":
                self._event(a, "bank", e, "Pulled back by the customer's bank", "bad")
        for r in s.bank_by_related.get(link.ref, []):
            self._record(a, "bank", r["bank_ref"], "Recall (money taken back)", r["amount"], r["status"],
                         r["booked_at"])
        recalled = any(e["stage"] == "recalled" for e in s.events_for("bank", link.ref))
        if recalled:
            a["location"] = dict(code="taken_back", headline="Taken back by the customer's bank",
                                 detail="It arrived, then the sender's bank recalled it.")
            a["cause"] = knowledge.cause("FRAUD_RECALL")
        else:
            a["location"] = dict(code="in_your_bank", headline="In your Harbor Bank account",
                                 detail=f"Arrived {when(line['booked_at'])} from {line['counterparty_bank']}.")
            self._done_timing(a, "bank_in", line["counterparty_bank"], txn["created_at"], line["booked_at"],
                              "Customer bank transfers")
        diff = round(txn["amount"] - line["amount"], 2)
        if abs(diff) >= 0.01:
            fee = diff in FEES
            a["cause"] = a["cause"] or knowledge.cause("fee_deducted" if fee else "wrong_amount")
            a["alerts"].append(dict(code="amount_mismatch", tone="warn", title="Amount doesn't match the invoice",
                                    detail=f"Received {money(line['amount'])} for {txn['invoice_id']} of "
                                           f"{money(txn['amount'])} - {'short' if diff > 0 else 'over'} by "
                                           f"{money(abs(diff))}" + (" (looks like a bank fee)." if fee else ".")))

    # ---------------------------------------------------------------- gateway
    def _gateway(self, a: dict) -> None:
        s, txn, link = self.store, a["txn"], a["link"]
        if not link or not link.ref:
            a["location"] = dict(code="not_found", headline="Gatewise has no record of this payment",
                                 detail="The customer may have abandoned checkout.")
            return
        ch = s.charges[link.ref]
        self._record(a, "gateway", ch["charge_id"], "Card charge", ch["amount"], ch["status"], ch["created_at"],
                     link.confidence, link.reasons)
        evs = s.events_for("gateway", ch["charge_id"])
        st = {e["stage"]: e for e in evs}
        titles = {"authorized": ("Card authorised", "done"), "captured": ("Card charged", "done"),
                  "declined": ("Card declined", "bad"), "payout_held": ("Payout held for risk review", "warn"),
                  "released": ("Released from review", "done"), "paid_out": ("Included in a payout to you", "done"),
                  "disputed": ("Customer disputed the charge", "warn"),
                  "charged_back": ("Money taken back (chargeback)", "bad")}
        for e in evs:
            if e["stage"] == "paid_out":
                continue  # shown via the payout's own events
            title, state = titles.get(e["stage"], (e["stage"], "done"))
            self._event(a, "gateway", e, title, state)
        po = s.payouts.get(ch["payout_id"]) if ch["payout_id"] else None
        line = s.bank_by_payout.get(po["payout_id"]) if po else None
        if po:
            self._record(a, "gateway", po["payout_id"], f"Payout batch ({po['charge_count']} card payments)",
                         po["amount"], po["status"], po["created_at"])
            for e in s.events_for("gateway", po["payout_id"]):
                if e["stage"] == "payout_created":
                    self._event(a, "gateway", e, f"Added to payout {po['payout_id']}", "done",
                                f"{po['charge_count']} card payments, {money(po['amount'])} in total")
        if line:
            self._record(a, "bank", line["bank_ref"], "Gatewise payout received", line["amount"], line["status"],
                         line["booked_at"])
            for e in s.events_for("bank", line["bank_ref"]):
                self._event(a, "bank", e, "Payout arrived in your Harbor Bank account", "good",
                            f"{money(line['amount'])} - this payment's share is {money(ch['net'])} after the "
                            f"{money(ch['fee'])} card fee")
        cap = st.get("captured")
        if "declined" in st:
            a["location"] = dict(code="never_taken", headline="Payment failed - card declined",
                                 detail="No money was taken from the customer.")
            a["cause"] = knowledge.cause(st["declined"]["code"])
        elif "charged_back" in st:
            reason = st.get("disputed", st["charged_back"])["code"]
            a["location"] = dict(code="taken_back", headline="Taken back from you (chargeback)",
                                 detail=f"The customer disputed it and Gatewise withdrew {money(ch['amount'])} plus a "
                                        f"fee on {when(st['charged_back']['at'])}.")
            a["cause"] = knowledge.cause(f"chargeback_{reason}")
        elif line:
            a["location"] = dict(code="in_your_bank", headline="In your Harbor Bank account",
                                 detail=f"Paid out in batch {po['payout_id']} on {when(line['booked_at'])}: "
                                        f"{money(ch['net'])} after the {money(ch['fee'])} card fee.")
            if cap:
                self._done_timing(a, "gateway_payout", None, cap["at"], line["booked_at"], "Gatewise payouts")
        elif po:
            arrive = datetime.fromisoformat(po["arrival_date"])
            a["location"] = dict(code="payout_in_transit", headline="On its way from Gatewise to your bank",
                                 detail=f"In payout {po['payout_id']}, due in your account on {day(arrive)}.")
            a["journey"].append(dict(at=None, system="bank", title="Payout arrives in your Harbor Bank account",
                                     state="waiting", detail=f"due {day(arrive)}"))
        elif "payout_held" in st and "released" not in st:
            held = st["payout_held"]["at"]
            a["location"] = dict(code="held_at_gateway", headline="Charged, but Gatewise is holding the money",
                                 detail=f"Held for a risk review since {when(held)} ({dur(hours_between(held, self.now))}).")
            a["cause"] = knowledge.cause("RISK_REVIEW")
            a["journey"].append(dict(at=None, system="gateway", title="Released and paid out to you", state="waiting",
                                     detail="usually within 3-7 business days"))
        elif cap:
            base = st["released"]["at"].date() if "released" in st else cap["at"].date()
            due = datetime.combine(add_business_days(base, 1 if "released" in st else 2), time(9))
            late = self.now > due + timedelta(days=1)
            a["late"] = late
            a["location"] = dict(code="at_gateway", headline="Charged - waiting for Gatewise to pay it out",
                                 detail=f"Gatewise pays card payments out two business days later. Expected in your "
                                        f"account on {day(due)}.", tone="bad" if late else "info")
            a["timing"] = dict(status="late" if late else "on_track", expected_by=due,
                               text=f"Payouts normally arrive 2 business days after the charge (by {day(due)}).")
            if late:
                a["cause"] = knowledge.cause("payout_late")
            a["journey"].append(dict(at=None, system="bank", title="Payout arrives in your Harbor Bank account",
                                     state="late" if late else "waiting", detail=f"expected {day(due)}"))
        else:
            a["location"] = dict(code="pending", headline="Card authorised - not yet charged", detail="")
        if "disputed" in st and "charged_back" not in st:
            a["alerts"].append(dict(code="disputed", tone="warn", title="The customer has disputed this charge",
                                    detail=f"Opened {when(st['disputed']['at'])}. Gatewise may take the money back "
                                           f"unless you send evidence."))

    # ----------------------------------------------------------------- wallet
    def _wallet(self, a: dict) -> None:
        s, txn, link = self.store, a["txn"], a["link"]
        out = txn["direction"] == "out"
        if not link or not link.ref:
            a["location"] = dict(code="not_found", headline="MoWallet has no record of this payment",
                                 detail="It may never have been submitted.")
            return
        w = s.wallet[link.ref]
        self._record(a, "wallet", w["wallet_ref"], "Wallet payment", w["amount"], w["status"], w["created_at"],
                     link.confidence, link.reasons)
        evs = s.events_for("wallet", w["wallet_ref"])
        st = {e["stage"]: e for e in evs}
        titles = {"initiated": ("Payment started on MoWallet", "done"),
                  "pending": ("Pending - waiting for network confirmation", "warn"),
                  "completed": ("Delivered to the supplier's wallet" if out else "Received in your MoWallet", "good"),
                  "failed": ("Payment failed", "bad"), "reversed": ("Reversed", "bad")}
        for e in evs:
            title, state = titles.get(e["stage"], (e["stage"], "done"))
            self._event(a, "wallet", e, title, state)
        if "failed" in st:
            a["location"] = dict(code="not_sent" if out else "never_taken",
                                 headline="Payment failed - nothing was sent" if out else "Payment failed",
                                 detail=f"MoWallet refused it on {when(st['failed']['at'])}.")
            a["cause"] = knowledge.cause(st["failed"]["code"])
        elif "reversed" in st:
            a["location"] = dict(code="returned" if out else "taken_back",
                                 headline="Reversed - back in your wallet" if out else "Reversed - money went back to "
                                                                                       "the customer",
                                 detail=f"MoWallet reversed it on {when(st['reversed']['at'])}.")
            a["cause"] = knowledge.cause("AUTO_REVERSAL")
        elif "completed" in st:
            a["location"] = dict(code="delivered" if out else "in_your_wallet",
                                 headline="Delivered to the supplier" if out else "In your MoWallet",
                                 detail=f"Completed {when(st['completed']['at'])}.")
            self._done_timing(a, "wallet", None, st["initiated"]["at"], st["completed"]["at"], "MoWallet payments")
        else:
            start = st["initiated"]["at"]
            self._timing(a, "wallet", None, start, "MoWallet payments")
            elapsed = hours_between(start, self.now)
            a["late"] = elapsed > 0.25
            if a["timing"]:
                a["timing"]["status"] = "late" if a["late"] else "on_track"
                if a["late"]:
                    a["timing"]["text"] = (f"It has been {dur(elapsed)}. MoWallet payments are normally confirmed "
                                           f"within {dur(a['timing']['p90_h'])}.")
            a["location"] = dict(code="pending", headline="Pending on MoWallet",
                                 detail=f"Started {when(start)} and still unconfirmed after {dur(elapsed)}.",
                                 tone="bad" if a["late"] else "info")
            a["cause"] = knowledge.cause("NETWORK_TIMEOUT")
            a["journey"].append(dict(at=None, system="wallet", title="Confirmed by MoWallet",
                                     state="late" if a["late"] else "waiting",
                                     detail="normally within a minute; otherwise completed or reversed within hours"))

    # ================================================================= report
    def report(self, txn_id: str) -> dict:
        s = self.store
        txn = s.ledger[txn_id]
        a = self.assess(txn)
        cp, link, loc = a["party"], a["link"], a["location"]
        inv = s.invoices.get(txn["invoice_id"])
        provider = PROVIDER[txn["rail"]]
        steps = []

        direction = "to" if txn["direction"] == "out" else "from"
        steps.append(dict(title="Looked up the payment in your books",
                          detail=f"{'Outgoing' if txn['direction'] == 'out' else 'Incoming'} {money(txn['amount'])} "
                                 f"{direction} {cp['name']} for {txn['invoice_id']}, created {when(txn['created_at'])} "
                                 f"by {txn['created_by']}, paid by {self._rail_name(txn)}. Your books say "
                                 f"“{txn['internal_status'].replace('_', ' ')}”."))
        if link and link.ref:
            steps.append(dict(title=f"Found it at {provider}",
                              detail=f"Matched {link.ref} with {link.confidence:.0%} confidence: "
                                     + "; ".join(link.reasons) + "."))
        else:
            steps.append(dict(title=f"Searched {provider} - no matching record",
                              detail="Compared every record around that time by reference, name, account, amount "
                                     "and timing. Nothing matched."))
        others = [p for k, p in PROVIDER.items() if k != txn["rail"]]
        if txn["rail"] == "gateway":
            others = ["MoWallet"]
        steps.append(dict(title=f"Ruled out {' and '.join(others)}",
                          detail=f"This payment went by {self._rail_name(txn)}, so they aren't involved."))
        if txn["rail"] == "gateway" and any(r["label"].startswith("Payout") for r in a["records"]):
            po = next(r for r in a["records"] if r["label"].startswith("Payout"))
            bank_line = next((r for r in a["records"] if r["system"] == "bank"), None)
            steps.append(dict(title="Followed the money from Gatewise to Harbor Bank",
                              detail=f"The charge was paid out in batch {po['ref']}"
                                     + (f", which arrived in Harbor Bank as {bank_line['ref']}." if bank_line else
                                        ", which hasn't reached Harbor Bank yet.")))
        steps.append(dict(title="Worked out where the money is now", detail=f"{loc['headline']}. {loc['detail']}"))
        if a["timing"]:
            steps.append(dict(title="Compared with your payment history", detail=a["timing"]["text"]))

        # Other payments for the same bill / invoice - including bills that are copies of it (same supplier
        # invoice number under a different bill number).
        copies = self.copy_bills(txn["invoice_id"]) if txn["direction"] == "out" else []
        siblings = [t for b in [txn["invoice_id"]] + copies for t in s.ledger_by_invoice.get(b, [])
                    if t["txn_id"] != txn_id]
        related = []
        for t in sorted(siblings, key=lambda t: t["created_at"]):
            sa = self.assess(t)
            related.append(dict(txn_id=t["txn_id"], invoice_id=t["invoice_id"], created_at=t["created_at"],
                                created_by=t["created_by"],
                                amount=t["amount"], rail=t["rail"], location=sa["location"]["headline"],
                                tone=sa["location"]["tone"], code=sa["location"]["code"]))
        if txn["direction"] == "out" and related:
            money_left = lambda code: code not in ("not_sent", "returned", "queued", "on_hold", "not_found")  # noqa: E731
            dupes = [r for r in related if money_left(r["code"])]
            if dupes and money_left(loc["code"]):
                d = dupes[0]
                both_landed = d["code"] == "delivered" and loc["code"] == "delivered"
                a["alerts"].insert(0, dict(
                    code="paid_twice", tone="bad", title=f"This bill has been paid twice",
                    detail=(f"{d['txn_id']} for the same {txn['invoice_id']} ({money(d['amount'])})"
                            if d["invoice_id"] == txn["invoice_id"] else
                            f"The supplier sent invoice {inv['supplier_ref']} twice, as {txn['invoice_id']} and "
                            f"{d['invoice_id']}, and both were paid. {d['txn_id']} ({money(d['amount'])})")
                           + f" was also sent on {when(d['created_at'])} by {d['created_by']} - "
                           f"{d['location'][0].lower() + d['location'][1:]}. "
                           + ("Both payments reached the supplier." if both_landed else
                              "Both payments have left your account.")))
        if copies:
            steps.append(dict(title="Looked for copies of this bill",
                              detail=f"{', '.join(copies)} carr{'ies' if len(copies) == 1 else 'y'} the same supplier "
                                     f"invoice number ({inv['supplier_ref']})."))
        steps.append(dict(title=f"Checked for other payments for {txn['invoice_id']}",
                          detail=("None found." if not related else
                                  "; ".join(f"{r['txn_id']} ({money(r['amount'])}, {when(r['created_at'])}): "
                                            f"{r['location']}" for r in related))))

        # Do the books agree with reality?
        books = txn["internal_status"]
        if books == "completed" and loc["code"] in FAILED:
            a["alerts"].append(dict(code="books_wrong", tone="bad", title="Your books are wrong",
                                    detail=f"They mark this as paid, but the money {loc['headline'].lower()}. "
                                           f"{txn['invoice_id']} should be treated as unpaid."))
        elif books == "completed" and loc["code"] not in ARRIVED and txn["direction"] == "out":
            a["alerts"].append(dict(code="books_early", tone="warn", title="Your books say paid - the supplier "
                                                                           "doesn't have it yet",
                                    detail="The bill was marked paid when the money left your account, but it "
                                           "hasn't been credited to the supplier."))
        elif books in ("awaiting_funds", "sent") and loc["code"] in ARRIVED:
            a["alerts"].append(dict(code="books_behind", tone="info", title="Your books haven't caught up",
                                    detail=f"The money has arrived, but your books still say "
                                           f"“{books.replace('_', ' ')}”. {txn['invoice_id']} can be marked paid."))
        books_alerts = [x for x in a["alerts"] if x["code"].startswith("books")]
        steps.append(dict(title="Checked your books against reality",
                          detail=books_alerts[0]["title"] + "." if books_alerts else "They agree."))
        if txn["direction"] == "out" and txn["rail"] == "bank":
            mismatch = any(x["code"] == "account_mismatch" for x in a["alerts"])
            steps.append(dict(title="Checked the destination account",
                              detail="It does NOT match the supplier's account on file." if mismatch
                              else "It matches the supplier's account on file."))

        verdict = self._verdict(a)
        actions, letter = self._plan(a, related)
        if a["cause"]:
            steps.append(dict(title="Diagnosed the cause", detail=a["cause"]["title"] + "."))

        return dict(
            txn_id=txn_id, now=self.now,
            payment=dict(txn_id=txn_id, direction=txn["direction"], amount=txn["amount"], currency=s.currency,
                         rail=txn["rail"], rail_name=self._rail_name(txn), created_at=txn["created_at"],
                         created_by=txn["created_by"], books_status=books, note=txn["note"],
                         invoice=dict(id=inv["id"], amount=inv["amount"], status=inv["status"]) if inv else None,
                         counterparty=dict(id=cp["id"], name=cp["name"], kind=cp["kind"], email=cp["email"],
                                           phone=cp["phone"], bank=cp["bank_name"], account=cp["account_no"]),
                         dest_bank=txn["dest_bank"], dest_account=txn["dest_account"]),
            location=loc, verdict=verdict, timing=a["timing"], cause=a["cause"], alerts=a["alerts"],
            journey=a["journey"], records=a["records"], related=related, follow=a["follow"], steps=steps,
            actions=actions, letter=letter,
        )

    def _verdict(self, a: dict) -> dict:
        loc, cause = a["location"], a["cause"]
        bad = [x for x in a["alerts"] if x["tone"] == "bad"]
        if bad:
            return dict(tone="bad", headline=bad[0]["title"], detail=bad[0]["detail"])
        if loc["code"] in FAILED:
            return dict(tone="bad", headline=cause["title"] if cause else loc["headline"],
                        detail=cause["explain"] if cause else loc["detail"])
        if a["late"]:
            return dict(tone="bad", headline="Late - this is not normal",
                        detail=a["timing"]["text"] if a["timing"] else (cause["explain"] if cause else ""))
        warn = [x for x in a["alerts"] if x["tone"] == "warn"]
        if loc["code"] in ARRIVED:
            if warn:
                return dict(tone="warn", headline=f"Arrived, but: {warn[0]['title'].lower()}", detail=warn[0]["detail"])
            return dict(tone="good", headline="All good - " + ("delivered" if a["txn"]["direction"] == "out"
                                                                else "received"),
                        detail=a["timing"]["text"] if a["timing"] else loc["detail"])
        if loc["code"] in ("on_hold", "held_at_gateway"):
            return dict(tone="warn", headline=cause["title"] if cause else "On hold",
                        detail=cause["explain"] if cause else loc["detail"])
        if loc["code"] == "not_arrived":
            return dict(tone="info", headline="Not here yet - but still within the normal time",
                        detail=(a["timing"]["text"] if a["timing"] else "") +
                               " Don't release goods until it arrives.")
        return dict(tone="info", headline="On its way - nothing to worry about yet",
                    detail=a["timing"]["text"] if a["timing"] else loc["detail"])

    # ============================================================ next steps
    def _plan(self, a: dict, related: list[dict]) -> tuple[list[dict], dict | None]:
        txn, cp, loc, cause = a["txn"], a["party"], a["location"], a["cause"]
        code, alerts = loc["code"], {x["code"]: x for x in a["alerts"]}
        link = a["link"]
        ref = link.ref if link else None
        acts: list[dict] = []
        letter = None
        amt, inv, name = money(txn["amount"]), txn["invoice_id"], cp["name"]

        def act(title, detail="", urgent=False):
            acts.append(dict(title=title, detail=detail, urgent=urgent))

        if "account_mismatch" in alerts:
            act("Call Harbor Bank now and ask them to recall the payment",
                "The faster you act, the better the chance of getting the money back.", urgent=True)
            act(f"Call {name} on a number you already had", "Never use contact details from the email that "
                "changed the bank details.", urgent=True)
            letter = self._letter_recall(txn, cp, ref)
        if "paid_twice" in alerts:
            dupe = next(r for r in related if r["code"] not in ("not_sent", "returned"))
            if dupe["code"] in ("in_transit", "queued", "leaving") or code in ("in_transit", "queued", "leaving"):
                act("Ask Harbor Bank to stop the payment that hasn't landed yet",
                    "If it's still in transit it may be possible to recall it.", urgent=True)
            act(f"Ask {name} to refund the duplicate or treat it as credit")
            letter = letter or self._letter_duplicate(txn, cp, dupe)
        if code == "in_transit":
            if a["late"]:
                act("Ask Harbor Bank to trace the payment", f"Quote reference {ref}.", urgent=True)
                act("Don't send it again", "If it's only delayed, you'd end up paying twice.")
                act(f"Let {name} know it's being traced")
                letter = letter or self._letter_trace(txn, cp, ref, a)
            elif "paid_twice" not in alerts:
                act("Nothing to do - wait", f"Expected by {when(a['timing']['expected_by'])}." if a["timing"] else "")
                act("Don't resend", "It's on its way; resending would pay the bill twice.")
        elif code == "queued":
            act("Nothing to do", loc["detail"])
        elif code == "leaving":
            act("Nothing to do - Harbor Bank is sending it now")
        elif code == "on_hold":
            act("Wait for the compliance check", "Usually cleared within 1-2 business days.")
            act("Call Harbor Bank if it's not cleared in 2 business days")
        elif code in ("not_sent", "returned", "returning"):
            if code == "returning":
                act("Wait for the money to come back", loc["detail"])
            if cause:
                act(cause["fix"])
            if cause and cause["code"] in ("AC01", "AC04"):
                letter = letter or self._letter_details(txn, cp)
            if txn["internal_status"] == "completed":
                act(f"Mark {inv} as unpaid in your books")
        elif code == "delivered" and txn["direction"] == "out" and not acts:
            act(f"Nothing to do - {name} has been paid")
            act("If they say they haven't received it, send them proof", "The letter below has the bank details "
                "they need to find it.")
            letter = letter or self._letter_proof(txn, cp, a)
        elif code == "never_taken":
            act("Don't ship the order", "No money was taken.")
            if cause:
                act(cause["fix"])
        elif code == "taken_back":
            act(f"Treat {inv} as unpaid", "Don't ship (or chase recovery if already shipped).", urgent=True)
            if cause:
                act(cause["fix"])
            if cause and cause["code"].startswith("chargeback"):
                letter = letter or self._letter_gateway(txn, cp, ref, "dispute")
        elif code == "at_gateway":
            if a["late"]:
                act("Contact Gatewise about the missing payout", f"Charge {ref}.", urgent=True)
                letter = letter or self._letter_gateway(txn, cp, ref, "payout_late")
            else:
                act("Nothing to do - Gatewise will pay it out", loc["detail"])
        elif code == "held_at_gateway":
            act("Get your proof of delivery ready", "Gatewise usually asks for it during a risk review.")
            act("Ask Gatewise when the review will finish")
            letter = letter or self._letter_gateway(txn, cp, ref, "held")
        elif code == "payout_in_transit":
            act("Nothing to do - the payout is on its way", loc["detail"])
        elif code == "not_arrived":
            act("Don't release the goods yet", "No provider has received this money.", urgent=a["late"])
            if a["late"]:
                act(f"Ask {name} for their bank's transfer receipt and reference")
                letter = letter or self._letter_customer_missing(txn, cp)
            else:
                act("Wait", a["timing"]["text"] if a["timing"] else "")
        elif code == "pending":
            if a["late"]:
                act("Don't treat it as paid yet", "MoWallet will either complete it or reverse it.", urgent=True)
                act("Contact MoWallet if still pending after a few hours")
                letter = letter or self._letter_wallet(txn, cp, ref)
            else:
                act("Wait a moment - MoWallet usually confirms within a minute")
        elif code in ("in_your_bank", "in_your_wallet") and not acts:
            act("Nothing to do - the money is yours")
        if "amount_mismatch" in alerts:
            act(cause["fix"] if cause else "Ask the customer about the difference")
            letter = letter or self._letter_amount(txn, cp, a)
        if "books_behind" in alerts:
            act(f"Mark {inv} as paid", "Stage 5 will do this automatically.")
        if "disputed" in alerts:
            act("Send Gatewise your evidence (proof of delivery, receipt)", urgent=True)
            letter = letter or self._letter_gateway(txn, cp, ref, "dispute")
        return acts, letter

    # ---------------------------------------------------------------- letters
    def _sign(self) -> str:
        return f"\n\nKind regards,\nAccounts team\n{BUSINESS}"

    def _letter_trace(self, txn, cp, ref, a) -> dict:
        sent = next((j["at"] for j in a["journey"] if j["title"].startswith("Sent to")), txn["created_at"])
        return dict(to="Harbor Bank - Payments Support", subject=f"Trace request: payment {ref}",
                    body=f"Hello,\n\nPlease trace the following outgoing payment. It left our account but the "
                         f"beneficiary has not received it.\n\n"
                         f"  Your reference:      {ref}\n  Amount:              {money(txn['amount'])}\n"
                         f"  Sent:                {when(sent)}\n  Beneficiary:         {cp['name']}\n"
                         f"  Beneficiary bank:    {txn['dest_bank']}\n  Account:             {txn['dest_account']}\n"
                         f"  Our reference:       {txn['txn_id']} / {txn['invoice_id']}\n\n"
                         f"Please confirm with {txn['dest_bank']} whether the funds have been credited. If they "
                         f"cannot be applied, please arrange for them to be returned to our account. We will not "
                         f"resend the payment until we hear from you." + self._sign())

    def _letter_proof(self, txn, cp, a) -> dict:
        done = next((j["at"] for j in a["journey"] if j["title"].startswith("Credited")), None)
        return dict(to=f"{cp['name']} <{cp['email']}>", subject=f"Payment for {txn['invoice_id']} - proof of payment",
                    body=f"Hello,\n\nOur payment for {txn['invoice_id']} was credited to your account. Details to "
                         f"help your bank find it:\n\n  Amount:        {money(txn['amount'])}\n"
                         f"  Credited:      {when(done) if done else '-'}\n  Your bank:     {txn['dest_bank']}\n"
                         f"  Account:       …{txn['dest_account'][-4:]}\n  Reference:     {txn['txn_id']}\n\n"
                         f"Please check with your bank and let us know if you still can't see it." + self._sign())

    def _letter_details(self, txn, cp) -> dict:
        return dict(to=f"{cp['name']} <{cp['email']}>", subject=f"Payment for {txn['invoice_id']} was returned",
                    body=f"Hello,\n\nOur payment of {money(txn['amount'])} for {txn['invoice_id']} was returned by "
                         f"your bank because the account details didn't match.\n\nWe'll call you on the number we "
                         f"have on file to confirm your bank details before paying again. For your security, we "
                         f"never change bank details based on email alone." + self._sign())

    def _letter_recall(self, txn, cp, ref) -> dict:
        return dict(to="Harbor Bank - Fraud Team (URGENT)", subject=f"URGENT: recall request for payment {ref}",
                    body=f"Hello,\n\nWe believe the following payment was sent to a fraudster's account after our "
                         f"supplier's email was impersonated. Please attempt an urgent recall.\n\n"
                         f"  Your reference:   {ref}\n  Amount:           {money(txn['amount'])}\n"
                         f"  Sent:             {when(txn['created_at'])}\n"
                         f"  Paid to:          {txn['dest_bank']}, account {txn['dest_account']}\n"
                         f"  Intended payee:   {cp['name']}, {cp['bank_name']} account {cp['account_no']}\n\n"
                         f"Please contact us as soon as possible." + self._sign())

    def _letter_duplicate(self, txn, cp, dupe) -> dict:
        ref = (self.store.invoices.get(txn["invoice_id"]) or {}).get("supplier_ref") or txn["invoice_id"]
        return dict(to=f"{cp['name']} <{cp['email']}>", subject=f"Duplicate payment for invoice {ref}",
                    body=f"Hello,\n\nWe paid your invoice {ref} twice by mistake:\n\n"
                         f"  {txn['txn_id']}: {money(txn['amount'])} on {when(txn['created_at'])}\n"
                         f"  {dupe['txn_id']}: {money(dupe['amount'])} on {when(dupe['created_at'])}\n\n"
                         f"Please refund one payment, or confirm you'll hold it as credit against our next invoice."
                         + self._sign())

    def _letter_customer_missing(self, txn, cp) -> dict:
        return dict(to=f"{cp['name']} <{cp['email']}>", subject=f"We haven't received your payment for "
                                                                f"{txn['invoice_id']}",
                    body=f"Hello {cp['name'].split()[0]},\n\nThank you for your order {txn['invoice_id']} "
                         f"({money(txn['amount'])}). We haven't received your bank transfer yet.\n\nCould you send "
                         f"us your bank's transfer receipt, including the transaction reference and date? We'll "
                         f"dispatch your order as soon as the payment arrives." + self._sign())

    def _letter_amount(self, txn, cp, a) -> dict:
        got = a["records"][0]["amount"] if a["records"] else 0
        diff = round(txn["amount"] - got, 2)
        return dict(to=f"{cp['name']} <{cp['email']}>", subject=f"Payment for {txn['invoice_id']}",
                    body=f"Hello {cp['name'].split()[0]},\n\nThanks for your payment for {txn['invoice_id']}. We "
                         f"received {money(got)}, but the invoice total is {money(txn['amount'])}.\n\n"
                         + (f"Could you please send the remaining {money(diff)}?" if diff > 0 else
                            f"You overpaid by {money(-diff)} - would you like a refund or a credit?") + self._sign())

    def _letter_gateway(self, txn, cp, ref, kind) -> dict:
        subject = {"held": f"When will charge {ref} be released?", "payout_late": f"Missing payout for charge {ref}",
                   "dispute": f"Evidence for disputed charge {ref}"}[kind]
        ask = {"held": "This charge is held for a risk review. Please tell us what you need from us and when it "
                       "will be paid out. We can provide proof of delivery.",
               "payout_late": "This charge succeeded but hasn't been included in a payout on the usual schedule. "
                              "Please let us know when it will be paid.",
               "dispute": "The customer disputed this charge. The order was genuine; we attach proof of order and "
                          "delivery and ask you to reverse the dispute."}[kind]
        return dict(to="Gatewise Support", subject=subject,
                    body=f"Hello,\n\n{ask}\n\n  Charge:     {ref}\n  Amount:     {money(txn['amount'])}\n"
                         f"  Date:       {when(txn['created_at'])}\n  Customer:   {cp['email']}\n"
                         f"  Order:      {txn['invoice_id']}" + self._sign())

    def _letter_wallet(self, txn, cp, ref) -> dict:
        return dict(to="MoWallet Merchant Support", subject=f"Payment {ref} stuck on pending",
                    body=f"Hello,\n\nPayment {ref} ({money(txn['amount'])}, {when(txn['created_at'])}) from "
                         f"{cp['phone']} has been pending for a long time. Please confirm whether it will complete "
                         f"or be reversed." + self._sign())

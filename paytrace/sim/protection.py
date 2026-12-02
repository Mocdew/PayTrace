"""Stage 3 material for the protection checks.

Planted on top of the Stage 1-2 world, with its own random generator, so that
world (and its demo cases) stays exactly as it was:

* every bill gets the supplier's own invoice number, and some bills arrive twice
  (a copy or reminder under a new bill number) - some of those were paid twice
* proofs of payment that customers sent ("I've paid" receipts): real ones, and
  fakes that were made up, edited, reused or are impossible
* emails asking to change a supplier's bank details: real ones and fraud
* Harbor Bank's name-check register: who really holds each account

The answer key (which bills are copies, which receipts and emails are fake)
goes into the ground-truth database only.
"""
from __future__ import annotations

import random
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING

from . import names

if TYPE_CHECKING:
    from .world import Party, WorldBuilder

FREE_MAIL = ["quickmail.example", "freemail.example", "inboxly.example"]
BANK_NAMES = ["Summit Bank", "Riverside Bank", "Crest Bank", "Pioneer Bank", "Lakeshore Bank"]
CREST_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
FEES = (10.0, 15.0, 20.0, 25.0)


def iso(dt):
    return dt.isoformat(sep=" ", timespec="seconds") if dt else None


def last4(acct: str) -> str:
    return acct[-4:]


def h12(d: datetime) -> str:
    h = d.hour % 12 or 12
    return f"{h}:{d:%M} {'AM' if d.hour < 12 else 'PM'}"


# ------------------------------------------------------------------ receipts
def render_receipt(f: dict) -> str:
    """Print a receipt the way the customer's bank (or MoWallet) lays it out."""
    d, amt = f["sent_at"], f["amount"]
    if f["bank"] == "MoWallet":
        return "\n".join([
            "MoWallet",
            "Payment sent" if f["status"] == "Successful" else "Payment processing",
            "",
            f"To: {f['to_name']} ({f['to_phone']})",
            f"From: {f['from_name']} ({f['from_phone']})",
            f"Amount: ${amt:,.2f}",
            f"Message: {f['reference']}",
            f"Date: {d:%d %b %Y %H:%M}",
            f"Transaction ID: {f['ref']}",
            f"Status: {f['status']}",
        ])
    to_full, frm = f["to_acct"], f["from_acct"]
    if f["bank"] == "Summit Bank":
        return "\n".join([
            "SUMMIT BANK", "Transfer Confirmation", "-" * 34,
            f"Transaction ID:   {f['ref']}",
            f"Date:             {d:%d/%m/%Y %H:%M}",
            f"From:             {f['from_name'].upper()} (****{last4(frm)})",
            f"To:               {f['to_name'].upper()}",
            f"Beneficiary bank: {f['to_bank']}",
            f"Account:          ****{last4(to_full)}",
            f"Amount:           USD {amt:,.2f}",
            f"Reference:        {f['reference']}",
            "Status:           Successful",
        ])
    if f["bank"] == "Riverside Bank":
        return "\n".join([
            "Riverside Bank · Payment receipt", "",
            f"Ref No: {f['ref']}",
            f"Paid on: {d:%b} {d.day}, {d.year} at {h12(d)}",
            f"Payer: {f['from_name']}, acct ending {last4(frm)}",
            f"Payee: {f['to_name']} - {f['to_bank']} {to_full}",
            f"Amount: ${amt:,.2f}",
            f"Description: {f['reference']}",
            "Status: COMPLETED",
        ])
    if f["bank"] == "Crest Bank":
        fee = f.get("fee", 0.0)
        total = f.get("total", round(amt + fee, 2))
        return "\n".join([
            "CREST BANK ONLINE", "Your payment has been sent.", "",
            f"Confirmation #   {f['ref']}",
            f"Sent             {d:%Y-%m-%d %H:%M:%S}",
            f"Sending account  {f['from_name']} ···{last4(frm)}",
            f"Recipient        {f['to_name'].upper()} / {f['to_bank'].upper()} / {to_full}",
            f"Amount           {amt:,.2f} USD",
            f"Fee              {fee:,.2f} USD",
            f"Total debited    {total:,.2f} USD",
            f"Your reference   {f['reference']}",
        ])
    if f["bank"] == "Pioneer Bank":
        return "\n".join([
            "Pioneer Bank - Transfer Receipt", "",
            f"Trans. Ref: {f['ref']}",
            f"Value date: {d:%d-%b-%Y %H:%M}",
            f"Debit account: ****{last4(frm)} ({f['from_name'].upper()})",
            f"Credit account: {to_full} {f['to_bank']} ({f['to_name'].upper()})",
            f"Transfer amount: USD {amt:,.2f}",
            f"Narrative: {f['reference']}",
            "Result: Processed",
        ])
    return "\n".join([  # Lakeshore Bank
        "LAKESHORE BANK", "e-Receipt", "",
        f"Transaction No.: {f['ref']}",
        f"Date/Time: {d.day} {d:%B %Y}, {d:%H:%M}",
        f"From: {f['from_name'].upper()} xxxx{last4(frm)}",
        f"To: {f['to_name'].upper()} ({f['to_bank']}) xxxx{last4(to_full)}",
        f"Amount: ${amt:,.2f}",
        f"Remarks: {f['reference']}",
        "Status: Success",
    ])


# -------------------------------------------------------------------- emails
FRAUD_URGENT = """Hello,

Please be advised that due to an ongoing audit our previous bank account can no longer receive payments. With immediate effect, all payments, including outstanding invoice {bill_ref}, must be sent to our new account:

Bank: {bank}
Account name: {acct_name}
Account number: {acct}

Kindly update your records today and confirm by return email. Our phone lines are currently down, so please reply to this email only.

Regards,
{person}
Accounts Department, {sup}"""

FRAUD_CALM = """Hi,

Just a quick note that we've moved our business banking to {bank}. Could you please use the details below for future payments?

Account name: {acct_name}
Account number: {acct}

If you have any questions, call me directly on {phone}.

Thanks,
{person}
{sup}"""

FRAUD_FREEMAIL = """Dear customer,

Our accounts team is working remotely this month, so please use this email address for anything to do with payments. Our bank details have also changed. Please send invoice {bill_ref} and future payments to:

{bank}
Account name: {acct_name}
Account no: {acct}

This is urgent as the old account will be closed this week.

Best,
{person}
{sup}"""

LEGIT = """Hello,

From {date} we are moving our business account to {bank}. Our new details are:

Bank: {bank}
Account name: {acct_name}
Account number: {acct}

Our old account stays open until the end of the month, so nothing sent there will be lost. Please give us a call on {phone} if you'd like to confirm these details before your next payment.

Best regards,
{person}
{sup}"""

LEGIT_SOON = """Hello,

A reminder that our bank details change from {date}. Please update your records before your next payment run:

Bank: {bank}
Account name: {acct_name}
Account number: {acct}

You can confirm the change with our office on {phone}.

Kind regards,
{person}
{sup}"""

LEGIT_REBRAND = """Hello,

{sup} has rebranded, and our email address has changed to this one. As part of the change we have also moved our banking. Please use these details from now on:

Bank: {bank}
Account name: {acct_name}
Account number: {acct}

Our phone number is unchanged ({phone}) if you'd like to check anything.

Many thanks,
{person}"""


class ProtectionPlanter:
    def __init__(self, w: "WorldBuilder"):
        self.w = w
        self.rng: random.Random = w.rng
        self.now: datetime = w.now
        self.parties = {p.id: p for p in w.customers + w.suppliers}
        self.ledger = {r["txn_id"]: r for r in w.ledger}
        self.bank_rows = {b["bank_ref"]: b for b in w.bank}
        self.wallet_rows = {r["wallet_ref"]: r for r in w.wallet}
        showcase_txns = {c["txn_id"] for c in w.showcase}
        self.showcase_parties = {self.ledger[t]["counterparty_id"] for t in showcase_txns}
        self.showcase_txns = showcase_txns
        self.used_parties: set[str] = set()
        self.bill_truth: list[dict] = []
        self.receipts: list[dict] = []
        self.receipt_truth: list[dict] = []
        self.requests: list[dict] = []
        self.request_truth: list[dict] = []
        self.register: dict[tuple[str, str], str] = {}
        self.showcase: list[dict] = []
        self.sender_refs: set[str] = set()
        self.request_parties: set[str] = set()
        self._pay_idx: dict[str, list[dict]] = {}
        self._pay_n = -1

    def run(self) -> "ProtectionPlanter":
        self.copy_bills()
        self.supplier_refs()
        self.stamp_sender_refs()
        self.plant_receipts()
        self.plant_change_requests()
        self.build_register()
        self.pick_showcase()
        return self

    # ------------------------------------------------------------- helpers
    def payments_for(self, bill_id: str) -> list[dict]:
        if self._pay_n != len(self.w.ledger):
            self._pay_idx, self._pay_n = {}, len(self.w.ledger)
            for r in self.w.ledger:
                self._pay_idx.setdefault(r["invoice_id"], []).append(r)
        return self._pay_idx.get(bill_id, [])

    def eligible_suppliers(self) -> list["Party"]:
        return [s for s in self.w.suppliers if s.habits["rail"] == "bank" and "fixed_amount" not in s.habits
                and s.id not in self.showcase_parties and s.id not in self.used_parties]

    def day_time(self, d: datetime, lo: int = 9, hi: int = 17) -> datetime:
        return datetime.combine(d.date(), time(lo)) + timedelta(minutes=self.rng.uniform(0, (hi - lo) * 60))

    def other_staff(self, who: str) -> str:
        from .world import STAFF
        return self.rng.choice([s for s in STAFF if s != who])

    # ---------------------------------------------------------- copy bills
    def copy_bills(self) -> None:
        w, rng = self.w, self.rng
        bills = [i for i in w.invoices if i["kind"] == "payable"]

        def delivered_once(b) -> str | None:
            pays = self.payments_for(b["id"])
            if len(pays) != 1:
                return None
            tr = w.truth[pays[0]["txn_id"]]
            return pays[0]["txn_id"] if tr["outcome"] == "delivered" and tr["scenario"] == "normal" else None

        def pick(lo: datetime, hi: datetime, need_paid: bool = True):
            ok = {s.id for s in self.eligible_suppliers()}
            pool = [b for b in bills if lo <= b["issued_at"] <= hi and b["counterparty_id"] in ok
                    and (delivered_once(b) if need_paid else not self.payments_for(b["id"]))]
            rng.shuffle(pool)
            return pool

        # 1. Historical copies that were paid a second time.
        for orig in pick(datetime(2026, 7, 1), datetime(2026, 10, 31))[:6]:
            if orig["counterparty_id"] in self.used_parties:
                continue
            sup = self.parties[orig["counterparty_id"]]
            self.used_parties.add(sup.id)
            first = delivered_once(orig)
            issued = self.day_time(orig["issued_at"] + timedelta(days=rng.uniform(4, 12)))
            copy = w.new_bill(sup, orig["amount"], issued)
            self._mark_copy(copy, orig["id"])
            pay_at = w.staff_time(issued + timedelta(days=rng.randint(9, 13), hours=rng.uniform(0, 6)))
            txn = w.pay_supplier(sup, copy, orig["amount"], pay_at, created_by=self.other_staff(self.ledger[first]["created_by"]),
                                 duplicate_of=first, allow_dup=False)
            w.truth[txn]["scenario"] = "duplicate_copy_bill"
            self.ledger[txn] = w.ledger[-1]
            self.bill_truth.append(dict(bill_id=copy, kind="copy_paid_twice", copy_of=orig["id"],
                                        note=f"{txn} paid the copy; {first} had already paid the original"))

        # 2. Recent copies still waiting to be paid (the guard should stop them).
        n = 0
        for orig in pick(datetime(2026, 11, 6), datetime(2026, 11, 24)):
            if n == 3 or orig["counterparty_id"] in self.used_parties:
                continue
            sup = self.parties[orig["counterparty_id"]]
            self.used_parties.add(sup.id)
            issued = min(self.day_time(orig["issued_at"] + timedelta(days=rng.uniform(4, 9))),
                         self.now - timedelta(hours=rng.uniform(3, 30)))
            copy = w.new_bill(sup, orig["amount"], issued)
            self._mark_copy(copy, orig["id"])
            self.bill_truth.append(dict(bill_id=copy, kind="copy_open", copy_of=orig["id"],
                                        note="original already paid; this copy is unpaid"))
            n += 1

        # 3. A copy where neither bill has been paid yet (pay one, not both).
        for orig in pick(datetime(2026, 11, 25), self.now, need_paid=False):
            if orig["counterparty_id"] in self.used_parties:
                continue
            sup = self.parties[orig["counterparty_id"]]
            self.used_parties.add(sup.id)
            issued = min(orig["issued_at"] + timedelta(days=rng.uniform(1, 3)), self.now - timedelta(hours=2))
            copy = w.new_bill(sup, orig["amount"], issued)
            self._mark_copy(copy, orig["id"])
            self.bill_truth.append(dict(bill_id=copy, kind="copy_both_open", copy_of=orig["id"],
                                        note="neither bill paid yet; pay only one"))
            break

        # 4. Hard negatives: two genuine bills for the same amount a few days apart (two orders).
        n = 0
        for orig in pick(datetime(2026, 8, 1), datetime(2026, 10, 31)):
            if n == 4 or orig["counterparty_id"] in self.used_parties:
                continue
            sup = self.parties[orig["counterparty_id"]]
            self.used_parties.add(sup.id)
            issued = self.day_time(orig["issued_at"] + timedelta(days=rng.uniform(2, 8)))
            bill = w.new_bill(sup, orig["amount"], issued)
            pay_at = w.staff_time(issued + timedelta(days=rng.randint(10, 13), hours=rng.uniform(0, 6)))
            txn = w.pay_supplier(sup, bill, orig["amount"], pay_at, force="normal", allow_dup=False)
            self.ledger[txn] = w.ledger[-1]
            self.bill_truth.append(dict(bill_id=bill, kind="same_amount_legit", copy_of=None,
                                        note=f"a second, genuine order for the same amount as {orig['id']}"))
            n += 1

    def _mark_copy(self, bill_id: str, orig_id: str) -> None:
        bill = next(i for i in self.w.invoices if i["id"] == bill_id)
        bill["_copy_of"] = orig_id

    # ------------------------------------------------------- supplier refs
    def supplier_refs(self) -> None:
        rng = self.rng
        by_sup: dict[str, list[dict]] = {}
        for i in self.w.invoices:
            if i["kind"] == "payable":
                by_sup.setdefault(i["counterparty_id"], []).append(i)
        by_id = {i["id"]: i for i in self.w.invoices}
        for sup_id, bills in by_sup.items():
            sup = self.parties[sup_id]
            words = [x for x in sup.name.replace("(", " ").split() if x[0].isalpha()]
            ini = "".join(x[0] for x in words[:2]).upper()
            style = rng.choice(["dash", "slash", "plain", "ini"])
            n = rng.randint(1000, 8000)
            for b in sorted(bills, key=lambda b: b["issued_at"]):
                if "_copy_of" in b:
                    continue
                n += rng.randint(1, 4)
                b["supplier_ref"] = {"dash": f"{ini}-{n}", "slash": f"INV/{b['issued_at']:%Y}/{n:05d}",
                                     "plain": str(n), "ini": f"{ini}{n:05d}"}[style]
        for b in self.w.invoices:
            if "_copy_of" in b:
                ref = by_id[b["_copy_of"]]["supplier_ref"]
                b["supplier_ref"] = rng.choice([ref, ref, f"{ref}-COPY", f"REMINDER {ref}", ref.replace("-", " ")
                                                if "-" in ref else f"{ref} (copy)"])

    # --------------------------------------------------------- sender refs
    def new_sender_ref(self, bank: str, d: datetime, rng=None) -> str:
        rng = rng or self.rng
        digits = lambda k: "".join(rng.choices("0123456789", k=k))  # noqa: E731
        while True:
            ref = {"Summit Bank": lambda: "SMB" + digits(9),
                   "Riverside Bank": lambda: f"RVB{d:%y%m%d}{digits(5)}",
                   "Crest Bank": lambda: f"CRT-{''.join(rng.choices(CREST_CHARS, k=4))}-{digits(4)}",
                   "Pioneer Bank": lambda: "PNR" + digits(10),
                   "Lakeshore Bank": lambda: f"LK{d:%Y%m%d}{digits(4)}"}[bank]()
            if ref not in self.sender_refs:
                self.sender_refs.add(ref)
                return ref

    def stamp_sender_refs(self) -> None:
        for txn, sent in self.w.sent_at.items():
            tr = self.w.truth[txn]
            row = self.bank_rows.get(tr["bank_ref"])
            if row and row["kind"] == "transfer_in":
                row["sender_ref"] = self.new_sender_ref(row["counterparty_bank"], sent)

    # ------------------------------------------------------------ receipts
    def bank_fields(self, txn: str) -> dict:
        """The receipt the customer's bank gave them for a real transfer."""
        led, tr = self.ledger[txn], self.w.truth[txn]
        cust = self.parties[led["counterparty_id"]]
        row = self.bank_rows[tr["bank_ref"]]
        from .world import HOME_ACCOUNT
        return dict(bank=cust.bank, ref=row["sender_ref"], sent_at=self.w.sent_at[txn], from_name=cust.name,
                    from_acct=cust.account, to_name="Demo Shop", to_bank="Harbor Bank", to_acct=HOME_ACCOUNT,
                    amount=led["amount"] if tr["scenario"] == "short_paid" else row["amount"],
                    reference=self.w.sent_ref[txn], fee=0.0)

    def wallet_fields(self, txn: str) -> dict:
        led, tr = self.ledger[txn], self.w.truth[txn]
        cust = self.parties[led["counterparty_id"]]
        row = self.wallet_rows[tr["wallet_ref"]]
        from .world import WALLET_NUMBER
        return dict(bank="MoWallet", ref=row["wallet_ref"], sent_at=row["created_at"], from_name=cust.name,
                    from_phone=cust.phone, to_name="Demo Shop", to_phone=WALLET_NUMBER, amount=row["amount"],
                    reference=row["message"] or led["invoice_id"], status="Successful")

    def add_receipt(self, txn: str, fields: dict, kind: str, expect: str, note: str = "",
                    received: datetime | None = None) -> None:
        led = self.ledger[txn]
        if received is None:
            received = fields["sent_at"] + timedelta(hours=self.rng.uniform(0.1, 6))
            received = min(received, self.now - timedelta(minutes=self.rng.uniform(5, 40)))
        self.receipts.append(dict(received_at=received, customer_id=led["counterparty_id"],
                                  invoice_id=led["invoice_id"], channel="wallet" if fields["bank"] == "MoWallet"
                                  else "bank", text=render_receipt(fields), _txn=txn))
        self.receipt_truth.append(dict(kind=kind, expect=expect, txn_id=txn, note=note))

    def new_order(self, cust: "Party", amount: float, rail: str, t: datetime | None = None) -> str:
        """A recent order that the customer says they've paid (nothing ever arrives)."""
        w = self.w
        t = t or self.day_time(self.now - timedelta(days=self.rng.uniform(0.6, 9)), 8, 21)
        t = min(t, self.now - timedelta(hours=3))
        if rail == "bank":
            txn = w.new_order(cust, amount, t, "bank", "never_arrived")
        else:
            from .world import CURRENCY
            w._inv_seq += 1
            inv = f"INV-{w._inv_seq}"
            w.invoices.append(dict(id=inv, kind="receivable", counterparty_id=cust.id, amount=amount,
                                   currency=CURRENCY, issued_at=t, due_at=t + timedelta(days=3)))
            txn = w.txn_id()
            w.ledger_row(txn_id=txn, direction="in", counterparty_id=cust.id, invoice_id=inv, amount=amount,
                         rail="wallet", created_at=t)
            w.set_truth(txn, "never_arrived", "never_arrived", None)
        w.truth[txn]["cause"] = "customer_never_sent"
        self.ledger[txn] = w.ledger[-1]
        return txn

    def plant_receipts(self) -> None:
        w, rng, now = self.w, self.rng, self.now
        from .world import HOME_ACCOUNT
        recent = now - timedelta(days=75)
        in_bank = [t for t, r in self.ledger.items() if r["direction"] == "in" and r["rail"] == "bank"]
        in_wallet = [t for t, r in self.ledger.items() if r["direction"] == "in" and r["rail"] == "wallet"]
        arrived = lambda t: (w.truth[t]["bank_ref"] and self.bank_rows[w.truth[t]["bank_ref"]]["booked_at"]  # noqa: E731
                             and self.bank_rows[w.truth[t]["bank_ref"]]["booked_at"] <= now
                             and w.truth[t]["outcome"] == "delivered")
        used: set[str] = set()

        def take(pool, k):
            pool = [t for t in pool if t not in used and t not in self.showcase_txns]
            rng.shuffle(pool)
            used.update(pool[:k])
            return pool[:k]

        # Genuine bank transfers that have arrived (some short by the sender's bank fee).
        for t in take([t for t in in_bank if w.truth[t]["scenario"] == "normal" and arrived(t)
                       and self.ledger[t]["created_at"] >= recent], 10):
            self.add_receipt(t, self.bank_fields(t), "genuine", "real")
        for t in take([t for t in in_bank if w.truth[t]["scenario"] == "short_paid" and arrived(t)], 3):
            self.add_receipt(t, self.bank_fields(t), "genuine_short", "real",
                             note="their bank deducted a fee, so a little less arrived")
        # Genuine, sent, but not arrived yet (incl. the live Riverside Bank outage).
        transit = [t for t in in_bank if t in w.sent_at and w.sent_at[t] <= now and w.truth[t]["bank_ref"]
                   and self.bank_rows[w.truth[t]["bank_ref"]]["created_at"] > now]
        for t in sorted(transit)[:5]:
            used.add(t)
            self.add_receipt(t, self.bank_fields(t), "in_transit", "wait", note="real; money still on its way")
        # Mobile money: real, still pending, and reversed after the screenshot was taken.
        for t in take([t for t in in_wallet if w.truth[t]["scenario"] == "normal" and w.truth[t]["outcome_at"]
                       and w.truth[t]["outcome_at"] <= now and self.ledger[t]["created_at"] >= recent], 6):
            self.add_receipt(t, self.wallet_fields(t), "wallet_genuine", "real")
        for t in [t for t in in_wallet if w.truth[t]["outcome"] == "delivered" and w.truth[t]["wallet_ref"]
                  and w.truth[t]["outcome_at"] > now][:2]:
            used.add(t)
            self.add_receipt(t, dict(self.wallet_fields(t), status="Processing"), "wallet_pending", "wait",
                             note="real; MoWallet still confirming")
        for t in take([t for t in in_wallet if w.truth[t]["outcome"] == "reversed" and w.truth[t]["outcome_at"]
                       and w.truth[t]["outcome_at"] <= now], 2):
            self.add_receipt(t, self.wallet_fields(t), "wallet_reversed", "fake",
                             note="screenshot taken before MoWallet reversed the payment - no money arrived")

        # Made up: the customer never sent anything.
        never = [t for t in in_bank if w.truth[t]["scenario"] == "never_arrived"
                 and w.truth[t]["cause"] == "customer_never_sent"]
        showcase_never = [t for t in never if t in self.showcase_txns]
        others = sorted((t for t in never if t not in self.showcase_txns), key=lambda t: self.ledger[t]["created_at"])
        for t in showcase_never + others[-6:]:
            used.add(t)
            led = self.ledger[t]
            cust = self.parties[led["counterparty_id"]]
            claimed = min(led["created_at"] + timedelta(hours=rng.uniform(0.3, 5)), now - timedelta(hours=2))
            if t in self.showcase_txns:
                claimed = led["created_at"] + timedelta(hours=1.2)
            f = dict(bank=cust.bank, ref=self.new_sender_ref(cust.bank, claimed), sent_at=claimed,
                     from_name=cust.name, from_acct=cust.account, to_name="Demo Shop", to_bank="Harbor Bank",
                     to_acct=HOME_ACCOUNT, amount=led["amount"], reference=t if rng.random() < .6 else led["invoice_id"])
            self.add_receipt(t, f, "fabricated", "fake", note="no such payment was ever sent")

        # Edited: a real transfer for less, with the amount changed to the full invoice.
        for t in take([t for t in in_bank if w.truth[t]["scenario"] == "wrong_amount" and arrived(t)
                       and self.bank_rows[w.truth[t]["bank_ref"]]["amount"] < self.ledger[t]["amount"] - 1
                       and round(self.ledger[t]["amount"] - self.bank_rows[w.truth[t]["bank_ref"]]["amount"], 2)
                       not in FEES], 5):
            real = self.bank_rows[w.truth[t]["bank_ref"]]["amount"]
            self.add_receipt(t, dict(self.bank_fields(t), amount=self.ledger[t]["amount"]), "edited_amount", "fake",
                             note=f"real transfer was ${real:,.2f}; receipt edited to the invoice amount")

        # Reused: an old real receipt sent again for a new order (own, and someone else's).
        donors = take([t for t in in_bank if w.truth[t]["scenario"] == "normal" and arrived(t)
                       and self.ledger[t]["created_at"] < now - timedelta(days=20)], 5)
        for k, d in enumerate(donors):
            old = self.bank_fields(d)
            if k < 3:  # the same customer reuses their own old receipt
                cust = self.parties[self.ledger[d]["counterparty_id"]]
                amount = old["amount"] if k != 2 else round(old["amount"] * rng.uniform(1.3, 2.5), 2)
                t = self.new_order(cust, amount, "bank")
                f = dict(old) if k == 0 else dict(old, sent_at=self.ledger[t]["created_at"] + timedelta(
                    hours=rng.uniform(0.3, 3)), reference=t, amount=amount)
                kind = "reused_own"
                note = f"real receipt for {self.ledger[d]['invoice_id']} ({d}) sent again" + (
                    "" if k == 0 else ", with the date and reference changed" + (" and the amount" if k == 2 else ""))
            else:  # someone else's receipt
                pool = [c for c in w.customers if c.habits["rail"] == "bank"
                        and c.id != self.ledger[d]["counterparty_id"]]
                cust = rng.choice(pool)
                t = self.new_order(cust, old["amount"], "bank")
                f = dict(old, reference=t)
                if k == 4:
                    f["sent_at"] = self.ledger[t]["created_at"] + timedelta(hours=rng.uniform(0.3, 3))
                kind = "reused_other"
                note = f"another customer's real receipt ({d}, {self.parties[self.ledger[d]['counterparty_id']].name})"
            self.add_receipt(t, f, kind, "fake", note=note,
                             received=min(self.ledger[t]["created_at"] + timedelta(hours=rng.uniform(3, 20)),
                                          now - timedelta(minutes=rng.uniform(10, 90))))

        # Mobile money receipts for payments MoWallet never saw.
        for c in rng.sample([c for c in w.customers if c.habits["rail"] == "wallet"], 2):
            amount = round(min(max(rng.lognormvariate(4.3, 0.6), 8), 600), 2)
            t = self.new_order(c, amount, "wallet")
            from .world import WALLET_NUMBER
            f = dict(bank="MoWallet", ref="MW" + "".join(rng.choices("0123456789", k=9)),
                     sent_at=self.ledger[t]["created_at"] + timedelta(minutes=rng.uniform(2, 50)), from_name=c.name,
                     from_phone=c.phone, to_name="Demo Shop", to_phone=WALLET_NUMBER, amount=amount, reference=t,
                     status="Successful")
            self.add_receipt(t, f, "wallet_fabricated", "fake", note="MoWallet has no such payment")

        # Impossible receipts: something on them can't be true.
        def cust_at(*banks):
            pool = [c for c in w.customers if c.bank in banks and c.habits["rail"] == "bank" and c.id not in
                    self.used_parties]
            c = rng.choice(pool)
            self.used_parties.add(c.id)
            return c

        def fake(c, flaw, **kw):
            amount = round(min(max(rng.lognormvariate(5.2, 0.7), 20), 3000), 2)
            t = self.new_order(c, amount, "bank")
            sent = self.ledger[t]["created_at"] + timedelta(hours=rng.uniform(0.3, 4))
            f = dict(bank=c.bank, ref=self.new_sender_ref(c.bank, sent), sent_at=sent, from_name=c.name,
                     from_acct=c.account, to_name="Demo Shop", to_bank="Harbor Bank", to_acct=HOME_ACCOUNT,
                     amount=amount, reference=t, fee=0.0)
            f.update(kw.get("fields", {}))
            for k, fn in kw.get("compute", {}).items():
                f[k] = fn(f)
            rec = None
            if f["sent_at"] > now:
                rec = now - timedelta(minutes=rng.uniform(30, 180))
            self.add_receipt(t, f, f"impossible_{flaw}", "fake", note=kw["note"], received=rec)

        c = cust_at("Summit Bank")
        fake(c, "wrong_format", compute={"ref": lambda f: "PNR" + "".join(rng.choices("0123456789", k=10))},
             note="a Summit Bank receipt with a Pioneer Bank-style transaction ID")
        c = cust_at("Riverside Bank", "Crest Bank", "Pioneer Bank")
        wrong = HOME_ACCOUNT[:-2] + HOME_ACCOUNT[-1] + HOME_ACCOUNT[-2]
        fake(c, "wrong_payee", fields={"to_acct": wrong}, note=f"paid to account {wrong}, not Demo Shop's")
        c = cust_at("Summit Bank", "Pioneer Bank", "Crest Bank")
        fake(c, "future_date", compute={"sent_at": lambda f: now + timedelta(hours=rng.uniform(20, 40))},
             note="dated tomorrow")
        c = cust_at("Riverside Bank", "Lakeshore Bank")
        fake(c, "id_date_mismatch",
             compute={"ref": lambda f: self.new_sender_ref(f["bank"], f["sent_at"] - timedelta(days=rng.randint(3, 9)))},
             note="the date inside the transaction ID doesn't match the date on the receipt")
        c = cust_at("Crest Bank")
        fake(c, "totals", fields={"fee": 1.50}, compute={"total": lambda f: round(f["amount"] + 15.0, 2)},
             note="amount + fee doesn't equal the total debited")

        order = sorted(range(len(self.receipts)), key=lambda k: self.receipts[k]["received_at"])
        self.receipts = [self.receipts[k] for k in order]
        self.receipt_truth = [self.receipt_truth[k] for k in order]
        for k, (r, tr) in enumerate(zip(self.receipts, self.receipt_truth)):
            r["id"] = tr["receipt_id"] = f"RCP-{4001 + k}"

    # ----------------------------------------------------- change requests
    def person(self) -> str:
        return f"{self.rng.choice(names.FIRST)} {self.rng.choice(names.LAST)}"

    def lookalike(self, domain: str) -> str:
        label, rest = domain.split(".", 1)
        options = []
        digits = "".join(ch for ch in label if ch.isdigit())
        letters = label.rstrip("0123456789")
        if digits:
            options.append(f"{letters}-{digits}.{rest}")
        options.append(f"{label}.{rest.replace('.com', '.co')}")
        for a, b in (("m", "rn"), ("l", "1"), ("o", "0"), ("i", "1")):
            if a in label:
                options.append(f"{label.replace(a, b, 1)}.{rest}")
                break
        options.append(f"{label}{rest.split('.')[0]}.{rest.split('.', 1)[1]}")
        return self.rng.choice(options)

    def mule_name(self, sup: "Party") -> str:
        if self.rng.random() < 0.6:
            return self.person().upper()
        first = sup.name.split()[0].upper()
        return f"{first} {self.rng.choice(['TRADING SERVICES', 'GLOBAL VENTURES', 'HOLDINGS LTD'])}"

    def holder(self, name: str) -> str:
        base = name.split("(")[0].strip().upper()
        if self.rng.random() < 0.3:
            for suffix in (" LLC", " LTD", " INC", " & CO"):
                if base.endswith(suffix):
                    return base[: -len(suffix)]
        return base

    def open_bill(self, sup: "Party") -> dict | None:
        bills = [i for i in self.w.invoices if i["counterparty_id"] == sup.id and i["kind"] == "payable"
                 and i["issued_at"] <= self.now and not self.payments_for(i["id"])]
        return max(bills, key=lambda b: b["amount"]) if bills else None

    def add_request(self, sup: "Party", received: datetime, tactic: str, kind: str, status: str = "new",
                    bank: str | None = None, acct: str | None = None) -> dict:
        rng, w = self.rng, self.w
        domain = sup.email.split("@")[1]
        bank = bank or rng.choice([b for b in BANK_NAMES if b != sup.bank])
        acct = acct or w.account_no()
        person = self.person()
        bill = self.open_bill(sup)
        bill_ref = bill["supplier_ref"] if bill else "the latest invoice"
        acct_name = sup.name.split("(")[0].strip()
        fields = dict(sup=sup.name, bank=bank, acct=acct, acct_name=acct_name, person=person, bill_ref=bill_ref,
                      phone=sup.phone, date=f"{(received + timedelta(days=rng.randint(1, 7))):%d %B}")
        if kind == "fraud":
            holder = self.mule_name(sup)
            if tactic == "compromised_close":
                holder = f"{sup.name.split()[0].upper()} {sup.name.split()[1].upper()} GROUP"
            fields["phone"] = w.phone()
            sender = {"lookalike_urgent": f"accounts@{self.lookalike(domain)}",
                      "lookalike_calm": f"accounts@{self.lookalike(domain)}",
                      "compromised_mule": sup.email, "compromised_close": sup.email,
                      "freemail": f"{domain.split('.')[0]}.accounts@{rng.choice(FREE_MAIL)}",
                      "spoof_domain": f"billing@{domain.split('.')[0]}-payments.example.net"}[tactic]
            body = {"lookalike_urgent": FRAUD_URGENT, "lookalike_calm": FRAUD_CALM, "compromised_mule": FRAUD_CALM,
                    "compromised_close": FRAUD_URGENT, "freemail": FRAUD_FREEMAIL, "spoof_domain": FRAUD_URGENT}[tactic]
            subject = rng.choice(["Updated bank details - action required", "Change of bank account",
                                  "URGENT: new payment details", "Our new bank details"])
        else:
            holder = acct_name.upper()
            if tactic == "legit_trading_name":
                holder = f"{sup.name.split()[0].upper()} {sup.name.split()[1].upper()} HOLDINGS"
            sender = sup.email
            body = LEGIT
            if tactic == "legit_soon":
                body = LEGIT_SOON
            if tactic == "legit_rebrand":
                slug = "".join(ch for ch in sup.name.split("(")[0].lower() if ch.isalpha())
                sender, body = f"accounts@{slug}.example.com", LEGIT_REBRAND
            subject = rng.choice(["Change of bank details", "New bank details from " + fields["date"],
                                  "Updated payment information"])
        self.register[(bank, acct)] = holder
        req = dict(received_at=received, supplier_id=sup.id, from_name=f"{person} | {acct_name}", from_email=sender,
                   subject=subject, body=body.format(**fields), new_bank=bank, new_account=acct,
                   account_name=acct_name, status=status)
        self.requests.append(req)
        self.request_truth.append(dict(kind=kind, tactic=tactic))
        return req

    def plant_change_requests(self) -> None:
        w, rng, now = self.w, self.rng, self.now
        # The emails behind the fraud and bank changes already in the payment history.
        for txn, tr in w.truth.items():
            if tr["scenario"] not in ("bec_fraud", "legit_bank_change"):
                continue
            led = self.ledger[txn]
            sup = self.parties[led["counterparty_id"]]
            received = w.staff_time(led["created_at"] - timedelta(days=rng.uniform(1, 5)))
            if tr["scenario"] == "bec_fraud":
                tactic = "lookalike_urgent" if txn in self.showcase_txns or rng.random() < .5 else "compromised_mule"
                self.add_request(sup, received, tactic, "fraud", status="acted_on", bank=led["dest_bank"],
                                 acct=led["dest_account"])
            else:
                self.add_request(sup, received, "legit", "legit", status="acted_on", bank=led["dest_bank"],
                                 acct=led["dest_account"])
            self.request_parties.add(sup.id)
        # New, unhandled requests in the inbox.
        tactics = ([("fraud", t) for t in ["lookalike_urgent", "lookalike_urgent", "lookalike_calm", "compromised_mule",
                                            "compromised_close", "freemail", "freemail", "spoof_domain",
                                            "lookalike_urgent"]]
                   + [("legit", t) for t in ["legit", "legit", "legit", "legit_soon", "legit_rebrand",
                                             "legit_trading_name", "legit"]])
        rng.shuffle(tactics)
        sups = [s for s in w.suppliers if s.id not in self.showcase_parties and s.id not in self.request_parties]
        rng.shuffle(sups)
        sups.sort(key=lambda s: self.open_bill(s) is None)  # fraudsters like suppliers with a bill due
        times = sorted(now - timedelta(days=rng.uniform(0.05, 16)) for _ in tactics)
        for (kind, tactic), t in zip(tactics, times):
            sup = sups.pop(0) if kind == "fraud" else sups.pop()
            self.request_parties.add(sup.id)
            received = min(self.day_time(t, 7, 19), now - timedelta(minutes=rng.uniform(5, 50)))
            self.add_request(sup, received, tactic, kind)
        order = sorted(range(len(self.requests)), key=lambda k: self.requests[k]["received_at"])
        self.requests = [self.requests[k] for k in order]
        self.request_truth = [self.request_truth[k] for k in order]
        for k, (r, tr) in enumerate(zip(self.requests, self.request_truth)):
            r["id"] = tr["request_id"] = f"CHG-{201 + k}"

    # ------------------------------------------------------------ register
    def build_register(self) -> None:
        from .world import HOME_ACCOUNT, HOME_BANK
        reg = self.register
        reg[(HOME_BANK, HOME_ACCOUNT)] = "DEMO SHOP"
        for p in self.w.customers + self.w.suppliers:
            reg.setdefault((p.bank, p.account), self.holder(p.name))
        for r in self.w.ledger:  # earlier accounts suppliers were really paid on
            if r["direction"] == "out" and r["rail"] == "bank":
                scen = self.w.truth[r["txn_id"]]["scenario"]
                if scen not in ("bec_fraud", "account_typo"):
                    reg.setdefault((r["dest_bank"], r["dest_account"]), self.holder(self.parties[r["counterparty_id"]].name))
                elif scen == "bec_fraud":
                    reg.setdefault((r["dest_bank"], r["dest_account"]), self.mule_name(self.parties[r["counterparty_id"]]))

    # ------------------------------------------------------------ showcase
    def pick_showcase(self) -> None:
        w, now = self.w, self.now
        sc = self.showcase
        by_id = {i["id"]: i for i in w.invoices}
        name = lambda pid: self.parties[pid].name  # noqa: E731

        def bill_case(bill_id, title, answer):
            b = by_id[bill_id]
            sc.append(dict(feature="pay", ref=bill_id, title=title, answer=answer,
                           story=f"{name(b['counterparty_id'])} sent bill {b['supplier_ref']} for ${b['amount']:,.2f} "
                                 f"on {b['issued_at']:%d %b}. Should you pay it?"))

        copy_open = next((b for b in self.bill_truth if b["kind"] == "copy_open"), None)
        if copy_open:
            bill_case(copy_open["bill_id"], "A bill that looks familiar",
                      f"Don't pay: a copy of {copy_open['copy_of']}, which is already paid")
        for t, title, answer in [
                ("Paid the same bill twice", "A bill a colleague already paid",
                 "Don't pay: already sent twice (the first payment is stuck, then it was resent)"),
                ("Sent this morning (not late)", "A bill paid this morning",
                 "Don't pay again: the payment sent this morning is on schedule"),
                ("Books say paid, money came back", "A bill your books say is paid",
                 "Pay again once the account details are fixed: the payment came back (name mismatch)")]:
            case = next((c for c in w.showcase if c["title"] == t), None)
            if case:
                bill_case(self.ledger[case["txn_id"]]["invoice_id"], title, answer)
        both = next((b for b in self.bill_truth if b["kind"] == "copy_both_open"), None)
        if both:
            bill_case(both["bill_id"], "Two bills, same invoice number",
                      f"Pay only one: the same invoice as {both['copy_of']}, neither paid yet")
        flagged = {b["bill_id"] for b in self.bill_truth} | {b["copy_of"] for b in self.bill_truth if b["copy_of"]}
        open_bills = [i for i in w.invoices if i["kind"] == "payable" and i["issued_at"] <= now
                      and not self.payments_for(i["id"]) and i["id"] not in flagged]
        quiet = lambda i: i["counterparty_id"] not in self.request_parties  # noqa: E731
        fixed = sorted((i for i in open_bills if "fixed_amount" in self.parties[i["counterparty_id"]].habits),
                       key=lambda i: not quiet(i))
        if fixed:
            bill_case(fixed[0]["id"], "This month's bill, same as last month",
                      "Safe to pay: a monthly bill, not a copy" + ("" if quiet(fixed[0]) else
                                                                   " (but a fraudulent bank-change email is pending)"))
        plain = [i for i in open_bills if i not in fixed and i["counterparty_id"] not in self.used_parties
                 and quiet(i) and "fixed_amount" not in self.parties[i["counterparty_id"]].habits]
        if plain:
            bill_case(max(plain, key=lambda i: i["issued_at"])["id"], "An ordinary new bill", "Safe to pay")

        def receipt_case(kind, title, txn=None):
            for r, tr in reversed(list(zip(self.receipts, self.receipt_truth))):  # most recent first
                if tr["kind"] == kind and (txn is None or tr["txn_id"] == txn):
                    who = self.parties[r["customer_id"]].name
                    sc.append(dict(feature="receipt", ref=r["id"], title=title,
                                   answer=f"{tr['expect']}: {tr['kind'].replace('_', ' ')} - {tr['note']}".rstrip(" -"),
                                   story=f"{who} sent this proof of payment for {r['invoice_id']} on "
                                         f"{r['received_at']:%d %b, %H:%M}. Can you ship?"))
                    return

        maya = next((c["txn_id"] for c in w.showcase if c["title"] == "Customer insists they paid"), None)
        receipt_case("fabricated", "Customer insists they paid", maya)
        receipt_case("in_transit", "Sent last night, not here yet")
        receipt_case("edited_amount", "Receipt for the full amount")
        receipt_case("reused_other", "A receipt from a new customer")
        receipt_case("impossible_wrong_payee", "A receipt that looks perfect")
        receipt_case("genuine_short", "A real transfer")
        receipt_case("wallet_reversed", "Mobile money screenshot")

        def change_case(tactic, title):
            for r, tr in zip(self.requests, self.request_truth):
                if tr["tactic"] == tactic and r["status"] == "new":
                    sc.append(dict(feature="change", ref=r["id"], title=title,
                                   answer=f"{tr['kind']} ({tr['tactic'].replace('_', ' ')})",
                                   story=f"Email from {r['from_email']} on {r['received_at']:%d %b}: "
                                         f"“{r['subject']}”. Update the supplier's details?"))
                    return

        change_case("lookalike_urgent", "Urgent: new bank details")
        change_case("compromised_mule", "From the supplier's real address")
        change_case("legit", "Supplier moving banks")
        change_case("legit_rebrand", "Rebranded supplier, new bank")

    # --------------------------------------------------------------- write
    def write(self, visible, truth) -> None:
        visible.executemany(
            "INSERT INTO receipts VALUES (:id, :received_at, :customer_id, :invoice_id, :channel, :text)",
            [dict(r, received_at=iso(r["received_at"])) for r in self.receipts])
        visible.executemany(
            "INSERT INTO change_requests VALUES (:id, :received_at, :supplier_id, :from_name, :from_email, :subject,"
            " :body, :new_bank, :new_account, :account_name, :status)",
            [dict(r, received_at=iso(r["received_at"])) for r in self.requests])
        visible.executemany("INSERT INTO name_check VALUES (?, ?, ?)",
                            [(b, a, h) for (b, a), h in sorted(self.register.items())])
        truth.executemany("INSERT INTO truth_bills VALUES (:bill_id, :kind, :copy_of, :note)", self.bill_truth)
        truth.executemany("INSERT INTO truth_receipts VALUES (:receipt_id, :kind, :expect, :txn_id, :note)",
                          self.receipt_truth)
        truth.executemany("INSERT INTO truth_change_requests VALUES (:request_id, :kind, :tactic)", self.request_truth)
        truth.executemany("INSERT INTO truth_protect_showcase VALUES (:feature, :ref, :title, :story, :answer)",
                          self.showcase)

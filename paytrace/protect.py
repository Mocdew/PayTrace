"""Stage 3: protection checks that run *before* money moves or goods ship.

* Before you pay  - is this bill already paid, already on its way, or a copy of
                    another bill? Is the account the money would go to safe?
* Receipt checker - a customer says "I've paid" and sends their bank's receipt.
                    Is it real, and is the money actually here?
* Change check    - an email asks to change a supplier's bank details. Is it
                    really from them?

Like the investigator, it runs offline and only reads data/paytrace.db, and every
conclusion comes with the checks that led to it.
"""
from __future__ import annotations

import re
import statistics
from datetime import datetime, timedelta
from functools import lru_cache

from . import knowledge, region
from .agent import BUSINESS, Investigator, dur, hours_between, money, when
from .text import compact, invoice_key, name_check, name_similarity, osa_distance

LEVEL = {"stop": 4, "wait": 3, "check": 2, "info": 1, "ok": 0}
TONE = {"stop": "bad", "wait": "warn", "check": "warn", "info": "info", "ok": "good"}
PRESSURE = ["immediate", "urgent", "today", "audit", "outstanding invoice", "reply to this email only",
            "phone lines", "can no longer", "will be closed", "this week", "confidential", "asap"]
PHONE = re.compile(r"\+234 ?\d{3} ?\d{3} ?\d{4}")
BANKS = list(knowledge.BANK_REF_FORMATS)


def finding(level: str, title: str, detail: str = "") -> dict:
    return dict(level=level, tone=TONE[level], title=title, detail=detail)


def top(findings: list[dict]) -> str:
    return max((f["level"] for f in findings), key=LEVEL.get, default="ok")


def last4(x: str | None) -> str | None:
    digits = re.sub(r"\D", "", x or "")
    return digits[-4:] if len(digits) >= 4 else None


# ======================================================================= receipts
RECEIPT_LABELS = {
    "ref": ["session id", "transaction id", "transaction no.", "transaction no", "ref no", "confirmation #",
            "trans. ref", "reference number", "transaction reference"],
    "sent_at": ["date/time", "paid on", "value date", "sent", "date"],
    "from": ["sending account", "debit account", "payer", "sender", "from"],
    "to": ["credit account", "recipient", "beneficiary", "payee", "to"],
    "to_bank": ["beneficiary bank"],
    "to_acct": ["account"],
    "total": ["total debited", "total"],
    "fee": ["fee"],
    "amount": ["transfer amount", "amount"],
    "reference": ["your reference", "reference", "description", "narrative", "narration", "remarks", "remark",
                  "message"],
    "status": ["status", "result"],
}
_LABELS = sorted(((lab, key) for key, labs in RECEIPT_LABELS.items() for lab in labs), key=lambda x: -len(x[0]))
DATE_FORMATS = ["%d/%m/%Y %H:%M", "%b %d, %Y at %I:%M %p", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d-%b-%Y %H:%M",
                "%d %B %Y, %H:%M", "%d %b %Y %H:%M", "%d %B %Y %H:%M", "%d/%m/%Y"]


def parse_date(text: str) -> datetime | None:
    t = " ".join(text.replace("·", " ").split())
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(t, fmt)
        except ValueError:
            continue
    return None


def parse_amount(text: str) -> float | None:
    m = re.search(r"\d[\d,]*\.\d{2}", text or "")
    return float(m.group(0).replace(",", "")) if m else None


def split_party(value: str) -> dict:
    """'TUNDE BELLO (****4821)', 'Demo Shop - GTBank 0123456789', ... -> name / account / phone."""
    phone = PHONE.search(value)
    digits = [d for d in re.findall(r"\d{4,}", PHONE.sub(" ", value))]
    acct = digits[-1] if digits else None
    masked = bool(acct) and (len(acct) <= 4 or bool(re.search(r"(\*|·|x{2,}|ending)\s*" + acct, value, re.I)))
    name = PHONE.sub(" ", value)
    name = re.sub(r"\(\s*(\*+|·+|x+)?\s*\d+\s*\)|(\*|·|x{2,})+\s*\d+|acct ending \d+|\d{4,}", " ", name, flags=re.I)
    paren = re.search(r"\(([^)]*[A-Za-z][^)]*)\)", name)
    name = re.sub(r"\(\s*\)", " ", name)
    for b in [region.HOME_BANK, region.HOME_BANK.upper()]:
        name = name.replace(b, " ")
    name = re.split(r"\s[/\-]\s|,", name)[0]
    name = " ".join(name.split()).strip(" /-,")
    if not name and paren:
        name = paren.group(1).strip()
    return dict(name=name or None, acct=acct, masked=masked, phone=phone.group(0) if phone else None)


def parse_receipt(text: str) -> dict:
    """Read a pasted receipt (any of the banks' layouts, or OPay) into fields."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    raw: dict[str, str] = {}
    for ln in lines:
        for label, key in _LABELS:
            m = re.match(r"(?i)" + re.escape(label) + r"\s*(?::|#|\s{2,})\s*(.+)$", ln)
            if m and key not in raw:
                raw[key] = m.group(1).strip()
                break
    head = " ".join(lines[:2]).lower()
    provider = next((b for b in BANKS + [region.WALLET] if b.lower() in head), None)
    if not provider:
        provider = next((b for b in BANKS + [region.WALLET] if b.lower() in (text or "").lower()), None)
    f = dict(provider=provider, ref=None, sent_at=None, amount=None, fee=None, total=None, reference=None,
             status=raw.get("status"), from_name=None, from_acct=None, from_phone=None, to_name=None, to_acct=None,
             to_phone=None, to_bank=raw.get("to_bank"))
    if "ref" in raw:
        f["ref"] = re.sub(r"\s+", "", raw["ref"]).upper() if re.fullmatch(r"[\d\s]+", raw["ref"]) \
            else raw["ref"].split()[0].strip().upper()
    if "sent_at" in raw:
        f["sent_at"] = parse_date(raw["sent_at"])
    for k in ("amount", "fee", "total"):
        if k in raw:
            f[k] = parse_amount(raw[k])
    if "reference" in raw:
        f["reference"] = raw["reference"]
    if "from" in raw:
        p = split_party(raw["from"])
        f.update(from_name=p["name"], from_acct=p["acct"], from_phone=p["phone"])
    if "to" in raw:
        p = split_party(raw["to"])
        f.update(to_name=p["name"], to_acct=p["acct"], to_phone=p["phone"])
    if "to_acct" in raw and not f["to_acct"]:
        f["to_acct"] = split_party(raw["to_acct"])["acct"]
    if not f["to_bank"] and re.search(re.escape(region.HOME_BANK), text or "", re.I):
        f["to_bank"] = region.HOME_BANK
    return f


# ========================================================================= agent
class Protector:
    def __init__(self, investigator: Investigator | None = None):
        self.inv = investigator or Investigator()
        self.s = self.inv.store
        self.home_account = self.s.meta.get("home_account")
        self.wallet_number = self.s.meta.get("wallet_number")
        self._receipt_fields = {rid: parse_receipt(r["text"]) for rid, r in self.s.receipts.items()}
        self._cadence: dict[str, float] = {}

    @property
    def now(self) -> datetime:
        return self.s.now

    # ------------------------------------------------------- payment state
    def state_at(self, txn: dict, at: datetime) -> dict:
        """Where an outgoing payment stood at a moment in time, from provider events up to then."""
        link = self.inv.linker.link_for(txn["txn_id"])
        ref = link.ref if link else None
        if not ref:
            return dict(code="unknown", text="no record at the provider")
        if txn["rail"] == "bank":
            evs = [e for e in self.s.events_for("bank", ref) if e["at"] <= at]
            st = {e["stage"]: e for e in evs}
            if "rejected" in st:
                return dict(code="failed", text=f"declined by GTBank on {when(st['rejected']['at'])}",
                            cause=knowledge.cause(st["rejected"]["code"]))
            if "rejected_by_beneficiary" in st or "returned" in st:
                e = st.get("rejected_by_beneficiary") or st["returned"]
                return dict(code="failed", text=f"refused by {txn['dest_bank']} on {when(e['at'])} and reversed",
                            cause=knowledge.cause(e["code"]))
            if "credited_at_beneficiary" in st:
                return dict(code="delivered", at=st["credited_at_beneficiary"]["at"],
                            text=f"delivered on {when(st['credited_at_beneficiary']['at'])}")
            sent = st.get("sent_to_network")
            if not sent:
                return dict(code="in_flight", late=False, text="still at GTBank, about to go out", expected_by=None)
            exp = self.inv.timing.expect("bank_out", txn["dest_bank"])
            elapsed = hours_between(sent["at"], at)
            late = self.inv._late(elapsed, exp)
            by = sent["at"] + timedelta(hours=exp.p90_h) if exp else None
            return dict(code="in_flight", late=late, sent=sent["at"], expected_by=by,
                        text=f"sent {when(sent['at'])}" + (f", overdue (normally there by {when(by)})" if late and by
                                                           else f", expected by {when(by)}" if by else ""))
        evs = [e for e in self.s.events_for("wallet", ref) if e["at"] <= at]
        st = {e["stage"]: e for e in evs}
        if "failed" in st or "reversed" in st:
            e = st.get("failed") or st["reversed"]
            return dict(code="failed", text=f"failed at OPay on {when(e['at'])}", cause=knowledge.cause(e["code"]))
        if "completed" in st:
            return dict(code="delivered", at=st["completed"]["at"], text=f"delivered on {when(st['completed']['at'])}")
        start = st["initiated"]["at"] if "initiated" in st else txn["created_at"]
        return dict(code="in_flight", late=hours_between(start, at) > 0.25, sent=start, expected_by=None,
                    text=f"pending at OPay since {when(start)}")

    def cadence(self, party_id: str) -> float:
        """Typical number of days between this supplier's bills."""
        if party_id not in self._cadence:
            days = [b["issued_at"] for b in self.s.bills_by_party[party_id]]
            gaps = [(b - a).total_seconds() / 86400 for a, b in zip(days, days[1:])]
            self._cadence[party_id] = statistics.median(gaps) if len(gaps) >= 2 else 30.0
        return self._cadence[party_id]

    def copies_of(self, bill_id: str) -> list[str]:
        """Other bills from the same supplier carrying the same invoice number."""
        bill = self.s.invoices.get(bill_id)
        key = invoice_key(bill["supplier_ref"]) if bill else ""
        if not key:
            return []
        return [b["id"] for b in self.s.bills_by_party[bill["counterparty_id"]]
                if b["id"] != bill_id and invoice_key(b["supplier_ref"]) == key]

    # =================================================== 1. before you pay
    def check_bill(self, bill_id: str) -> dict:
        bill = self.s.invoices.get(bill_id)
        if not bill or bill["kind"] != "payable":
            return dict(error=f"No bill {bill_id} in your books.")
        return self.guard(bill, self.now)

    def check_new_payment(self, supplier_id: str, amount: float, supplier_ref: str | None = None,
                          bank: str | None = None, account: str | None = None) -> dict:
        """A payment typed in by hand: supplier, amount, maybe their invoice number and an account."""
        sup = self.s.counterparties.get(supplier_id)
        if not sup or sup["kind"] != "supplier":
            return dict(error="Pick a supplier.")
        if not amount or amount <= 0:
            return dict(error="Enter the amount you're about to pay.")
        same = [b for b in self.s.bills_by_party[supplier_id] if b["status"] == "open"
                and abs(b["amount"] - amount) < 0.005 and (not supplier_ref or invoice_key(b["supplier_ref"])
                                                           == invoice_key(supplier_ref))]
        if same and not account:
            return self.guard(same[-1], self.now)
        bill = dict(id="this payment", kind="payable", counterparty_id=supplier_id, amount=float(amount),
                    supplier_ref=supplier_ref or None, issued_at=self.now, due_at=None, status="open")
        return self.guard(bill, self.now, bank if account else None, account or None)

    def guard(self, bill: dict, at: datetime, dest_bank: str | None = None, dest_account: str | None = None) -> dict:
        """Should this bill be paid now? Uses only what was known at ``at``."""
        s = self.s
        sup = s.counterparties[bill["counterparty_id"]]
        name = sup["name"]
        f: list[dict] = []
        steps: list[dict] = []
        related: list[dict] = []
        acts: list[dict] = []
        letter = None
        act = lambda title, detail="", urgent=False: acts.append(dict(title=title, detail=detail, urgent=urgent))  # noqa: E731

        def payment_rows(b_id: str) -> list[tuple[dict, dict]]:
            rows = []
            for t in sorted(s.ledger_by_invoice.get(b_id, []), key=lambda t: t["created_at"]):
                if t["created_at"] < at:
                    st = self.state_at(t, at)
                    rows.append((t, st))
                    if any(r["txn_id"] == t["txn_id"] for r in related):
                        continue
                    related.append(dict(txn_id=t["txn_id"], invoice_id=b_id, created_at=t["created_at"],
                                        created_by=t["created_by"], amount=t["amount"], rail=t["rail"],
                                        location=st["text"][0].upper() + st["text"][1:],
                                        tone={"delivered": "good", "failed": "bad", "unknown": "warn"}.get(
                                            st["code"], "bad" if st.get("late") else "info")))
            return rows

        if bill["id"] == "this payment":
            steps.append(dict(title="Read the payment you're about to make",
                              detail=f"{money(bill['amount'])} to {name}"
                                     + (f" for their invoice {bill['supplier_ref']}." if bill["supplier_ref"] else
                                        ", no invoice number given.")))
        else:
            steps.append(dict(title=f"Looked up {bill['id']}",
                              detail=f"{money(bill['amount'])} from {name}, their invoice {bill['supplier_ref'] or '-'}"
                                     f", issued {when(bill['issued_at'])}, due {when(bill['due_at'])}. Your books say "
                                     f"“{bill['status']}”."))

        # 1. Payments already made for this bill.
        mine = payment_rows(bill["id"])
        live = [(t, st) for t, st in mine if st["code"] != "failed"]
        if len(live) >= 2:
            later, lst = live[-1]
            stoppable = lst["code"] in ("in_flight", "unknown")
            f.append(finding("stop", "Already paid twice",
                             f"{' and '.join(t['txn_id'] for t, _ in live)} both pay this bill. "
                             + (f"{later['txn_id']} hasn't arrived yet, so ask GTBank to stop it now."
                                if stoppable else f"Ask {name} to refund one.")))
        for t, st in live:
            if st["code"] == "delivered":
                f.append(finding("stop", "Already paid",
                                 f"{t['txn_id']} ({money(t['amount'])}, sent {when(t['created_at'])} by "
                                 f"{t['created_by']}) was {st['text']}."))
            elif st["code"] == "in_flight" and st.get("late"):
                f.append(finding("wait", "Already sent — running late",
                                 f"{t['txn_id']} was {st['text']}. Paying again won't speed it up: it would pay the "
                                 f"bill twice. Ask GTBank to trace it instead."))
            elif st["code"] == "in_flight":
                f.append(finding("wait", "Already sent — on its way",
                                 f"{t['txn_id']} ({money(t['amount'])}) was {st['text']}. Paying again would pay the "
                                 f"bill twice."))
            else:
                f.append(finding("check", "Recorded, but the bank has no record",
                                 f"{t['txn_id']} is in your books, but GTBank never received it. Check the bank "
                                 f"portal before paying again."))
        failed = [(t, st) for t, st in mine if st["code"] == "failed"]
        if failed and not live:
            t, st = failed[-1]
            cause = st.get("cause")
            f.append(finding("info", "An earlier attempt didn't go through",
                             f"{t['txn_id']} was {st['text']}"
                             + (f" ({cause['title'].lower()}). Fix first: {cause['fix']}" if cause else ".")))
            if bill["status"] == "paid":
                f.append(finding("info", "Your books are wrong",
                                 f"They mark {bill['id']} as paid, but that payment came back. Mark it unpaid."))
        steps.append(dict(title="Checked payments already made for this bill",
                          detail="None." if not mine else "; ".join(f"{t['txn_id']}: {st['text']}" for t, st in mine)))

        # 2. Is this bill a copy of another one?
        others = [b for b in s.bills_by_party[sup["id"]] if b["id"] != bill["id"] and b["issued_at"] <= at]
        key = invoice_key(bill["supplier_ref"])
        copies = [b for b in others if key and invoice_key(b["supplier_ref"]) == key]
        for o in copies:
            rows = payment_rows(o["id"])
            paid = [(t, st) for t, st in rows if st["code"] == "delivered"]
            going = [(t, st) for t, st in rows if st["code"] in ("in_flight", "unknown")]
            same = (f"{o['id']} ({o['supplier_ref']}, {money(o['amount'])}, issued {when(o['issued_at'])}) has the "
                    f"same invoice number")
            if paid:
                t, st = paid[0]
                f.append(finding("stop", f"A copy of {o['id']}, which is already paid",
                                 f"{same}, and {t['txn_id']} paid it: {st['text']}."))
            elif going:
                t, st = going[0]
                f.append(finding("wait", f"A copy of {o['id']}, which is already being paid",
                                 f"{same}. {t['txn_id']} for it was {st['text']}."))
            else:
                f.append(finding("check", f"Same invoice as {o['id']} — pay only one",
                                 f"{same}. Neither has been paid yet. They're the same invoice sent twice."))
        window = min(10.0, 0.5 * self.cadence(sup["id"]))
        lookalikes = [b for b in others if b not in copies and abs(b["amount"] - bill["amount"]) < 0.005
                      and abs((b["issued_at"] - bill["issued_at"]).total_seconds()) / 86400 <= window]
        for o in lookalikes:
            f.append(finding("check", f"Same amount as {o['id']}, a few days apart",
                             f"{o['id']} ({o['supplier_ref']}) is also {money(o['amount'])}, issued "
                             f"{when(o['issued_at'])}. The invoice numbers differ, so it may be a second order. "
                             f"Ask {name} before paying both."))
        prev = [b["amount"] for b in others if b["issued_at"] < bill["issued_at"]]
        if len(prev) >= 3 and bill["amount"] > 3 * statistics.median(prev):
            f.append(finding("check", "Much bigger than usual",
                             f"{name}'s bills are usually around {money(statistics.median(prev))}."))
        steps.append(dict(title=f"Compared with {name}'s other {len(others)} bills",
                          detail=(f"Same invoice number as {', '.join(b['id'] for b in copies)}." if copies else
                                  f"Same amount, days apart: {', '.join(b['id'] for b in lookalikes)}." if lookalikes
                                  else f"No copies. They usually bill every {self.cadence(sup['id']):.0f} days.")))

        # 3. Where would the money go?
        bank, acct = dest_bank or sup["bank_name"], dest_account or sup["account_no"]
        if dest_account and not dest_bank:  # mobile money: the supplier's wallet number
            bank, acct = "OPay", dest_account
            if dest_account != sup["phone"]:
                f.append(finding("check", "A different wallet number",
                                 f"{dest_account} isn't {name}'s number on file ({sup['phone']})."))
            steps.append(dict(title="Checked the wallet it would go to",
                              detail="Matches the number on file." if dest_account == sup["phone"] else
                              "Not the number on file."))
        elif (bank, acct) != (sup["bank_name"], sup["account_no"]):
            f.extend(self.account_findings(sup, bank, acct, at))
            steps.append(dict(title="Checked the account it would go to",
                              detail=f"{bank} ···{acct[-4:]} is not the account on file."))
        else:
            steps.append(dict(title="Checked the account it would go to",
                              detail=f"The account on file: {bank} ···{acct[-4:]}."))
        pending = [r for r in s.requests_by_party.get(sup["id"], []) if r["status"] == "new" and r["received_at"] <= at]
        for r in pending:
            v = self.check_change(r["id"])["verdict"]
            if v["code"] == "stop":
                f.append(finding("check", "Someone is trying to change their bank details",
                                 f"{r['id']} (from {r['from_email']}, {when(r['received_at'])}) looks like fraud. "
                                 f"Pay only the account on file (···{sup['account_no'][-4:]}), never the new one."))
            else:
                f.append(finding("info", "A bank-detail change is waiting",
                                 f"{r['id']} asks to move payments to {r['new_bank']} ···{r['new_account'][-4:]}. "
                                 f"Until you've confirmed it by phone, pay the account on file."))
        if pending:
            steps.append(dict(title="Checked for requests to change their bank details",
                              detail=", ".join(r["id"] for r in pending) + " waiting."))
        if bill["due_at"] and bill["due_at"] > at + timedelta(days=3) and not live:
            f.append(finding("info", f"Not due until {when(bill['due_at'])}", "No need to pay early."))

        level = top(f)
        first = next((x for x in f if x["level"] == level), None)
        headline = {"stop": "Don't pay", "wait": "Don't pay again", "check": "Check before you pay",
                    "info": "Safe to pay", "ok": "Safe to pay"}[level]
        if level in ("stop", "wait", "check") and first:
            headline += f" — {first['title'][0].lower() + first['title'][1:]}"
        elif failed and not live:
            headline = "Safe to pay again — once the problem is fixed"
        detail = first["detail"] if first and level != "ok" and level != "info" else (
            f"Not paid yet, no copies, and it goes to {name}'s account on file ({bank} ···{acct[-4:]}).")
        if level == "info":
            infos = [x for x in f if x["level"] == "info"]
            detail = infos[0]["detail"] if infos and infos[0]["title"].startswith("An earlier") else detail

        # What to do.
        top_titles = [x["title"] for x in f]
        if level == "stop" and "Already paid twice" in top_titles:
            first_t, later = live[0][0], live[-1][0]
            act(f"Don't pay {bill['id']} again", "It has already gone out twice.", urgent=True)
            if live[-1][1]["code"] in ("in_flight", "unknown"):
                act(f"Ask GTBank to stop {later['txn_id']}",
                    f"It hasn't reached {name} yet. Open {later['txn_id']} in Investigate for the details.",
                    urgent=True)
                act(f"If it can't be stopped, ask {name} for a refund", "The drafted letter below asks for one.")
            else:
                act(f"Ask {name} to refund one payment", "The drafted letter below asks for one.")
            letter = self.inv._letter_duplicate(first_t, sup, later)
        elif level == "stop" and any(t == "Already paid" or "already paid" in t for t in top_titles):
            act(f"Don't pay {bill['id']}", "It has already been paid.", urgent=True)
            if bill["status"] == "open":
                act(f"Mark {bill['id']} as paid in your books", "Stage 5 will do this automatically.")
            payer = next((t for t, st in mine + [r for o in copies for r in payment_rows(o["id"])]
                          if st["code"] == "delivered"), None)
            if copies:
                o = copies[0]
                act(f"Tell {name} they sent invoice {bill['supplier_ref']} twice")
                letter = dict(to=f"{name} <{sup['email']}>", subject=f"Invoice {o['supplier_ref']} received twice",
                              body=f"Hello,\n\nWe received your invoice {o['supplier_ref']} ({money(o['amount'])}) "
                                   f"twice: on {when(o['issued_at'])} and again on {when(bill['issued_at'])}."
                                   + (f" We paid it on {when(payer['created_at'])} (our reference {payer['txn_id']})."
                                      if payer else "")
                                   + "\n\nWe'll treat the second copy as a duplicate. Please let us know if it was "
                                     "meant to be a separate invoice." + self.inv._sign())
            elif payer:
                act("If they say they haven't been paid, send proof", f"Open {payer['txn_id']} in Investigate for "
                    f"a drafted proof-of-payment letter.")
        elif level == "stop":
            act("Don't pay to this account", first["detail"] if first else "", urgent=True)
            act(f"Call {name} on {sup['phone']}", "The number you already had — not one from an email.")
        elif level == "wait":
            going = next((t for t, st in mine if st["code"] in ("in_flight", "unknown")), None)
            late = any(x["title"].endswith("running late") for x in f)
            act("Don't pay again", "The first payment is still on its way.", urgent=True)
            if late and going:
                act(f"Ask GTBank to trace {going['txn_id']}",
                    f"Open {going['txn_id']} in Investigate for a drafted trace request.")
            elif going:
                st = self.state_at(going, at)
                if st.get("expected_by"):
                    act(f"Check again after {when(st['expected_by'])}")
            if going:
                act(f"Tell {name} it's on its way", f"Quote {going['txn_id']}.")
        elif level == "check":
            if copies:
                act("Pay only one of the two bills", f"{bill['id']} and {copies[0]['id']} are the same invoice.")
            elif lookalikes:
                o = lookalikes[0]
                act(f"Ask {name} whether {bill['id']} and {o['id']} are two separate orders")
                letter = dict(to=f"{name} <{sup['email']}>", subject=f"Invoices {o['supplier_ref']} and "
                                                                      f"{bill['supplier_ref']}",
                              body=f"Hello,\n\nWe have two invoices from you for the same amount, "
                                   f"{money(bill['amount'])}:\n\n  {o['supplier_ref']}, dated {when(o['issued_at'])}\n"
                                   f"  {bill['supplier_ref']}, dated {when(bill['issued_at'])}\n\nCould you confirm "
                                   f"these are for two separate orders before we pay?" + self.inv._sign())
            for x in f:
                if x["level"] == "check" and x["title"].startswith("Someone is trying"):
                    act(f"Pay only {name}'s account on file", x["detail"], urgent=True)
                elif x["level"] == "check" and x["title"].startswith("Recorded"):
                    act("Check the GTBank portal", x["detail"])
        else:
            for x in f:
                if x["title"].startswith("An earlier"):
                    t, st = failed[-1]
                    if st.get("cause"):
                        act(st["cause"]["fix"])
            act(f"Pay {money(bill['amount'])} to {name}", f"Their account on file: {bank} ···{acct[-4:]}.")
            if any(x["title"] == "Your books are wrong" for x in f):
                act(f"Mark {bill['id']} as unpaid in your books")

        return dict(kind="pay", bill=dict(id=bill["id"], supplier_ref=bill["supplier_ref"], amount=bill["amount"],
                                          issued_at=bill["issued_at"], due_at=bill["due_at"], status=bill["status"]),
                    supplier=dict(id=sup["id"], name=name, email=sup["email"], phone=sup["phone"],
                                  bank=sup["bank_name"], account=sup["account_no"]),
                    verdict=dict(code=level, tone="good" if level in ("info", "ok") else TONE[level],
                                 headline=headline, detail=detail),
                    findings=f, steps=steps, related=related, actions=acts, letter=letter, checked_at=at)

    def account_findings(self, sup: dict, bank: str, acct: str, at: datetime) -> list[dict]:
        """Is it safe to send this supplier's money to (bank, acct)?"""
        out = []
        uses = [t for t in self.s.ledger_by_party[sup["id"]] if t["dest_account"] == acct and t["created_at"] < at
                and self.state_at(t, at)["code"] == "delivered"]
        holder = self.s.name_check.get((bank, acct))
        result = name_check(sup["name"], holder)
        nc = f"NIBSS name enquiry: {bank} ···{acct[-4:]} "
        if result == "no_account":
            out.append(finding("stop", "That account doesn't exist", nc + "has no such account."))
        elif result == "no_match":
            out.append(finding("stop", f"That account belongs to someone else",
                               nc + f"is held by {holder}, not {sup['name']}."))
        elif result == "close":
            out.append(finding("check", "The account name is only a close match",
                               nc + f"is held by {holder}. Confirm with {sup['name']} by phone."))
        else:
            out.append(finding("ok", "The account name matches", nc + f"is held by {holder}."))
        if len(uses) >= 2:
            out.append(finding("info", "An account you've paid before",
                               f"{len(uses)} earlier payments to {sup['name']} went to this account."))
        elif result in ("match", "close"):
            out.append(finding("check", "First payment to a new account",
                               f"You've never paid {sup['name']} at this account. Confirm it on "
                               f"{sup['phone']} before sending money."))
        return out

    # ================================================ 2. receipt checker
    def check_receipt_id(self, receipt_id: str) -> dict:
        r = self.s.receipts.get(receipt_id)
        if not r:
            return dict(error=f"No receipt {receipt_id}.")
        out = self.check_receipt(r["text"], r["customer_id"], r["invoice_id"], received_at=r["received_at"],
                                 receipt_id=receipt_id)
        out["receipt"] = dict(id=r["id"], received_at=r["received_at"], text=r["text"])
        return out

    def check_receipt(self, text: str, customer_id: str | None = None, invoice_id: str | None = None,
                      received_at: datetime | None = None, receipt_id: str | None = None) -> dict:
        s, now = self.s, self.now
        f = parse_receipt(text) if receipt_id is None else self._receipt_fields[receipt_id]
        checks: list[dict] = []
        steps: list[dict] = []
        add = lambda state, title, detail="": checks.append(dict(state=state, title=title, detail=detail))  # noqa: E731
        wallet = f["provider"] == region.WALLET
        read = [k for k in ("provider", "ref", "sent_at", "amount") if f[k]]
        steps.append(dict(title="Read the receipt",
                          detail=f"{f['provider'] or 'Unknown bank'}, {'transaction' if wallet else 'session ID'} {f['ref'] or '?'}, "
                                 f"{money(f['amount']) if f['amount'] else '?'}, dated "
                                 f"{when(f['sent_at']) if f['sent_at'] else '?'}, from {f['from_name'] or '?'}."))
        if len(read) < 3 or not f["amount"]:
            return self._receipt_result(f, "unreadable", checks, steps, None, None, None,
                                        detail="Paste the full text of the receipt: it needs at least the bank, the "
                                               "session ID, the date and the amount.")

        # Who sent it, and for which order?
        inv = s.invoices.get(invoice_id) if invoice_id else None
        if not inv and f["reference"]:
            m = re.search(r"TXN\s*(\d{5,})", f["reference"], re.I)
            m2 = re.search(r"(?:INV(?:OICE)?)?[\s\-]*(\d{5})\b", f["reference"], re.I)
            if m and f"TXN{m.group(1)}" in s.ledger:
                inv = s.invoices.get(s.ledger[f"TXN{m.group(1)}"]["invoice_id"])
            elif m2 and f"INV-{m2.group(1)}" in s.invoices:
                inv = s.invoices[f"INV-{m2.group(1)}"]
        cust = s.counterparties.get(customer_id) if customer_id else None
        if not cust and inv:
            cust = s.counterparties.get(inv["counterparty_id"])
        if not cust and f["from_name"]:
            best = max((c for c in s.counterparties.values() if c["kind"] == "customer"),
                       key=lambda c: name_similarity(c["name"], f["from_name"]), default=None)
            if best and name_similarity(best["name"], f["from_name"]) >= 0.99:
                cust = best
        order = next((t for t in s.ledger_by_invoice.get(inv["id"], []) if t["direction"] == "in"), None) if inv else None
        steps.append(dict(title="Matched it to an order",
                          detail=(f"{inv['id']} ({money(inv['amount'])})" if inv else "No order found") +
                                 (f" from {cust['name']}" if cust else "") +
                                 (f", placed {when(order['created_at'])}." if order else ".")))

        # --- Can it be true at all?
        impossible = []
        if wallet:
            if f["to_phone"] and f["to_phone"] != self.wallet_number:
                impossible.append(("Paid to a number that isn't yours",
                                   f"It was sent to {f['to_phone']}; your OPay number is {self.wallet_number}."))
        elif f["to_acct"]:
            ours = self.home_account
            if (len(f["to_acct"]) > 4 and f["to_acct"] != ours) or f["to_acct"][-4:] != ours[-4:]:
                impossible.append(("Paid to an account that isn't yours",
                                   f"The receipt shows account {f['to_acct']}; yours at GTBank is {ours}."))
        if f["sent_at"] and f["sent_at"] > now + timedelta(minutes=5):
            impossible.append(("Dated in the future", f"It says {when(f['sent_at'])}; it's now {when(now)}."))
        if f["ref"] and f["provider"]:
            pattern, desc = (knowledge.WALLET_REF_FORMAT if wallet else knowledge.BANK_REF_FORMATS.get(f["provider"],
                                                                                                         (None, None)))
            if pattern and not re.fullmatch(pattern, f["ref"]):
                other = next((b for b, (p, _) in knowledge.BANK_REF_FORMATS.items() if re.fullmatch(p, f["ref"])), None)
                impossible.append((f"Not a real {f['provider']} " + ("transaction number" if wallet else "session ID"),
                                   f"{f['provider']} uses {desc}; “{f['ref']}” isn't"
                                   + (f" — it starts with {other}'s code." if other else ".")))
            elif pattern and f["provider"] in knowledge.BANK_REF_DATES and f["sent_at"]:
                start, fmt = knowledge.BANK_REF_DATES[f["provider"]]
                n = len(datetime(2026, 1, 1).strftime(fmt))
                try:
                    inside = datetime.strptime(f["ref"][start:start + n], fmt).date()
                except ValueError:
                    inside = None
                if inside and inside != f["sent_at"].date():
                    impossible.append(("The date inside the session ID doesn't match",
                                       f"Every NIP session ID contains the transfer date: this one says "
                                       f"{inside:%d %b}, but the receipt is dated {f['sent_at']:%d %b}."))
        if f["fee"] is not None and f["total"] is not None and abs(f["amount"] + f["fee"] - f["total"]) > 0.005:
            impossible.append(("The numbers don't add up",
                               f"{money(f['amount'])} + {money(f['fee'])} fee is {money(f['amount'] + f['fee'])}, "
                               f"but it says {money(f['total'])} was taken."))
        for title, detail in impossible:
            add("bad", title, detail)
        if not impossible:
            add("good", "Nothing impossible on it", "Paid to your account, a real session ID format, a sensible "
                                                    "date" + (", and the totals add up." if f["total"] else "."))
        steps.append(dict(title="Checked it could be true",
                          detail="; ".join(t for t, _ in impossible) + "." if impossible else
                          "Account, ID format, date and totals all possible."))
        if order and f["sent_at"] and f["sent_at"] < order["created_at"] - timedelta(hours=1):
            add("bad", "Dated before the order was placed",
                f"The receipt says {when(f['sent_at'])}; {inv['id']} was placed {when(order['created_at'])}.")
        if inv and abs(f["amount"] - inv["amount"]) >= 0.01:
            add("warn", "Amount differs from the order", f"Receipt {money(f['amount'])}, order {money(inv['amount'])}.")

        # --- Same receipt seen before?
        for rid, other in self._receipt_fields.items():
            r = s.receipts[rid]
            if rid != receipt_id and other["ref"] == f["ref"] and f["ref"] and \
                    (received_at is None or r["received_at"] < received_at):
                who = s.counterparties[r["customer_id"]]["name"] if r["customer_id"] else "someone"
                add("bad", f"Already sent to you as {rid}",
                    f"{who} sent a receipt with the same session ID on {when(r['received_at'])}"
                    f" for {r['invoice_id']}.")

        # --- Find the money.
        system = "wallet" if wallet else "bank"
        rec = (s.wallet.get(f["ref"]) if wallet else s.bank_by_sender_ref.get(f["ref"])) if f["ref"] else None
        code = None
        if rec and rec["direction"] == "in":
            rec_ref = rec["wallet_ref"] if wallet else rec["bank_ref"]
            arrived = rec["created_at"] if wallet else rec["booked_at"]
            add("good", f"Found it at {'OPay' if wallet else 'GTBank'}",
                f"{rec_ref}: {money(rec['amount'])} from {rec['counterparty_name']}, {when(arrived)}.")
            owner_txn = self.inv.linker.txn_for(system, rec_ref)
            owner = s.ledger.get(owner_txn) if owner_txn else None
            if owner and inv and owner["invoice_id"] != inv["id"]:
                oc = s.counterparties[owner["counterparty_id"]]
                add("bad", "This money was for a different order",
                    f"It's already counted as payment for {owner['invoice_id']} ({owner_txn}, {oc['name']}, "
                    f"{when(owner['created_at'])}).")
            sender_acct = None if wallet else rec["counterparty_account"]
            if cust and not wallet and sender_acct and sender_acct != cust["account_no"]:
                add("bad", f"Sent by someone other than {cust['name']}",
                    f"It came from {rec['counterparty_name']} (account ···{sender_acct[-4:]}), not {cust['name']}'s "
                    f"account on file (···{cust['account_no'][-4:]}).")
            if cust and wallet and rec["msisdn"] != cust["phone"]:
                add("bad", f"Sent by someone other than {cust['name']}",
                    f"It came from {rec['msisdn']}, not {cust['name']}'s number ({cust['phone']}).")
            if f["sent_at"]:
                if wallet and abs(hours_between(rec["created_at"], f["sent_at"])) > 0.2:
                    add("bad", "The date has been changed",
                        f"OPay has this payment at {when(rec['created_at'])}; the receipt says {when(f['sent_at'])}.")
                elif not wallet and arrived and arrived < f["sent_at"] - timedelta(minutes=5):
                    add("bad", "The date has been changed",
                        f"The receipt says it was sent {when(f['sent_at'])}, but this money arrived on "
                        f"{when(arrived)} — before that.")
            diff = round(f["amount"] - rec["amount"], 2)
            if abs(diff) >= 0.01:
                if not wallet and diff in region.NIP_FEES:
                    add("warn", f"{money(diff)} less arrived", f"They took their bank's NIP transfer charge out of it: "
                                                               f"{money(rec['amount'])} arrived of {money(f['amount'])}.")
                    code = "real_short"
                else:
                    add("bad", "The amount has been changed",
                        f"The receipt says {money(f['amount'])}, but the payment with this ID was "
                        f"{money(rec['amount'])}.")
            evs = s.events_for(system, rec_ref)
            stage = evs[-1]["stage"] if evs else None
            if stage in ("reversed", "failed", "recalled"):
                add("bad", "The payment was reversed" if stage != "failed" else "The payment failed",
                    f"{'OPay' if wallet else 'The bank'} {stage} it on {when(evs[-1]['at'])}. No money stayed with "
                    f"you.")
                code = code or "reversed"
            elif wallet and stage not in ("completed",):
                add("warn", "Still pending at OPay", f"Started {when(rec['created_at'])}; OPay hasn't confirmed it "
                                                         f"yet. It will either complete or be reversed.")
                code = "wait"
            steps.append(dict(title=f"Looked it up at {'OPay' if wallet else 'GTBank'}",
                              detail=f"Found {rec_ref} with the same session ID."))
        else:
            add("info", f"Not found at {'OPay' if wallet else 'GTBank'}",
                f"Nothing has arrived with session ID {f['ref']}.")
            steps.append(dict(title=f"Looked it up at {'OPay' if wallet else 'GTBank'}",
                              detail=f"No payment with session ID {f['ref']} has arrived."))
            code = "not_found"
            if f["sent_at"] and not impossible:
                code = self._still_early(f, add, steps)

        bad = [c for c in checks if c["state"] == "bad"]
        if impossible:
            code = "impossible"
        elif any(c["title"].startswith(("Already sent to you", "This money was for", "Sent by someone")) for c in bad):
            code = "reused"
        elif any(c["title"].startswith(("The amount has", "The date has", "Dated before")) for c in bad):
            code = "edited"
        elif code is None:
            code = "real"
        return self._receipt_result(f, code, checks, steps, cust, inv, order, rec=rec)

    def _still_early(self, f: dict, add, steps: list[dict]) -> str:
        """Nothing has arrived yet. Is that normal for when and how it was sent?"""
        now = self.now
        if f["provider"] == "OPay":
            if hours_between(f["sent_at"], now) < 0.25:
                add("info", "Sent a moment ago", "OPay usually confirms within a minute. Check again shortly.")
                return "wait"
            add("bad", "OPay payments arrive within a minute",
                f"It says it was sent {when(f['sent_at'])} — {dur(hours_between(f['sent_at'], now))} ago.")
            return "not_found"
        bank = f["provider"]
        exp = self.inv.timing.expect("bank_out", bank)
        start = f["sent_at"]  # NIP runs 24/7: no cut-off, no waiting for the next business day
        elapsed = hours_between(start, now)
        late = self.inv._late(elapsed, exp)
        by = start + timedelta(hours=max(exp.p90_h * 1.25, exp.p90_h + 1)) if exp else None
        norm = (f"Transfers between {bank} and GTBank usually take {dur(exp.p50_h)}; 90% arrive within "
                f"{dur(exp.p90_h)}.") if exp else ""
        if not late:
            add("info", "Still within the normal time", f"{norm} It should be here by {when(by)}." if by else norm)
            steps.append(dict(title="Checked whether it's late", detail=f"No. {norm}"))
            return "wait"
        slow = self.slow_banks().get(bank, [])
        if len(slow) >= 2:
            add("warn", f"{bank} is slow right now",
                f"{len(slow)} of your own transfers to {bank} are overdue at the moment "
                f"({', '.join(slow[:4])}{'…' if len(slow) > 4 else ''}). This one may be stuck with them.")
            steps.append(dict(title="Checked whether it's late",
                              detail=f"Yes, but {len(slow)} of your transfers to {bank} are late too."))
            return "wait"
        due = start + timedelta(hours=max(exp.p90_h * 1.25, exp.p90_h + 1))
        add("bad", "Should have arrived by now", f"{norm} Sent {when(f['sent_at'])}, so it was due by {when(due)}. "
                                                 f"A genuine transfer that fails is reversed to the sender within 24 "
                                                 f"hours, so ask them for their bank statement, not a receipt.")
        steps.append(dict(title="Checked whether it's late", detail=f"Yes. {norm}"))
        return "not_found"

    @lru_cache(maxsize=1)
    def slow_banks(self) -> dict[str, list[str]]:
        """Banks that several of your own transfers are stuck at right now.

        Only outgoing transfers count: they're known to be in the banking system. A customer payment that
        hasn't arrived may simply never have been sent, so it says nothing about the bank."""
        out: dict[str, list[str]] = {}
        since = self.now - timedelta(days=7)
        for t in self.s.ledger.values():
            if t["created_at"] < since or t["rail"] != "bank" or t["direction"] != "out":
                continue
            a = self.inv.assess(t)
            if a["late"] and a["location"]["code"] == "in_transit":
                out.setdefault(t["dest_bank"], []).append(t["txn_id"])
        return out

    def _receipt_result(self, f, code, checks, steps, cust, inv, order, rec=None, detail=None) -> dict:
        tone = {"real": "good", "real_short": "warn", "wait": "info", "unreadable": "info"}.get(code, "bad")
        first_bad = next((c for c in checks if c["state"] == "bad"), None)
        first_warn = next((c for c in checks if c["state"] == "warn"), None)
        amt = money(f["amount"]) if f["amount"] else ""
        headline, text = {
            "real": ("Real — the money is in your account",
                     next((c["detail"] for c in checks if c["title"].startswith("Found it")), "")),
            "real_short": ("Real — but a little less arrived", first_warn["detail"] if first_warn else ""),
            "wait": ("Looks real, but the money isn't here yet",
                     next((c["detail"] for c in reversed(checks) if c["state"] in ("info", "warn")), "")),
            "not_found": ("Can't find this payment", first_bad["detail"] if first_bad else ""),
            "edited": ("This receipt has been changed", first_bad["detail"] if first_bad else ""),
            "reused": ("This receipt has already been used", first_bad["detail"] if first_bad else ""),
            "impossible": ("This receipt can't be genuine", first_bad["detail"] if first_bad else ""),
            "reversed": ("The payment was reversed — no money arrived", first_bad["detail"] if first_bad else ""),
            "unreadable": ("Couldn't read this receipt", detail or ""),
        }[code]
        acts: list[dict] = []
        letter = None
        act = lambda title, d="", urgent=False: acts.append(dict(title=title, detail=d, urgent=urgent))  # noqa: E731
        who = cust["name"] if cust else (f["from_name"] or "the customer")
        order_ref = inv["id"] if inv else "the order"
        if code in ("real", "real_short"):
            act(f"Release {order_ref}", "The money is in your account.")
            if code == "real_short":
                act("Decide about the difference", "Write it off, or ask the customer to cover their bank's fee.")
            if inv and inv["status"] == "open":
                act(f"Mark {order_ref} as paid", "Stage 5 will do this automatically.")
        elif code == "wait":
            act(f"Hold {order_ref} until the money arrives", "A receipt only shows the customer asked their bank to "
                                                            "pay. Ship once it's in your account.", urgent=True)
            act("Check again later", text)
        elif code != "unreadable":
            act(f"Don't release {order_ref}", "No matching money has reached you.", urgent=True)
            act(f"Ask {who} to pay again, or for their bank's confirmation",
                "A statement line or a letter from their bank, not a screenshot.")
            if cust:
                letter = dict(to=f"{cust['name']} <{cust['email']}>",
                              subject=f"Your payment for {order_ref}",
                              body=f"Hello {cust['name'].split()[0]},\n\nThank you for sending your payment receipt"
                                   f"{' for ' + order_ref if inv else ''}. Unfortunately we can't match it to any "
                                   f"payment received in our account"
                                   + (f" (the receipt shows {amt})" if amt else "")
                                   + ".\n\nCould you ask your bank for a confirmation of the transfer, or pay again "
                                     "using the details on your invoice? We'll ship your order as soon as the payment "
                                     "arrives." + self.inv._sign())
        return dict(kind="receipt", fields=f, verdict=dict(code=code, tone=tone, headline=headline, detail=text),
                    checks=checks, steps=steps, actions=acts, letter=letter,
                    customer=dict(id=cust["id"], name=cust["name"], email=cust["email"], bank=cust["bank_name"],
                                  account=cust["account_no"]) if cust else None,
                    invoice=dict(id=inv["id"], amount=inv["amount"], status=inv["status"]) if inv else None,
                    order=dict(txn_id=order["txn_id"], created_at=order["created_at"]) if order else None,
                    checked_at=self.now)

    # =========================================== 3. bank-detail change check
    def check_change(self, request_id: str) -> dict:
        r = self.s.change_requests.get(request_id)
        if not r:
            return dict(error=f"No request {request_id}.")
        return self._change_cached(request_id)

    @lru_cache(maxsize=256)
    def _change_cached(self, request_id: str) -> dict:
        r = self.s.change_requests[request_id]
        out = self.check_change_fields(r["supplier_id"], r["from_email"], r["body"], r["new_bank"], r["new_account"],
                                       r["received_at"], subject=r["subject"], account_name=r["account_name"])
        out["request"] = dict(r)
        acted = [t for t in self.s.ledger_by_party[r["supplier_id"]] if t["dest_account"] == r["new_account"]]
        if acted:
            t = acted[0]
            if out["verdict"]["code"] == "stop":
                out["actions"].insert(0, dict(title=f"You already paid {money(t['amount'])} to this account "
                                                    f"({t['txn_id']})",
                                              detail=f"Call GTBank's fraud team now. Open {t['txn_id']} in "
                                                     f"Investigate for a drafted recall request.", urgent=True))
            out["paid"] = [dict(txn_id=t["txn_id"], amount=t["amount"], created_at=t["created_at"]) for t in acted]
        return out

    def check_change_fields(self, supplier_id: str, from_email: str, body: str, new_bank: str, new_account: str,
                            received_at: datetime | None = None, subject: str = "", account_name: str = "") -> dict:
        s = self.s
        sup = s.counterparties.get(supplier_id)
        if not sup:
            return dict(error="Pick the supplier the email says it's from.")
        received_at = received_at or self.now
        name = sup["name"]
        f: list[dict] = []
        steps: list[dict] = []
        email = (from_email or "").strip().lower()
        real = sup["email"].lower()
        dom, real_dom = email.split("@")[-1], real.split("@")[-1]

        # 1. Who sent it?
        how = self.lookalike(dom, real_dom)
        if email == real:
            f.append(finding("ok", "Sent from their usual address",
                             f"{email} is the address on file. (Email accounts can be hacked, so this alone doesn't "
                             f"prove it's them.)"))
        elif dom == real_dom:
            f.append(finding("check", "A different mailbox at their domain",
                             f"On file: {real}. This came from {email}."))
        elif how:
            f.append(finding("stop", "Sent from a lookalike address",
                             f"{dom} imitates {name}'s real domain {real_dom} ({how})."))
        elif dom in knowledge.FREE_MAIL_DOMAINS:
            f.append(finding("stop", "Sent from a free email account",
                             f"{email} is a personal mailbox, not {name}'s company address ({real_dom})."))
        else:
            f.append(finding("check", "Sent from a new domain",
                             f"You've only had email from {real_dom}; this came from {dom}."))
        steps.append(dict(title="Compared the sender with the address on file", detail=f[-1]["title"] + "."))

        # 2. Who really holds the new account?
        holder = s.name_check.get((new_bank, new_account))
        result = name_check(name, holder)
        nc = f"NIBSS name enquiry: {new_bank} ···{new_account[-4:]} "
        stated = f" The email says the account name is “{account_name}”." if account_name else ""
        if result == "no_account":
            f.append(finding("stop", "The new account doesn't exist", nc + "has no such account."))
        elif result == "no_match":
            f.append(finding("stop", "The new account belongs to someone else",
                             nc + f"is held by {holder}, not {name}.{stated}"))
        elif result == "close":
            f.append(finding("check", "The account name is only a close match",
                             nc + f"is held by {holder}.{stated}"))
        else:
            f.append(finding("ok", "The account name matches", nc + f"is held by {holder}."))
        steps.append(dict(title="Checked who holds the new account",
                          detail=f"{holder or 'No such account'} ({result.replace('_', ' ')})."))

        # 3. What does the email ask for?
        phones = sorted(set(PHONE.findall(body or "")))
        bad_phones = [p for p in phones if p != sup["phone"]]
        if bad_phones:
            f.append(finding("stop", "Gives a phone number that isn't theirs",
                             f"The email says to call {bad_phones[0]}. {name}'s number on file is {sup['phone']}. "
                             f"Calling the number in the email would reach whoever sent it."))
        elif phones:
            f.append(finding("ok", "Gives the phone number you already have", f"{sup['phone']}, the number on file."))
        text = f"{subject} {body}".lower()
        words = [w for w in PRESSURE if w in text]
        if words:
            f.append(finding("check", "Pressure to act fast",
                             "It says: " + ", ".join(f"“{w}”" for w in words[:4]) + ". Fraudsters rush you so you "
                             "don't check."))
        steps.append(dict(title="Read the email",
                          detail=(f"Phone numbers: {', '.join(phones)}. " if phones else "No phone number. ") +
                                 (f"Pressure words: {', '.join(words)}." if words else "No pressure words.")))

        # 4. Context: bills due, earlier changes.
        due = [b for b in s.bills_by_party[sup["id"]] if b["status"] == "open" and b["issued_at"] <= received_at
               and not s.ledger_by_invoice.get(b["id"])]
        if due:
            b = max(due, key=lambda b: b["amount"])
            f.append(finding("info", f"{name} has a {money(b['amount'])} bill waiting",
                             f"{b['id']} ({b['supplier_ref']}) is due {when(b['due_at'])}. Changes that arrive just "
                             f"before a payment are a classic fraud pattern."))
        earlier = [x for x in s.requests_by_party.get(sup["id"], []) if x["received_at"] < received_at
                   and (received_at - x["received_at"]).days <= 90]
        if earlier:
            f.append(finding("check", "They asked to change details recently too",
                             f"{earlier[-1]['id']} on {when(earlier[-1]['received_at'])}."))
        if new_bank != sup["bank_name"]:
            f.append(finding("info", f"Moving from {sup['bank_name']} to {new_bank}", ""))

        level = top(f)
        code = {"stop": "stop", "check": "phone"}.get(level, "fine")
        first = next((x for x in f if x["level"] == level), None)
        headline = {"stop": "Don't change anything — this looks like fraud",
                    "phone": f"Phone {name} before changing anything",
                    "fine": "Looks genuine"}[code]
        detail = first["detail"] if code != "fine" and first else (
            f"From their usual address, and the new account is in {name}'s name. Still confirm by phone on "
            f"{sup['phone']} before the first payment: it takes a minute.")
        acts = []
        act = lambda title, d="", urgent=False: acts.append(dict(title=title, detail=d, urgent=urgent))  # noqa: E731
        if code == "stop":
            act("Don't reply, and don't use the new details", "Keep paying the account on file "
                f"({sup['bank_name']} ···{sup['account_no'][-4:]}).", urgent=True)
            act(f"Call {name} on {sup['phone']}", "The number on file — not one from the email. Tell them someone "
                "is impersonating them.")
            act("Warn your team", "Fraudsters often try again with a different person.")
        elif code == "phone":
            act(f"Call {name} on {sup['phone']}", "The number on file. Ask them to read out the new account number.",
                urgent=True)
            act("Only update the record once they confirm", "Until then, pay the account on file.")
        else:
            act(f"Confirm on {sup['phone']}, then update {name}'s record",
                f"New account: {new_bank} ···{new_account[-4:]}.")
        letter = dict(to=f"{name} <{sup['email']}>", subject="Please confirm: request to change your bank details",
                      body=f"Hello,\n\nOn {when(received_at)} we received an email from {email} asking us to send "
                           f"your payments to a new account at {new_bank} (ending {new_account[-4:]}).\n\n"
                           f"Before we change anything, please confirm whether this request came from you. We will "
                           f"also call you on {sup['phone']}, the number we have on file. Until we hear from you, we "
                           f"will keep paying your existing account." + self.inv._sign())
        return dict(kind="change", supplier=dict(id=sup["id"], name=name, email=sup["email"], phone=sup["phone"],
                                                  bank=sup["bank_name"], account=sup["account_no"]),
                    asked=dict(from_email=email, new_bank=new_bank, new_account=new_account, account_name=account_name,
                               received_at=received_at),
                    verdict=dict(code=code, tone=TONE[level if level != "info" else "ok"], headline=headline,
                                 detail=detail),
                    findings=f, steps=steps, actions=acts, letter=letter, checked_at=self.now)

    @staticmethod
    def lookalike(dom: str, real: str) -> str | None:
        """How ``dom`` imitates ``real`` (None if it doesn't)."""
        if dom == real or not dom:
            return None
        glyphs = lambda d: d.replace("rn", "m").replace("1", "l").replace("0", "o")  # noqa: E731
        label, real_label = dom.split(".")[0], real.split(".")[0]
        if compact(dom.replace("-", "")) == compact(real.replace("-", "")):
            return "the same name with the punctuation moved"
        if glyphs(dom) == glyphs(real):
            return "letters swapped for lookalike characters"
        if label == real_label:
            return f"the same name with a different ending (.{dom.split('.', 1)[1]})"
        if real_label in label:
            return f"it contains their name, {real_label}, but it's a different domain"
        if osa_distance(dom, real) <= 2:
            return "one or two characters different"
        return None

    # ============================================================ overviews
    def open_bills(self) -> list[dict]:
        out = []
        for b in self.s.invoices.values():
            if b["kind"] == "payable" and b["status"] == "open":
                g = self.guard(b, self.now)
                out.append(dict(id=b["id"], supplier=g["supplier"]["name"], supplier_ref=b["supplier_ref"],
                                amount=b["amount"], issued_at=b["issued_at"], due_at=b["due_at"],
                                verdict=g["verdict"]))
        out.sort(key=lambda x: (-LEVEL[x["verdict"]["code"]], x["due_at"]))
        return out

    def receipt_inbox(self) -> list[dict]:
        out = []
        for rid, r in self.s.receipts.items():
            res = self.check_receipt_id(rid)
            cust = self.s.counterparties.get(r["customer_id"])
            out.append(dict(id=rid, received_at=r["received_at"], customer=cust["name"] if cust else None,
                            invoice_id=r["invoice_id"], channel=r["channel"], amount=res["fields"]["amount"],
                            provider=res["fields"]["provider"], verdict=res["verdict"]))
        out.sort(key=lambda x: x["received_at"], reverse=True)
        return out

    def change_inbox(self) -> list[dict]:
        out = []
        for rid, r in self.s.change_requests.items():
            res = self.check_change(rid)
            out.append(dict(id=rid, received_at=r["received_at"], supplier=res["supplier"]["name"],
                            from_email=r["from_email"], subject=r["subject"], new_bank=r["new_bank"],
                            status=r["status"], verdict=res["verdict"]))
        out.sort(key=lambda x: x["received_at"], reverse=True)
        return out

    @lru_cache(maxsize=1)
    def watchlist(self) -> dict:
        bills = self.open_bills()
        receipts = [r for r in self.receipt_inbox() if r["received_at"] >= self.now - timedelta(days=14)]
        changes = [c for c in self.change_inbox() if c["status"] == "new"]
        # Bills paid twice where one payment can still be stopped.
        live_dupes = []
        for bill_id, txns in self.s.ledger_by_invoice.items():
            out = [t for t in txns if t["direction"] == "out"]
            if len(out) < 2:
                continue
            states = [(t, self.state_at(t, self.now)) for t in out]
            alive = [(t, st) for t, st in states if st["code"] != "failed"]
            if len(alive) >= 2 and any(st["code"] == "in_flight" for _, st in alive):
                live_dupes.append(dict(bill_id=bill_id, supplier=self.s.party(out[0])["name"],
                                       txns=[t["txn_id"] for t, _ in alive], amount=out[0]["amount"]))
        return dict(
            now=self.now,
            bills=dict(total=len(bills), stop=[b for b in bills if b["verdict"]["code"] == "stop"],
                       wait=[b for b in bills if b["verdict"]["code"] == "wait"],
                       check=[b for b in bills if b["verdict"]["code"] == "check"]),
            receipts=dict(total=len(receipts), bad=[r for r in receipts if r["verdict"]["tone"] == "bad"],
                          wait=[r for r in receipts if r["verdict"]["code"] == "wait"]),
            changes=dict(total=len(changes), stop=[c for c in changes if c["verdict"]["code"] == "stop"],
                         phone=[c for c in changes if c["verdict"]["code"] == "phone"]),
            paid_twice=live_dupes,
        )

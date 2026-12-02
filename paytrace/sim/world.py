"""Simulated payment world for the PayTrace demo.

A small online shop in Nigeria ("Demo Shop") takes money from customers and
pays suppliers through three providers, each of which tells only part of the
story and uses its own reference numbers:

* GTBank   – the shop's bank account (NIP transfers in/out, Paystack settlements)
* Paystack – card payments, settled to GTBank the next business day
* OPay     – wallet payments by phone number

The provider names are real; every transaction, failure and outage is invented.

Every payment gets a full timeline (including events that will only happen
after "now"). Only the part up to "now" goes into the visible database; the
whole timeline plus the planted scenario goes into the ground-truth database.
"""
from __future__ import annotations

import json
import math
import random
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from .. import region
from . import names
from .calendar import add_business_days, is_business_day, next_business_day, processing_start

CURRENCY = region.CURRENCY
HOME_BANK = region.HOME_BANK
OTHER_BANKS = list(region.OTHER_BANKS)
# Multiplier on how long each bank takes to credit an NIP transfer (invented, not measured).
BANK_SPEED = {
    "Access Bank": 1.0,
    "UBA": 1.3,
    "Fidelity Bank": 2.2,
    "Zenith Bank": 0.7,
    "First Bank": 1.6,
}
STAFF = list(names.STAFF)
HOME_ACCOUNT = "0123456789"            # Demo Shop's NUBAN account number at GTBank
WALLET_NUMBER = "+234 913 402 7718"    # Demo Shop's OPay merchant number
PHONE_PREFIXES = ["803", "806", "813", "816", "810", "814", "903", "906", "701", "708", "802", "808", "812",
                  "902", "805", "807", "815", "905", "913", "916"]

# How each sending bank's narration shows up on the shop's GTBank statement.
NARRATION_FORMATS = {
    "Access Bank": "NIP/{name}/{ref}",
    "UBA": "{ref} {name}",
    "Fidelity Bank": "NIP FRM {name} {ref}",
    "Zenith Bank": "TRF FROM {name} - {ref}",
    "First Bank": "FBN*{short}*{ref}",
}

REF_STYLES = ["exact", "invoice", "name", "truncated", "typo", "blank"]

DEFAULT_START = datetime(2026, 6, 1)
DEFAULT_NOW = datetime(2026, 12, 2, 9, 0)

# Invented outages (not real incidents at these companies).
OUTAGES = [
    dict(system="wallet", target="OPay",
         start=datetime(2026, 9, 8, 13, 0), end=datetime(2026, 9, 8, 16, 30),
         description="OPay processing outage: payments stuck as pending"),
    dict(system="bank_network", target="Fidelity Bank",
         start=datetime(2026, 10, 14, 10, 0), end=datetime(2026, 10, 15, 9, 30),
         description="Fidelity Bank stopped crediting incoming transfers"),
    # Live incident, still going on at 'now' – the radar should catch it.
    dict(system="bank_network", target="UBA",
         start=datetime(2026, 12, 1, 14, 0), end=datetime(2026, 12, 2, 15, 0),
         description="UBA delayed crediting incoming transfers"),
]


@dataclass
class Party:
    id: str
    name: str
    kind: str
    email: str
    phone: str
    bank: str
    account: str
    created_at: datetime
    habits: dict = field(default_factory=dict)


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat(sep=" ", timespec="seconds") if dt else None


class WorldBuilder:
    def __init__(self, seed: int = 7, start: datetime = DEFAULT_START, now: datetime = DEFAULT_NOW):
        self.seed = seed
        self.rng = random.Random(seed)
        self.start, self.now = start, now
        self.customers: list[Party] = []
        self.suppliers: list[Party] = []
        self.invoices: list[dict] = []
        self.ledger: list[dict] = []
        self.bank: list[dict] = []
        self.charges: list[dict] = []
        self.payouts: list[dict] = []
        self.payout_adjustments: list[tuple[date, float, str]] = []
        self.wallet: list[dict] = []
        self.events: list[dict] = []
        self.truth: dict[str, dict] = {}
        self._txn_seq = 104_000
        self._inv_seq = 20_000
        self._bill_seq = 5_000
        self._used: set[str] = set()
        self.floor: datetime | None = None  # showcase: earliest time a stuck payment may resolve
        self.last_txn: str | None = None
        self.showcase: list[dict] = []
        self.forced_status: dict[str, str] = {}
        # Incoming bank transfers: when the customer actually sent it and the reference they typed
        # (needed to print their bank's receipt in Stage 3).
        self.sent_at: dict[str, datetime] = {}
        self.sent_ref: dict[str, str] = {}
        self.protection = None

    # ------------------------------------------------------------------ helpers
    def _unique(self, make) -> str:
        while True:
            value = make()
            if value not in self._used:
                self._used.add(value)
                return value

    def txn_id(self) -> str:
        self._txn_seq += self.rng.randint(1, 3)
        return f"TXN{self._txn_seq}"

    def digits(self, k: int) -> str:
        return "".join(self.rng.choices("0123456789", k=k))

    def bank_ref(self, bank: str = HOME_BANK, at: datetime | None = None) -> str:
        """An NIP session ID: the sending bank's NIBSS code, the date and time, then 12 digits."""
        code = region.BANK_CODES[bank]
        return self._unique(lambda: f"{code}{at:%y%m%d%H%M%S}{self.digits(12)}")

    def charge_id(self) -> str:
        return self._unique(lambda: "T" + self.digits(15))

    def payout_id(self) -> str:
        return self._unique(lambda: "STL" + self.digits(9))

    def wallet_ref(self, at: datetime) -> str:
        return self._unique(lambda: f"{at:%y%m%d%H%M%S}{self.digits(8)}")

    def account_no(self) -> str:
        return self._unique(lambda: self.rng.choice("0123") + self.digits(9))

    def phone(self) -> str:
        return self._unique(lambda: f"+234 {self.rng.choice(PHONE_PREFIXES)} {self.digits(3)} {self.digits(4)}")

    def weighted(self, options: dict[str, float]) -> str:
        keys = list(options)
        return self.rng.choices(keys, weights=[options[k] for k in keys])[0]

    def lognorm(self, median: float, sigma: float) -> float:
        return median * math.exp(self.rng.gauss(0, sigma))

    def poisson(self, lam: float) -> int:
        limit, k, p = math.exp(-lam), 0, 1.0
        while True:
            p *= self.rng.random()
            if p <= limit:
                return k
            k += 1

    def ev(self, system: str, ref: str, at: datetime, stage: str, code: str | None = None,
           message: str | None = None) -> None:
        self.events.append(dict(system=system, system_ref=ref, at=at, stage=stage, code=code, message=message))

    def bank_hours(self, dt: datetime) -> datetime:
        """When a person at the bank can act on something (a recall, a compliance check): business days 08:00-17:00."""
        if is_business_day(dt.date()) and time(8) <= dt.time() < time(17):
            return dt
        d = dt.date() if (dt.time() < time(8) and is_business_day(dt.date())) else next_business_day(dt.date())
        return datetime.combine(d, time(8)) + timedelta(minutes=self.rng.uniform(0, 90))

    def staff_time(self, dt: datetime) -> datetime:
        """Move a timestamp into office hours, when staff create payments."""
        d = dt.date()
        if not is_business_day(d) or dt.time() >= time(17, 30):
            d = next_business_day(d)
            return datetime.combine(d, time(9)) + timedelta(minutes=self.rng.uniform(0, 300))
        if dt.time() < time(9):
            return datetime.combine(d, time(9)) + timedelta(minutes=self.rng.uniform(0, 120))
        return dt

    def network_leg(self, bank: str, sent_at: datetime) -> tuple[datetime, str | None]:
        """Time for an NIP transfer to be credited by (or arrive from) ``bank``: usually seconds, any time of day."""
        arrive = sent_at + timedelta(seconds=self.lognorm(25 * BANK_SPEED[bank], 0.9))
        hit = None
        for o in OUTAGES:
            if o["system"] == "bank_network" and o["target"] == bank and sent_at < o["end"] and arrive > o["start"]:
                arrive = max(arrive, o["end"] + timedelta(minutes=self.rng.uniform(10, 180)))
                hit = o["description"]
        return arrive, hit

    def wallet_outage(self, at: datetime):
        for o in OUTAGES:
            if o["system"] == "wallet" and o["start"] <= at < o["end"]:
                return o
        return None

    def set_truth(self, txn: str, scenario: str, outcome: str, outcome_at: datetime | None, **kw) -> None:
        row = dict(txn_id=txn, scenario=scenario, cause=None, bank_ref=None, charge_id=None, payout_id=None,
                   wallet_ref=None, extra_bank_ref=None, outcome=outcome, outcome_at=outcome_at, duplicate_of=None)
        row.update(kw)
        self.truth[txn] = row

    # ------------------------------------------------------------ counterparties
    def person_name(self) -> str:
        return f"{self.rng.choice(names.FIRST)} {self.rng.choice(names.LAST)}"

    def company_name(self) -> str:
        return (f"{self.rng.choice(names.COMPANY_A)} {self.rng.choice(names.COMPANY_B)}"
                f"{self.rng.choice(names.COMPANY_SUFFIX)}")

    def make_customers(self, n: int = 300) -> None:
        for i in range(n):
            name = self.company_name() if self.rng.random() < 0.3 else self.person_name()
            slug = re.sub(r"[^a-z]+", ".", name.lower()).strip(".")
            short_fee = self.rng.choice(region.NIP_FEES) if self.rng.random() < 0.08 else 0
            habits = dict(
                ref_style=self.weighted(dict(exact=.35, invoice=.2, name=.15, truncated=.12, typo=.08, blank=.10)),
                rail=self.weighted(dict(gateway=.5, bank=.3, wallet=.2)),
                send_lag_hours=self.rng.choice([0.2, 1, 4, 12, 30]),
                short_pay_fee=short_fee,
                activity=self.rng.paretovariate(1.3),
            )
            created = self.start - timedelta(days=self.rng.randint(0, 700))
            self.customers.append(Party(
                id=f"C{i + 1:04d}", name=name, kind="customer", email=f"{slug}{self.rng.randint(1, 99)}@example.com",
                phone=self.phone(), bank=self.rng.choice(OTHER_BANKS), account=self.account_no(),
                created_at=created, habits=habits))

    def make_suppliers(self, n: int = 40) -> None:
        fixed = list(names.FIXED_FEE_SUPPLIERS)
        for i in range(n):
            if fixed:
                name = fixed.pop(0)
                habits = dict(fixed_amount=float(self.rng.choice([135_000, 269_500, 360_000, 750_000, 1_440_000])),
                              cadence_days=30, rail="bank")
            else:
                name = self.company_name()
                habits = dict(median_amount=round(self.lognorm(750_000, 0.9), -2), cadence_days=self.rng.choice([14, 21, 30]),
                              rail="wallet" if self.rng.random() < 0.15 else "bank")
            created = self.start - timedelta(days=self.rng.randint(60, 900))
            self.suppliers.append(Party(
                id=f"S{i + 1:03d}", name=name, kind="supplier",
                email=f"accounts@{name.split()[0].lower()}{i}.example.com", phone=self.phone(),
                bank=OTHER_BANKS[i % len(OTHER_BANKS)], account=self.account_no(), created_at=created, habits=habits))

    # ----------------------------------------------------------- reference text
    def customer_ref(self, style: str, txn: str, inv: str, name: str) -> str:
        if self.rng.random() < 0.2:  # people aren't perfectly consistent
            style = self.rng.choice(REF_STYLES)
        digits, inv_no = txn[3:], inv.split("-")[1]
        if style == "exact":
            return self.rng.choice([txn, txn.lower(), f"TXN {digits}"])
        if style == "invoice":
            return self.rng.choice([f"INV{inv_no}", f"inv {inv_no}", f"INVOICE {inv_no}", inv_no])
        if style == "name":
            return name.upper()
        if style == "truncated":
            return txn[: self.rng.randint(5, 7)]
        if style == "typo":
            d = list(digits)
            j = self.rng.randrange(len(d) - 1)
            d[j], d[j + 1] = d[j + 1], d[j]
            if d == list(digits):
                d[j] = str((int(d[j]) + 1) % 10)
            return "TXN" + "".join(d)
        return self.rng.choice(["TRANSFER", "PAYMENT", "ORDER", "SHOP", ""])

    def bank_in_narration(self, sender_bank: str, name: str, ref: str) -> str:
        fmt = NARRATION_FORMATS[sender_bank]
        text = fmt.format(name=name.upper()[:16], short=name.upper().replace(" ", "")[:8], ref=ref)
        return " ".join(text[:34].split())

    # --------------------------------------------------------- incoming flows
    def gen_incoming(self) -> None:
        weights = [c.habits["activity"] for c in self.customers]
        d = self.start.date()
        while d <= self.now.date():
            n = self.poisson(22 if d.weekday() < 5 else 12)
            for _ in range(n):
                hour = min(max(self.rng.gauss(14, 4), 0), 23.99)
                t = datetime.combine(d, time()) + timedelta(hours=hour)
                if t <= self.now:
                    self.customer_order(self.rng.choices(self.customers, weights=weights)[0], t)
            d += timedelta(days=1)

    def customer_order(self, cust: Party, t: datetime) -> None:
        self._inv_seq += 1
        inv = f"INV-{self._inv_seq}"
        amount = float(round(min(max(self.lognorm(45_000, 0.9), 1_500), 2_400_000), -1))
        self.invoices.append(dict(id=inv, kind="receivable", counterparty_id=cust.id, amount=amount, currency=CURRENCY,
                                  issued_at=t, due_at=t + timedelta(days=3)))
        rail = cust.habits["rail"] if self.rng.random() < 0.85 else self.rng.choice(["gateway", "bank", "wallet"])
        attempt_at = t
        for _ in range(3):
            outcome = {"gateway": self.in_gateway, "bank": self.in_bank, "wallet": self.in_wallet}[rail](
                cust, inv, amount, attempt_at)
            if outcome != "failed" or self.rng.random() > 0.6:
                break
            attempt_at = attempt_at + timedelta(hours=self.rng.uniform(0.05, 30))
            if attempt_at > self.now:
                break
            if self.rng.random() < 0.4:
                rail = self.rng.choice(["gateway", "bank", "wallet"])

    def ledger_row(self, **kw) -> dict:
        row = dict(txn_id=None, direction=None, counterparty_id=None, invoice_id=None, amount=None, currency=CURRENCY,
                   rail=None, dest_bank=None, dest_account=None, created_at=None, created_by="checkout",
                   internal_status=None, note=None)
        row.update(kw)
        self.ledger.append(row)
        self.last_txn = row["txn_id"]
        return row

    def scen_weights(self, weights: dict[str, float], at: datetime) -> dict[str, float]:
        """Problems are 3x more common in the last few days, so the live demo has things to find."""
        if at >= self.now - timedelta(days=4):
            return {k: (v if k == "normal" else v * 3) for k, v in weights.items()}
        return weights

    def in_gateway(self, cust: Party, inv: str, amount: float, t: datetime, force: str | None = None) -> str:
        txn = self.txn_id()
        self.ledger_row(txn_id=txn, direction="in", counterparty_id=cust.id, invoice_id=inv, amount=amount,
                        rail="gateway", created_at=t)
        scen = force or self.weighted(self.scen_weights(
            dict(normal=.925, declined=.035, payout_held=.025, chargeback=.015), t))
        cid = self.charge_id()
        fee = round(min(amount * 0.015 + (100 if amount >= 2_500 else 0), 2_000), 2)  # Paystack local cards
        charge = dict(charge_id=cid, amount=amount, fee=fee, net=round(amount - fee, 2), currency=CURRENCY,
                      customer_email=cust.email, description=self.rng.choice([f"Order {inv}", "Demo Shop order", f"{inv}"]),
                      merchant_order=txn if self.rng.random() > 0.05 else None, created_at=t, payout_date=None,
                      payout_id=None, txn=txn)
        self.ev("gateway", cid, t, "authorized")
        if scen == "declined":
            code = self.rng.choice(["card_declined", "insufficient_funds", "do_not_honor", "expired_card", "fraud_suspected"])
            at = t + timedelta(seconds=2)
            self.ev("gateway", cid, at, "declined", code, "The card issuer declined the payment")
            charge.update(fee=0.0, net=0.0)
            self.charges.append(charge)
            self.set_truth(txn, "declined", "failed", at, cause=code, charge_id=cid)
            return "failed"
        cap = t + timedelta(seconds=3)
        self.ev("gateway", cid, cap, "captured")
        payout_date = add_business_days(cap.date(), 1)  # Paystack settles the next business day
        cause = None
        if scen == "payout_held":
            self.ev("gateway", cid, cap + timedelta(hours=self.rng.uniform(1, 6)), "payout_held", "RISK_REVIEW",
                    "Charge held for risk review before payout")
            release = add_business_days(cap.date(), self.rng.randint(3, 7))
            self.ev("gateway", cid, datetime.combine(release, time(10)) + timedelta(minutes=self.rng.uniform(0, 300)),
                    "released")
            payout_date = add_business_days(release, 1)
            cause = "gateway_risk_review"
        charge["payout_date"] = payout_date
        self.charges.append(charge)
        if scen == "chargeback":
            disputed = cap + timedelta(days=self.rng.uniform(5, 30))
            reason = self.rng.choice(["fraudulent", "product_not_received", "duplicate"])
            self.ev("gateway", cid, disputed, "disputed", reason, "Cardholder disputed the charge")
            lost = disputed + timedelta(days=7)
            self.ev("gateway", cid, lost, "charged_back", reason, "Dispute lost; funds withdrawn from payouts")
            self.payout_adjustments.append((add_business_days(lost.date(), 1), -round(amount, 2), cid))
            self.set_truth(txn, "chargeback", "reversed", lost, cause=f"chargeback_{reason}", charge_id=cid)
        else:
            # outcome_at is filled in once payouts are built
            self.set_truth(txn, scen, "delivered", None, cause=cause, charge_id=cid)
        return "ok"

    def in_bank(self, cust: Party, inv: str, amount: float, t: datetime, force: str | None = None) -> str:
        txn = self.txn_id()
        self.ledger_row(txn_id=txn, direction="in", counterparty_id=cust.id, invoice_id=inv, amount=amount,
                        rail="bank", created_at=t, note="Customer chose bank transfer")
        scen = force or self.weighted(self.scen_weights(
            dict(normal=.873, never_arrived=.04, delayed=.045, recalled=.012, wrong_amount=.03), t))
        if scen == "never_arrived":
            cause = self.weighted(dict(customer_never_sent=.7, sender_bank_rejected=.3))
            self.set_truth(txn, "never_arrived", "never_arrived", None, cause=cause)
            return "failed"
        send_at = (t + timedelta(hours=self.rng.expovariate(1 / cust.habits["send_lag_hours"]))).replace(microsecond=0)
        arrive, outage = self.network_leg(cust.bank, processing_start(send_at))
        cause = f"outage: {outage}" if outage else None
        if outage and scen == "normal":
            scen = "outage_delayed"
        if scen == "delayed":
            arrive = arrive + timedelta(hours=self.lognorm(5, 0.8))
            cause = self.weighted(dict(sender_bank_compliance_hold=.6, sender_bank_backlog=.4))
        paid = amount
        if scen == "wrong_amount":
            if self.rng.random() < 0.5:
                paid = round(amount * self.rng.choice([0.5, 0.9, 10, 1.1]), 2)
            else:
                paid = round(max(amount + self.rng.choice([-1, 1]) * self.rng.randint(1, 99) * 100, 100.0), 2)
            cause = "customer_typed_wrong_amount"
        elif cust.habits["short_pay_fee"] and self.rng.random() < 0.7:
            paid = round(amount - cust.habits["short_pay_fee"], 2)
            scen = "short_paid" if scen == "normal" else scen
            cause = cause or f"sender_deducted_fee_{cust.habits['short_pay_fee']}"
        ref = self.bank_ref(cust.bank, send_at)  # the session ID is the same on both banks' records
        typed = self.customer_ref(cust.habits["ref_style"], txn, inv, cust.name)
        narration = self.bank_in_narration(cust.bank, cust.name, typed)
        self.sent_at[txn], self.sent_ref[txn] = send_at, typed
        self.bank.append(dict(bank_ref=ref, kind="transfer_in", direction="in", amount=paid, currency=CURRENCY,
                              counterparty_name=cust.name.upper()[:20], counterparty_bank=cust.bank,
                              counterparty_account=cust.account, narration=narration, created_at=arrive,
                              booked_at=arrive, related_ref=None))
        self.ev("bank", ref, arrive, "credited", None, f"Incoming transfer from {cust.bank}")
        if scen == "recalled":
            recall_at = self.bank_hours(datetime.combine(add_business_days(arrive.date(), self.rng.randint(1, 5)), time(10)))
            rref = self.bank_ref(HOME_BANK, recall_at)
            self.ev("bank", ref, recall_at, "recalled", "FRAUD_RECALL", "Sending bank recalled the funds")
            self.bank.append(dict(bank_ref=rref, kind="recall_out", direction="out", amount=paid, currency=CURRENCY,
                                  counterparty_name=cust.name.upper()[:20], counterparty_bank=cust.bank,
                                  counterparty_account=cust.account, narration=f"RECALL {ref} FRAUD", created_at=recall_at,
                                  booked_at=recall_at, related_ref=ref))
            self.ev("bank", rref, recall_at, "debited", "FRAUD_RECALL")
            self.set_truth(txn, "recalled", "reversed", recall_at, cause="sender_reported_fraud", bank_ref=ref,
                           extra_bank_ref=rref)
        else:
            self.set_truth(txn, scen, "delivered", arrive, cause=cause, bank_ref=ref)
        return "ok"

    def in_wallet(self, cust: Party, inv: str, amount: float, t: datetime, force: str | None = None) -> str:
        txn = self.txn_id()
        self.ledger_row(txn_id=txn, direction="in", counterparty_id=cust.id, invoice_id=inv, amount=amount,
                        rail="wallet", created_at=t)
        scen = force or self.weighted(self.scen_weights(dict(normal=.92, failed=.04, reversed=.02, delayed=.02), t))
        ref = self.wallet_ref(t)
        fee = round(min(amount * 0.005, 1_000.0), 2)
        self.wallet.append(dict(wallet_ref=ref, direction="in", amount=amount, fee=fee, currency=CURRENCY,
                                msisdn=cust.phone, counterparty_name=cust.name,
                                message=self.customer_ref(cust.habits["ref_style"], txn, inv, cust.name)[:20],
                                created_at=t))
        self.ev("wallet", ref, t, "initiated")
        outage = self.wallet_outage(t)
        if scen == "failed":
            code = self.rng.choice(["INSUFFICIENT_BALANCE", "WRONG_PIN", "TIMEOUT", "LIMIT_EXCEEDED"])
            at = t + timedelta(seconds=self.rng.uniform(5, 60))
            self.ev("wallet", ref, at, "failed", code)
            self.set_truth(txn, "failed", "failed", at, cause=code, wallet_ref=ref)
            return "failed"
        done = t + timedelta(seconds=self.lognorm(20, 0.8))
        cause = None
        if outage or scen == "delayed":
            self.ev("wallet", ref, t + timedelta(seconds=30), "pending", "NETWORK_TIMEOUT", "Awaiting confirmation")
            done = (outage["end"] if outage else t) + timedelta(hours=self.rng.uniform(0.2, 20 if scen == "delayed" else 2))
            if self.floor:
                done, self.floor = max(done, self.floor), None
            cause = f"outage: {outage['description']}" if outage else "wallet_network_timeout"
            if outage and self.rng.random() < 0.25:
                self.ev("wallet", ref, done, "reversed", "AUTO_REVERSAL", "Timed out during outage; funds returned to sender")
                self.set_truth(txn, "outage_reversed", "reversed", done, cause=cause, wallet_ref=ref)
                return "failed"
        self.ev("wallet", ref, done, "completed")
        if scen == "reversed":
            back = done + timedelta(hours=self.rng.uniform(1, 6))
            self.ev("wallet", ref, back, "reversed", "AUTO_REVERSAL", "Customer disputed / confirmation timeout")
            self.set_truth(txn, "reversed", "reversed", back, cause="wallet_auto_reversal", wallet_ref=ref)
        else:
            self.set_truth(txn, scen if not outage else "outage_delayed", "delivered", done, cause=cause, wallet_ref=ref)
        return "ok"

    def build_payouts(self) -> None:
        by_date: dict[date, list[dict]] = {}
        for ch in self.charges:
            if ch["payout_date"]:
                by_date.setdefault(ch["payout_date"], []).append(ch)
        adjustments: dict[date, list[tuple[float, str]]] = {}
        for d, amt, cid in self.payout_adjustments:
            adjustments.setdefault(d, []).append((amt, cid))
        for d in sorted(set(by_date) | set(adjustments)):
            charges = by_date.get(d, [])
            total = round(sum(c["net"] for c in charges) + sum(a for a, _ in adjustments.get(d, [])), 2)
            po = self.payout_id()
            created = datetime.combine(d, time(0, 30)) + timedelta(minutes=self.rng.uniform(0, 60))
            arrive = datetime.combine(d, time(7)) + timedelta(minutes=self.rng.uniform(0, 90))
            self.payouts.append(dict(payout_id=po, amount=total, currency=CURRENCY, created_at=created,
                                     arrival_date=d, charge_count=len(charges), arrive=arrive))
            self.ev("gateway", po, created, "payout_created")
            self.ev("gateway", po, arrive, "paid")
            ref = self.bank_ref(HOME_BANK, arrive)
            self.bank.append(dict(bank_ref=ref, kind="payout_in", direction="in", amount=total, currency=CURRENCY,
                                  counterparty_name="PAYSTACK PAYMENTS LTD", counterparty_bank="Paystack",
                                  counterparty_account=None, narration=f"PAYSTACK SETTLEMENT {po}", created_at=arrive,
                                  booked_at=arrive, related_ref=None))
            self.ev("bank", ref, arrive, "credited", None, "Gateway payout")
            for c in charges:
                c["payout_id"], c["payout_created"] = po, created
                self.ev("gateway", c["charge_id"], arrive, "paid_out")
                tr = self.truth[c["txn"]]
                tr.update(payout_id=po, bank_ref=tr["bank_ref"] or ref)
                if tr["outcome"] == "delivered":
                    tr["outcome_at"] = arrive

    # --------------------------------------------------------- outgoing flows
    def gen_outgoing(self) -> None:
        for sup in self.suppliers:
            cadence = sup.habits["cadence_days"]
            t = self.start + timedelta(days=self.rng.uniform(0, cadence))
            while t <= self.now + timedelta(days=10):
                self._bill_seq += 1
                bill = f"BILL-{self._bill_seq}"
                amount = sup.habits.get("fixed_amount") or round(self.lognorm(sup.habits["median_amount"], 0.35), 2)
                due = t + timedelta(days=14)
                self.invoices.append(dict(id=bill, kind="payable", counterparty_id=sup.id, amount=amount,
                                          currency=CURRENCY, issued_at=t, due_at=due))
                pay_at = self.staff_time(due - timedelta(days=self.rng.randint(0, 3), hours=self.rng.uniform(0, 8)))
                if pay_at <= self.now:
                    self.pay_supplier(sup, bill, amount, pay_at)
                t += timedelta(days=cadence + self.rng.gauss(0, 2))

    def pay_supplier(self, sup: Party, bill: str, amount: float, at: datetime, created_by: str | None = None,
                     duplicate_of: str | None = None, note: str | None = None, force: str | None = None,
                     force_kind: str | None = None, allow_dup: bool = True) -> str:
        rail = sup.habits["rail"]
        txn = self.txn_id()
        created_by = created_by or self.rng.choice(STAFF)
        dest_bank, dest_acct = (sup.bank, sup.account) if rail == "bank" else (None, sup.phone)
        label, cause = None, None
        if rail == "bank":
            scen = self.weighted(self.scen_weights(dict(
                normal=.88, insufficient_funds=.015, invalid_account=.012, name_mismatch=.02, delayed=.035,
                stuck=.015, compliance_hold=.023), at))
        else:
            scen = self.weighted(self.scen_weights(dict(normal=.95, invalid_account=.03, delayed=.02), at))
        scen = force or scen
        if duplicate_of:
            scen, label = force or "normal", "duplicate"
        elif rail == "bank" and (force_kind or (not force and self.rng.random() < 0.018)):
            kind = force_kind or self.weighted(dict(bec_fraud=.5, account_typo=.3, legit_bank_change=.2))
            label = kind
            if kind == "bec_fraud":
                dest_bank = self.rng.choice([b for b in OTHER_BANKS if b != sup.bank])
                dest_acct = self.account_no()
                if self.rng.random() < 0.6:
                    note = "Bank details updated per supplier email"
                scen, cause = "normal", "payment_redirected_by_fraudster"
            elif kind == "account_typo":
                d = list(dest_acct)
                j = self.rng.randrange(len(d))
                d[j] = str((int(d[j]) + self.rng.randint(1, 9)) % 10)
                dest_acct = "".join(d)
                scen, cause = self.rng.choice(["invalid_account", "name_mismatch"]), "account_number_typo"
            else:
                dest_bank = self.rng.choice([b for b in OTHER_BANKS if b != sup.bank])
                dest_acct = self.account_no()
                sup.bank, sup.account = dest_bank, dest_acct  # the record on file is updated too
                if self.rng.random() < 0.5:
                    note = "Supplier changed bank (confirmed by phone)"
                scen = "normal"
        self.ledger_row(txn_id=txn, direction="out", counterparty_id=sup.id, invoice_id=bill, amount=amount, rail=rail,
                        dest_bank=dest_bank, dest_account=dest_acct, created_at=at, created_by=created_by, note=note)
        if rail == "bank":
            self.out_bank(txn, sup, amount, dest_bank, dest_acct, at, scen, label, cause)
        else:
            self.out_wallet(txn, sup, amount, dest_acct, at, scen, label)
        if duplicate_of:
            self.truth[txn]["duplicate_of"] = duplicate_of
            return txn
        # Staff sometimes pay the same bill twice – far more often when the first one looks "lost".
        p = 0.45 if scen in ("delayed", "stuck") else 0.02
        if allow_dup and self.rng.random() < p:
            later = self.staff_time(at + timedelta(hours=self.rng.uniform(3, 50)))
            if later <= self.now:
                other = self.rng.choice([s for s in STAFF if s != created_by])
                resend_note = "Resent - supplier says not received" if scen in ("delayed", "stuck") else None
                self.pay_supplier(sup, bill, amount, later, created_by=other, duplicate_of=txn, note=resend_note)
        return txn

    # ------------------------------------------------------- showcase cases
    def new_bill(self, sup: Party, amount: float, issued: datetime) -> str:
        self._bill_seq += 1
        bill = f"BILL-{self._bill_seq}"
        self.invoices.append(dict(id=bill, kind="payable", counterparty_id=sup.id, amount=amount, currency=CURRENCY,
                                  issued_at=issued, due_at=issued + timedelta(days=14)))
        return bill

    def new_order(self, cust: Party, amount: float, t: datetime, rail: str, force: str) -> str:
        self._inv_seq += 1
        inv = f"INV-{self._inv_seq}"
        self.invoices.append(dict(id=inv, kind="receivable", counterparty_id=cust.id, amount=amount, currency=CURRENCY,
                                  issued_at=t, due_at=t + timedelta(days=3)))
        {"gateway": self.in_gateway, "bank": self.in_bank, "wallet": self.in_wallet}[rail](cust, inv, amount, t, force)
        return self.last_txn

    def plant_showcase(self) -> None:
        """Hand-picked cases around 'now' so every feature has something to find in the demo."""
        d = lambda *a: datetime(2026, *a)  # noqa: E731
        bank_sups = [s for s in self.suppliers if s.habits["rail"] == "bank" and "fixed_amount" not in s.habits]
        by_bank = lambda b: [s for s in bank_sups if s.bank == b]  # noqa: E731

        def add(txn, title, story):
            self.showcase.append(dict(txn_id=txn, title=title, story=story))

        # 1. A supplier payment debited but never credited by the receiving bank.
        sup = by_bank("Fidelity Bank")[0]
        amt = 714_000.00
        self.floor = d(12, 4, 14, 0)
        txn = self.pay_supplier(sup, self.new_bill(sup, amt, d(11, 9, 10)), amt, d(11, 23, 11, 5), "musa",
                                force="stuck", allow_dup=False)
        add(txn, "Supplier says they were never paid",
            f"{sup.name} called: the 23 Nov transfer never arrived. GTBank shows it debited; nothing since.")

        # 2. Original payment stuck, staff resent it -> paid twice.
        sup = by_bank("First Bank")[0]
        amt = 945_000.00
        bill = self.new_bill(sup, amt, d(11, 16, 9))
        self.floor = d(12, 7, 11, 0)
        first = self.pay_supplier(sup, bill, amt, d(11, 30, 10, 12), "kemi", force="stuck", allow_dup=False)
        second = self.pay_supplier(sup, bill, amt, d(12, 1, 16, 40), "tunde", duplicate_of=first,
                                   note="Resent - supplier says not received")
        add(second, "Paid the same bill twice",
            f"{first} looked lost, so another staff member resent it as {second}. Both are still live.")

        # 3. Live outage at UBA: several payments in flight at once.
        times = [d(12, 1, 14, 20), d(12, 1, 14, 55), d(12, 1, 16, 10), d(12, 2, 8, 15)]
        for sup, t in zip(by_bank("UBA")[:4], times):
            amt = float(round(self.lognorm(540_000, 0.5), -2))
            txn = self.pay_supplier(sup, self.new_bill(sup, amt, t - timedelta(days=13)), amt, t, force="normal",
                                    allow_dup=False)
            add(txn, "Caught in the UBA outage", f"Payment to {sup.name} sent into a live bank outage.")
        uba_custs = [c for c in self.customers if c.bank == "UBA"]
        for c, t in zip(uba_custs[:3], [d(12, 1, 14, 10), d(12, 1, 15, 20), d(12, 1, 19, 5)]):
            c.habits["send_lag_hours"] = 0.2
            txn = self.new_order(c, float(round(self.lognorm(66_000, 0.6), -1)), t, "bank", "normal")
            add(txn, "Customer payment delayed by the outage", f"{c.name} paid from UBA; not arrived yet.")

        # 4. Business email compromise: bank details "updated" by email, large payment to a new account.
        sup = by_bank("Access Bank")[0]
        amt = 2_535_000.00
        txn = self.pay_supplier(sup, self.new_bill(sup, amt, d(11, 20, 9)), amt, d(11, 30, 11, 20), "ngozi",
                                force_kind="bec_fraud", allow_dup=False,
                                note="Bank details updated per supplier email")
        add(txn, "Paid a fraudster", f"Payment for {sup.name} went to a brand-new account after an emailed change.")

        # 5. Supplier says this morning's transfer hasn't arrived, but NIP credited it within a minute.
        sup = by_bank("Zenith Bank")[0]
        amt = 372_150.00
        txn = self.pay_supplier(sup, self.new_bill(sup, amt, d(11, 20, 9)), amt, d(12, 2, 8, 41), "tunde",
                                force="normal", allow_dup=False)
        add(txn, "Supplier says it hasn't arrived (it has)",
            f"{sup.name} says the 08:41 transfer isn't there. Zenith Bank credited it within a minute.")

        # 6. Money came back, but the books still say paid.
        sup = by_bank("First Bank")[1]
        amt = 292_500.00
        txn = self.pay_supplier(sup, self.new_bill(sup, amt, d(11, 10, 9)), amt, d(11, 24, 10, 30), "musa",
                                force="name_mismatch", allow_dup=False)
        self.forced_status[txn] = "completed"
        add(txn, "Books say paid, money came back", "The receiving bank refused it and it was reversed; books never noticed.")

        # 7. Customer says they paid by bank transfer – nothing ever arrived (fake receipt case for Stage 3).
        c = [c for c in self.customers if c.habits["rail"] == "bank"][5]
        txn = self.new_order(c, 192_000.00, d(11, 27, 12, 15), "bank", "never_arrived")
        self.truth[txn]["cause"] = "customer_never_sent"
        add(txn, "Customer insists they paid", f"{c.name} says the transfer went through. No provider has it.")

        # 8. Wallet payment stuck as pending this morning.
        c = [c for c in self.customers if c.habits["rail"] == "wallet"][3]
        self.floor = d(12, 2, 10, 15)
        txn = self.new_order(c, 27_000.00, d(12, 2, 8, 32), "wallet", "delayed")
        add(txn, "OPay payment stuck on pending", f"{c.name}'s OPay payment is pending since 08:32.")

        # 9. Card payment whose settlement is held by the gateway.
        c = [c for c in self.customers if c.habits["rail"] == "gateway"][7]
        txn = self.new_order(c, 389_700.00, d(11, 27, 15, 3), "gateway", "payout_held")
        add(txn, "Card payment held by Paystack", "Customer was charged, but Paystack is holding the settlement.")

    def out_bank(self, txn: str, sup: Party, amount: float, dest_bank: str, dest_acct: str, at: datetime, scen: str,
                 label: str | None, cause: str | None) -> None:
        ref = self.bank_ref(HOME_BANK, at)
        row = dict(bank_ref=ref, kind="transfer_out", direction="out", amount=amount, currency=CURRENCY,
                   counterparty_name=sup.name.upper()[:20], counterparty_bank=dest_bank, counterparty_account=dest_acct,
                   narration=f"PMT {txn} {sup.name.upper()}"[:22], created_at=at, booked_at=None, related_ref=None)
        self.bank.append(row)
        self.ev("bank", ref, at, "initiated")
        p = processing_start(at)
        truth = dict(cause=cause, bank_ref=ref)
        scenario = label or scen
        if scen in ("insufficient_funds", "invalid_account"):
            code, msg = (("51", "Insufficient funds") if scen == "insufficient_funds"
                         else ("07", "Invalid account"))
            at_fail = p + timedelta(seconds=self.rng.uniform(3, 40))
            self.ev("bank", ref, at_fail, "rejected", code, msg)
            truth["cause"] = cause or scen
            self.set_truth(txn, scenario, "failed", at_fail, **truth)
            return
        if scen == "compliance_hold" or (amount > 3_000_000 and self.rng.random() < 0.25):
            self.ev("bank", ref, p + timedelta(minutes=3), "held", "COMPLIANCE_REVIEW", "Payment under compliance review")
            p = datetime.combine(add_business_days(p.date(), self.rng.randint(1, 2)), time(11)) + \
                timedelta(minutes=self.rng.uniform(0, 240))
            self.ev("bank", ref, p, "released")
            truth["cause"] = truth["cause"] or "compliance_review"
            scenario = label or "compliance_hold"
        debited = p + timedelta(seconds=self.rng.uniform(2, 10))
        row["booked_at"] = debited
        self.ev("bank", ref, debited, "debited")
        sent = debited + timedelta(seconds=1)
        self.ev("bank", ref, sent, "sent_to_network", None, f"Sent to {dest_bank}")
        arrive, outage = self.network_leg(dest_bank, sent)
        if outage:
            truth["cause"] = truth["cause"] or f"outage: {outage}"
            scenario = label or ("outage_delayed" if scen == "normal" else scenario)
        if scen == "name_mismatch":
            self.ev("bank", ref, arrive, "rejected_by_beneficiary", "57",
                    "Transaction not permitted to receiver: the account name doesn't match the beneficiary")
            truth["cause"] = cause or "beneficiary_name_mismatch"
            self.returned(txn, ref, sup, amount, arrive, truth, scenario, "57")
            return
        if scen == "delayed":
            if self.rng.random() < 0.5:
                self.ev("bank", ref, arrive, "beneficiary_pending", "91", "Beneficiary bank not available")
            arrive = arrive + timedelta(hours=self.lognorm(6, 0.8))
            truth["cause"] = "beneficiary_bank_backlog"
        if scen == "stuck":
            resolve = arrive + timedelta(days=self.rng.uniform(4, 9))
            if self.floor:
                resolve, self.floor = max(resolve, self.floor), None
            truth["cause"] = "lost_in_beneficiary_bank_queue"
            if self.rng.random() < 0.4:
                self.ev("bank", ref, resolve, "rejected_by_beneficiary", "97", "Timeout waiting for response from destination")
                self.returned(txn, ref, sup, amount, resolve, truth, "stuck", "97")
                return
            arrive = resolve
        self.ev("bank", ref, arrive, "credited_at_beneficiary")
        self.set_truth(txn, scenario, "delivered", arrive, **truth)

    def returned(self, txn: str, ref: str, sup: Party, amount: float, at: datetime, truth: dict, scenario: str,
                 code: str) -> None:
        back = at + timedelta(hours=self.rng.uniform(0.5, 22))  # failed NIP transfers are reversed within 24 hours
        rref = self.bank_ref(HOME_BANK, back)
        self.ev("bank", ref, back, "returned", code, "Reversed: the full amount is back in your account")
        self.bank.append(dict(bank_ref=rref, kind="return_in", direction="in", amount=amount, currency=CURRENCY,
                              counterparty_name=sup.name.upper()[:20], counterparty_bank=None, counterparty_account=None,
                              narration=f"REVERSAL {ref[-12:]} {code}", created_at=back, booked_at=back, related_ref=ref))
        self.ev("bank", rref, back, "credited", code)
        truth = dict(truth, extra_bank_ref=rref)
        self.set_truth(txn, scenario, "returned", back, **truth)

    def out_wallet(self, txn: str, sup: Party, amount: float, phone: str, at: datetime, scen: str,
                   label: str | None) -> None:
        ref = self.wallet_ref(at)
        self.wallet.append(dict(wallet_ref=ref, direction="out", amount=amount, fee=10.0,
                                currency=CURRENCY, msisdn=phone, counterparty_name=sup.name, message=txn, created_at=at))
        self.ev("wallet", ref, at, "initiated")
        if scen == "invalid_account":
            t = at + timedelta(seconds=10)
            self.ev("wallet", ref, t, "failed", "INVALID_NUMBER", "Recipient number not registered")
            self.set_truth(txn, label or scen, "failed", t, cause="invalid_recipient_number", wallet_ref=ref)
            return
        done = at + timedelta(seconds=self.lognorm(30, 0.8))
        outage = self.wallet_outage(at)
        cause = None
        if outage or scen == "delayed":
            self.ev("wallet", ref, at + timedelta(seconds=30), "pending", "NETWORK_TIMEOUT")
            done = (outage["end"] if outage else at) + timedelta(hours=self.rng.uniform(0.3, 6))
            cause = f"outage: {outage['description']}" if outage else "wallet_network_timeout"
        self.ev("wallet", ref, done, "completed")
        self.set_truth(txn, label or (scen if not outage else "outage_delayed"), "delivered", done, cause=cause,
                       wallet_ref=ref)

    # ---------------------------------------------------- business's own view
    def settle_internal_status(self) -> None:
        """What the shop's own system believes – deliberately incomplete/stale."""
        paid_invoices = set()
        for row in self.ledger:
            tr = self.truth[row["txn_id"]]
            seen = tr["outcome_at"] is not None and tr["outcome_at"] <= self.now
            r = self.rng.random()
            if row["direction"] == "in":
                status = "awaiting_funds"
                if tr["outcome"] == "delivered" and seen and r < 0.88:
                    status = "completed"
                elif tr["outcome"] == "failed" and seen and r < 0.9:
                    status = "failed"
                elif tr["outcome"] == "reversed" and r < 0.8:
                    status = "completed"  # reversal not noticed yet
            else:
                status = "sent"
                if tr["outcome"] == "delivered" and seen and r < 0.88:
                    status = "completed"
                elif tr["outcome"] == "failed" and seen and r < 0.85:
                    status = "failed"
                elif tr["outcome"] == "returned" and r < 0.5:
                    status = "completed"  # return not noticed yet
            status = getattr(self, "forced_status", {}).get(row["txn_id"], status)
            row["internal_status"] = status
            if status == "completed":
                paid_invoices.add(row["invoice_id"])
        for inv in self.invoices:
            inv["status"] = "paid" if inv["id"] in paid_invoices else "open"

    # ------------------------------------------------------------------ build
    def build(self) -> "WorldBuilder":
        self.make_customers()
        self.make_suppliers()
        self.gen_incoming()
        self.gen_outgoing()
        self.plant_showcase()
        self.build_payouts()
        # Stage 3 material uses its own random generator, so everything above stays exactly the same.
        from .protection import ProtectionPlanter
        main_rng, self.rng = self.rng, random.Random(self.seed * 7919 + 3)
        self.protection = ProtectionPlanter(self).run()
        self.rng = main_rng
        self.settle_internal_status()
        return self

    # ------------------------------------------------------------------ write
    def write(self, visible, truth) -> dict:
        now = self.now
        visible_events = sorted((e for e in self.events if e["at"] <= now), key=lambda e: e["at"])
        latest: dict[tuple[str, str], dict] = {}
        for e in visible_events:
            latest[(e["system"], e["system_ref"])] = e

        def status_of(system: str, ref: str, default: str) -> str:
            e = latest.get((system, ref))
            return e["stage"] if e else default

        visible.executemany("INSERT INTO meta VALUES (?, ?)", [
            ("now", iso(now)), ("business_name", region.BUSINESS), ("currency", CURRENCY), ("home_bank", HOME_BANK),
            ("gateway", region.GATEWAY), ("wallet", region.WALLET), ("country", region.COUNTRY), ("history_start", iso(self.start)),
            ("home_account", HOME_ACCOUNT), ("wallet_number", WALLET_NUMBER),
        ])
        visible.executemany(
            "INSERT INTO counterparties VALUES (:id, :name, :kind, :email, :phone, :bank_name, :account_no, :created_at)",
            [dict(id=p.id, name=p.name, kind=p.kind, email=p.email, phone=p.phone, bank_name=p.bank,
                  account_no=p.account, created_at=iso(p.created_at)) for p in self.customers + self.suppliers])
        visible.executemany(
            "INSERT INTO invoices VALUES (:id, :kind, :counterparty_id, :amount, :currency, :issued_at, :due_at, :status,"
            " :supplier_ref)",
            [dict(i, issued_at=iso(i["issued_at"]), due_at=iso(i["due_at"]), supplier_ref=i.get("supplier_ref"))
             for i in self.invoices if i["issued_at"] <= now])
        visible.executemany(
            "INSERT INTO ledger_payments VALUES (:txn_id, :direction, :counterparty_id, :invoice_id, :amount, :currency,"
            " :rail, :dest_bank, :dest_account, :created_at, :created_by, :internal_status, :note)",
            [dict(r, created_at=iso(r["created_at"])) for r in self.ledger])
        visible.executemany(
            "INSERT INTO bank_transactions VALUES (:bank_ref, :kind, :direction, :amount, :currency, :counterparty_name,"
            " :counterparty_bank, :counterparty_account, :narration, :created_at, :booked_at, :status, :related_ref,"
            " :sender_ref)",
            [dict(b, created_at=iso(b["created_at"]), sender_ref=b.get("sender_ref"),
                  booked_at=iso(b["booked_at"]) if b["booked_at"] and b["booked_at"] <= now else None,
                  status=status_of("bank", b["bank_ref"], "pending"))
             for b in self.bank if b["created_at"] <= now])
        visible.executemany(
            "INSERT INTO gateway_charges VALUES (:charge_id, :amount, :fee, :net, :currency, :customer_email,"
            " :description, :merchant_order, :created_at, :status, :payout_id)",
            [dict(c, created_at=iso(c["created_at"]), status=status_of("gateway", c["charge_id"], "authorized"),
                  payout_id=c["payout_id"] if c["payout_id"] and c["payout_created"] <= now else None)
             for c in self.charges if c["created_at"] <= now])
        visible.executemany(
            "INSERT INTO gateway_payouts VALUES (:payout_id, :amount, :currency, :created_at, :arrival_date, :status,"
            " :charge_count)",
            [dict(p, created_at=iso(p["created_at"]), arrival_date=p["arrival_date"].isoformat(),
                  status="paid" if p["arrive"] <= now else "in_transit")
             for p in self.payouts if p["created_at"] <= now])
        visible.executemany(
            "INSERT INTO wallet_transactions VALUES (:wallet_ref, :direction, :amount, :fee, :currency, :msisdn,"
            " :counterparty_name, :message, :created_at, :status)",
            [dict(w, created_at=iso(w["created_at"]), status=status_of("wallet", w["wallet_ref"], "initiated"))
             for w in self.wallet if w["created_at"] <= now])
        visible.executemany(
            "INSERT INTO status_events (system, system_ref, at, stage, code, message)"
            " VALUES (:system, :system_ref, :at, :stage, :code, :message)",
            [dict(e, at=iso(e["at"])) for e in visible_events])
        if self.protection:
            self.protection.write(visible, truth)
        visible.commit()

        truth.executemany(
            "INSERT INTO truth_payments VALUES (:txn_id, :scenario, :cause, :bank_ref, :charge_id, :payout_id,"
            " :wallet_ref, :extra_bank_ref, :outcome, :outcome_at, :duplicate_of)",
            [dict(t, outcome_at=iso(t["outcome_at"])) for t in self.truth.values()])
        truth.executemany(
            "INSERT INTO truth_events (system, system_ref, at, stage, code, message)"
            " VALUES (:system, :system_ref, :at, :stage, :code, :message)",
            [dict(e, at=iso(e["at"])) for e in sorted(self.events, key=lambda e: e["at"])])
        truth.executemany(
            "INSERT INTO truth_outages VALUES (:system, :target, :start, :end, :description)",
            [dict(o, start=iso(o["start"]), end=iso(o["end"])) for o in OUTAGES])
        truth.executemany("INSERT INTO truth_showcase VALUES (:txn_id, :title, :story)", self.showcase)
        truth.executemany(
            "INSERT INTO truth_habits VALUES (?, ?)",
            [(p.id, json.dumps(p.habits)) for p in self.customers + self.suppliers])
        truth.commit()
        return dict(events_total=len(self.events), events_visible=len(visible_events))

"""Database layout for PayTrace.

Two separate SQLite files:

* ``data/paytrace.db``     – everything the business and the AI agent can see:
  its own ledger, invoices, and what each payment provider reports *as of now*.
* ``data/ground_truth.db`` – the simulator's answer key (what really happened,
  including events that haven't happened yet). The agent never reads this; it
  is only used to score the models and to explain the demo.

Both live in ``data/`` unless ``PAYTRACE_DATA_DIR`` points somewhere else (the Vercel entry point uses /tmp,
the only folder it can write to).
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("PAYTRACE_DATA_DIR") or ROOT / "data")
VISIBLE_DB = DATA_DIR / "paytrace.db"
TRUTH_DB = DATA_DIR / "ground_truth.db"

VISIBLE_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);

-- Customers and suppliers, with the bank details the business has on file.
CREATE TABLE counterparties (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,              -- customer | supplier
    email TEXT,
    phone TEXT,
    bank_name TEXT,
    account_no TEXT,
    created_at TEXT
);

-- The books: what customers owe the business and what it owes suppliers.
CREATE TABLE invoices (
    id TEXT PRIMARY KEY,             -- INV-xxxxx (receivable) | BILL-xxxx (payable)
    kind TEXT NOT NULL,              -- receivable | payable
    counterparty_id TEXT NOT NULL,
    amount REAL NOT NULL,
    currency TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    due_at TEXT,
    status TEXT NOT NULL,            -- open | paid  (as the business believes)
    supplier_ref TEXT                -- the supplier's own invoice number (bills only)
);

-- The business's own payment records. internal_status is often stale.
CREATE TABLE ledger_payments (
    txn_id TEXT PRIMARY KEY,         -- TXNnnnnnn
    direction TEXT NOT NULL,         -- in | out
    counterparty_id TEXT NOT NULL,
    invoice_id TEXT,
    amount REAL NOT NULL,
    currency TEXT NOT NULL,
    rail TEXT NOT NULL,              -- bank | gateway | wallet
    dest_bank TEXT,                  -- outgoing bank transfers only
    dest_account TEXT,               -- outgoing: bank account or wallet phone
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,        -- staff username, or 'checkout'
    internal_status TEXT NOT NULL,   -- awaiting_funds | sent | completed | failed
    note TEXT
);

-- GTBank: the business's bank account (statement + NIP transfers). bank_ref is the NIP session ID.
CREATE TABLE bank_transactions (
    bank_ref TEXT PRIMARY KEY,       -- HBnnnnnnnnnn
    kind TEXT NOT NULL,              -- transfer_out | transfer_in | payout_in | return_in | recall_out
    direction TEXT NOT NULL,         -- in | out
    amount REAL NOT NULL,
    currency TEXT NOT NULL,
    counterparty_name TEXT,
    counterparty_bank TEXT,
    counterparty_account TEXT,
    narration TEXT,                  -- free text, often mangled / truncated
    created_at TEXT NOT NULL,
    booked_at TEXT,                  -- when money actually moved (NULL = not yet)
    status TEXT NOT NULL,
    related_ref TEXT,                -- e.g. a return points at the original transfer
    sender_ref TEXT                  -- incoming transfers: the sending bank's own transaction ID
);

-- Paystack: card payments.
CREATE TABLE gateway_charges (
    charge_id TEXT PRIMARY KEY,      -- T + 15 digits
    amount REAL NOT NULL,
    fee REAL NOT NULL,
    net REAL NOT NULL,
    currency TEXT NOT NULL,
    customer_email TEXT,
    description TEXT,
    merchant_order TEXT,             -- usually the TXN id, sometimes missing
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    payout_id TEXT
);

-- Paystack settles charges to GTBank the next business day, in daily batches.
CREATE TABLE gateway_payouts (
    payout_id TEXT PRIMARY KEY,      -- po_xxxxxxxxxx
    amount REAL NOT NULL,
    currency TEXT NOT NULL,
    created_at TEXT NOT NULL,
    arrival_date TEXT NOT NULL,
    status TEXT NOT NULL,            -- in_transit | paid
    charge_count INTEGER NOT NULL
);

-- OPay: wallet payments by phone number.
CREATE TABLE wallet_transactions (
    wallet_ref TEXT PRIMARY KEY,     -- MWnnnnnnnnn
    direction TEXT NOT NULL,
    amount REAL NOT NULL,
    fee REAL NOT NULL,
    currency TEXT NOT NULL,
    msisdn TEXT,                     -- the other party's phone number
    counterparty_name TEXT,
    message TEXT,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL
);

-- Every status change any provider has reported so far.
CREATE TABLE status_events (
    id INTEGER PRIMARY KEY,
    system TEXT NOT NULL,            -- bank | gateway | wallet
    system_ref TEXT NOT NULL,
    at TEXT NOT NULL,
    stage TEXT NOT NULL,
    code TEXT,
    message TEXT
);

-- Stage 3: proofs of payment customers sent ("I've paid" receipts), pasted in as text.
CREATE TABLE receipts (
    id TEXT PRIMARY KEY,             -- RCP-nnnn
    received_at TEXT NOT NULL,
    customer_id TEXT,                -- who sent it
    invoice_id TEXT,                 -- the order it is meant to pay
    channel TEXT,                    -- bank | wallet
    text TEXT NOT NULL
);

-- Stage 3: emails asking to change a supplier's bank details.
CREATE TABLE change_requests (
    id TEXT PRIMARY KEY,             -- CHG-nnn
    received_at TEXT NOT NULL,
    supplier_id TEXT NOT NULL,       -- the supplier the email claims to be from
    from_name TEXT,
    from_email TEXT,
    subject TEXT,
    body TEXT,
    new_bank TEXT,
    new_account TEXT,
    account_name TEXT,               -- the account name the email gives
    status TEXT NOT NULL             -- new | acted_on
);

-- Stage 3: the NIBSS name enquiry service (who really holds an account), one lookup at a time.
CREATE TABLE name_check (
    bank TEXT NOT NULL,
    account_no TEXT NOT NULL,
    holder_name TEXT NOT NULL,
    PRIMARY KEY (bank, account_no)
);

CREATE INDEX ix_events_ref ON status_events(system, system_ref);
CREATE INDEX ix_ledger_cp ON ledger_payments(counterparty_id);
CREATE INDEX ix_bank_booked ON bank_transactions(booked_at);
"""

TRUTH_SCHEMA = """
CREATE TABLE truth_payments (
    txn_id TEXT PRIMARY KEY,
    scenario TEXT NOT NULL,          -- what was planted
    cause TEXT,                      -- the real reason behind a problem
    bank_ref TEXT,
    charge_id TEXT,
    payout_id TEXT,
    wallet_ref TEXT,
    extra_bank_ref TEXT,             -- return / recall line
    outcome TEXT NOT NULL,           -- delivered | failed | returned | reversed | never_arrived
    outcome_at TEXT,                 -- may be after 'now'
    duplicate_of TEXT
);

CREATE TABLE truth_events (           -- full timeline, including the future
    id INTEGER PRIMARY KEY,
    system TEXT, system_ref TEXT, at TEXT, stage TEXT, code TEXT, message TEXT
);

CREATE TABLE truth_outages (
    system TEXT, target TEXT, start_at TEXT, end_at TEXT, description TEXT
);

CREATE TABLE truth_showcase (         -- hand-picked demo cases
    txn_id TEXT PRIMARY KEY, title TEXT, story TEXT
);

CREATE TABLE truth_bills (            -- bills that are copies, or look like copies but aren't
    bill_id TEXT PRIMARY KEY, kind TEXT, copy_of TEXT, note TEXT
);

CREATE TABLE truth_receipts (
    receipt_id TEXT PRIMARY KEY,
    kind TEXT,                       -- genuine | genuine_short | in_transit | fabricated | edited_amount | ...
    expect TEXT,                     -- real | wait | fake  (what a good checker should say)
    txn_id TEXT,
    note TEXT
);

CREATE TABLE truth_change_requests (
    request_id TEXT PRIMARY KEY, kind TEXT, tactic TEXT   -- kind: fraud | legit
);

CREATE TABLE truth_protect_showcase (
    feature TEXT, ref TEXT, title TEXT, story TEXT, answer TEXT
);

CREATE TABLE truth_habits (
    counterparty_id TEXT PRIMARY KEY,
    habits_json TEXT
);
"""


def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def create_fresh(path: Path, schema: str) -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = connect(path)
    conn.executescript(schema)
    return conn

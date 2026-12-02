# PayTrace

[![tests](https://github.com/Mocdew/PayTrace/actions/workflows/tests.yml/badge.svg)](https://github.com/Mocdew/PayTrace/actions/workflows/tests.yml)

**An AI agent for small Nigerian businesses that finds out what happened to a payment.**

Paste a transaction ID or an NIP session ID and PayTrace traces it across the shop's GTBank account, Paystack and
OPay. It
tells you where the money is right now, whether it's *actually* late, why it went wrong, and what to do, with the
letter already drafted. It also checks *before* money moves: it stops you paying the same bill twice, catches fake
"I've paid" receipts, and flags emails asking you to change a supplier's bank details.

Everything runs on a simulated shop with six months of payment history in naira. The agent is scored against a
hidden answer key it never sees.

> **About the names.** GTBank, Paystack, OPay, Access Bank, Zenith Bank, First Bank, UBA and Fidelity Bank are real
> companies, used so the demo feels familiar to a Nigerian reader. PayTrace has no connection to any of them and no
> access to their systems. Every transaction, customer, supplier, failed transfer, outage and receipt in the demo is
> invented by the simulator and says nothing about how these companies actually perform.

![The agent's report for a card payment the gateway is holding](docs/screenshots/investigate.png)

## The problem

A small online shop in Lagos gets paid three ways: bank transfer (NIP), card (through Paystack) and OPay. When a
customer says "I paid" and sends a screenshot, or a supplier says they never got the transfer, the owner has to log in
to three dashboards, each showing only part of the story, each with its own reference format.

- A bank transfer's narration is whatever the customer typed, and the bank cuts it short. Only the 30-digit NIP
  session ID is reliable.
- A card payment shows up as a Paystack transaction, then a next-business-day settlement batch, then a single line on
  the GTBank statement.
- NIP transfers land in seconds, so "debited but not credited" for an hour is a real problem. A card sale on Friday
  night that settles on Monday (or Tuesday, after a public holiday) is not.
- Fake "I've paid" receipts are common. A real one carries a session ID that starts with the sending bank's NIBSS
  code and contains the transfer date and time.

Working out *where the money is* and *whether to worry* takes the owner an hour, every time. PayTrace does it in
a second and shows its working.

## What it does

### Investigate: "where's my money?"

Type a transaction ID, an NIP session ID, a Paystack or OPay reference, an invoice number, a naira amount or a
name. The agent:

1. finds the payment in the shop's books
2. finds it at the right provider with a **matching model**, even when the reference is mangled or missing
3. follows the money through Paystack settlements, reversals and recalls
4. shows **where the money is right now** on a money map
5. compares how long it has taken with how long that kind of payment normally takes
6. diagnoses the **cause** in plain English
7. checks for **double payments**, **payments to a fraudster's account** and **books that disagree with reality**
8. lists what to do and **drafts the letter**: a trace request, a recall, or a reminder to the customer

Every step is shown, and every investigation is saved in Case history.

### Ask about this payment

Under each report is a chat box. With an `ANTHROPIC_API_KEY` set, **Claude** answers questions like "when will I
get it?" or "rewrite the letter more firmly". Without a key, an **offline helper** answers from the right part of
the report. Either way the answer comes only from the agent's report, never from guesswork.

![Chat about a payment](docs/screenshots/chat.png)

### Protect: catch it before the money moves

- **Before you pay.** Pick a bill and get **Safe to pay**, **Check first** or **Don't pay**, with the reason: it's
  already paid, a payment for it is still on its way, it's a copy of another bill under a slightly different
  number (`UP02294-COPY`, `REMINDER UP02294`), or the bank's name check says the account belongs to someone else.
- **Receipt checker.** Paste a customer's "I've paid" receipt. PayTrace checks it *could* be real (paid to your
  account, a session ID that starts with the sending bank's NIBSS code, a date inside it that matches the receipt),
  then looks for the money by session ID. It recognises **edited
  amounts**, **reused receipts**, **someone else's receipt**, **impossible receipts** and **reversed payments**.
- **Bank-detail change.** For an email saying "we've changed our bank details", PayTrace checks for lookalike sender
  addresses (`coastal-31` vs `coastal31`), who the NIBSS name enquiry says holds the new account, and pressure to rush.

![The Protect screen](docs/screenshots/protect.png)

## How it works

```mermaid
flowchart LR
    SIM["Simulator<br/>6 months of a shop's payments,<br/>with planted problems"] --> VIS[("paytrace.db<br/>what the business can see")]
    SIM --> KEY[("ground_truth.db<br/>the answer key")]
    VIS --> AGENT["Investigator agent<br/>matching model · timing · diagnosis"]
    VIS --> PROT["Protect checks<br/>bills · receipts · bank changes"]
    AGENT --> WEB["Web app<br/>Investigate · Protect · Case history"]
    PROT --> WEB
    AGENT --> CHAT["Chat<br/>Claude, or offline helper"]
    CHAT --> WEB
    KEY -. only the scorecards read it .-> EVAL["Scorecards + tests"]
    AGENT -.-> EVAL
    PROT -.-> EVAL
```

**A realistic simulated world.** Real bank data isn't available for a project like this, so PayTrace builds its
own: a Nigerian shop with 300 customers, 40 suppliers and about 4,000 payments in naira, through GTBank, Paystack
and OPay, with customers and suppliers at Access, Zenith, First Bank, UBA and Fidelity. Each customer has habits (how
they write the narration, whether they take their NIP charge of ₦10.75, ₦26.88 or ₦53.75 out of what they send) and
each provider has its own rules: NIP transfers 24/7 with real NIBSS response codes (51, 07, 57, 91, 97) and full
reversals of failed transfers within 24 hours, Paystack's 1.5% + ₦100 fee and next-business-day settlement, Nigerian
public holidays. The simulator plants the problems a real shop sees: declines, "debited but not credited" transfers,
refused-and-reversed payments, chargebacks, double payments, fake receipts, bank-detail fraud and outages.

**An answer key the agent never sees.** The simulator writes two databases: what the business can see "now", and
what really happened, including the future. The agent and the app only open the first. The scorecards compare the
agent's answers with the second. That's how the numbers below are honest.

**A matching model that teaches itself.** Nobody labels which bank line belongs to which payment. Payments where the
reference contains the exact ID and the amount matches are certain, so those train a logistic-regression model.
Each of those easy cases is then shown again with the reference hidden or mangled and the amount shaved by a fee,
so the model learns to match on account, name, amount patterns and timing instead.

**Checks replayed at the moment of decision.** The "before you pay" guard is scored by replaying every past
supplier payment at the second before it was made, seeing only what was known then.

**Claude only puts the facts into words.** The investigation itself is deterministic Python. Claude
(`claude-opus-5-5`) gets the finished report and the question, and is told to answer only from the report. If
Claude is unavailable, declines, or the daily cap for the demo is reached, the offline helper answers instead, so
the chat never breaks.

## How I know it works

Scored against the hidden answer key (full reports: [Stage 2](reports/stage2_scorecard.md),
[Stage 3](reports/stage3_scorecard.md)):

| Check | Result |
|---|---|
| Linked to the right provider record | **3,965 / 3,968 (99.9%)**, no wrong links |
| "Where is the money right now?" | **99.9%** correct |
| Cause of failed, refused or reversed payments | **168 / 168** |
| Bill paid twice | 13 caught, 0 missed, 0 false alarms |
| Paid to a fraudster's account | 2 caught, 0 missed, 0 false alarms |
| Before you pay, replayed on every past supplier payment | **17 / 17 bad payments stopped**, 0 of 310 good ones wrongly stopped |
| Fake receipts | **25 / 26 caught**, the 26th told "not here yet" (its bank, UBA, has a simulated outage); none accepted. 19 / 19 real ones confirmed |
| Fraudulent bank-detail emails | 10 / 11 called fraud, the 11th sent to a phone check, none let through |

There are also 35 automated tests (`tests/`), which GitHub runs on every change. They check the scores above
don't slip, that the agent can't see the answer key, that every demo case gets a full report, and that the chat
falls back correctly when Claude fails.

## Limits, and what it would take to go live

These numbers come from simulated data, built alongside the agent. Real data is messier, so expect lower scores.

- **Data access is the hard part.** A real version needs read access to each business's bank account (through
  open banking, which Nigeria is still rolling out, or an aggregator such as Mono), Paystack and OPay. That means a partnership or aggregator for every provider,
  compliance work, and businesses willing to grant access to a new tool. This project simulates that layer.
- **Real fraudsters adapt.** The receipt checker knows six simulated layouts. Real receipts come in many more, and
  photos of receipts would need an image model.
- **Not built:** predicting delays before they happen, and spotting a provider outage from many payments stuck
  at once. The demo has a live (simulated) UBA outage the agent doesn't flag as one yet.

## Run it

Needs Python 3.9+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build_world.py          # builds data/ (under a second)
.venv/bin/python scripts/serve.py                # then open http://127.0.0.1:8000
```

To have Claude answer in the chat, set `ANTHROPIC_API_KEY` before starting the server. Optional settings:
`PAYTRACE_CLAUDE_MODEL` (default `claude-opus-5-5`) and `PAYTRACE_CLAUDE_DAILY_LIMIT` (default 200 Claude answers
a day, then the offline helper takes over).

Tests and scorecards:

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/python scripts/evaluate.py             # Stage 2 scorecard
.venv/bin/python scripts/evaluate_protection.py  # Stage 3 scorecard (add --misses to list errors)
```

Use `build_world.py --seed N` for a different random world. The demo cases are listed in
[DEMO_CASES.md](DEMO_CASES.md).

## Put it online for free

**Vercel** (free Hobby plan, no card needed). `index.py` is the entry point Vercel looks for, and
`vercel.json` keeps tests and screenshots out of the upload.

1. Sign in at [vercel.com](https://vercel.com) with your GitHub account.
2. Click **Add New → Project**, pick this repository and click **Deploy**. No settings to change.
3. Optional: under the project's **Settings → Environment Variables**, add `ANTHROPIC_API_KEY` to turn on
   Claude in the chat, then redeploy.

Every push to `main` redeploys. Vercel keeps no files between starts, so the app rebuilds the demo data in
`/tmp` on each cold start (under a second), and case history resets whenever Vercel starts a fresh copy.

**Docker.** The `Dockerfile` builds a self-contained image with the demo data baked in. It runs on any Docker
host and listens on `$PORT` (default 7860). The `deploy to Hugging Face` workflow pushes it to a Hugging Face
Space once `HF_TOKEN` and `HF_SPACE` are set, but Docker Spaces need a paid Hugging Face plan.

## More screens

| Home | Demo cases |
|---|---|
| ![Home](docs/screenshots/home.png) | ![Demo cases](docs/screenshots/demo-cases.png) |

## Project layout

```
paytrace/
  agent.py           the investigator agent
  linking.py         self-taught matching model (logistic regression)
  timing.py          how long payments normally take
  knowledge.py       provider status codes explained in plain English
  protect.py         the three Protect checks
  ask.py             chat: Claude, or the offline helper
  store.py, text.py  in-memory view of the books; fuzzy reference and name matching
  db.py, cases.py    database layout; case history
  sim/               the payment-world simulator (calendar, names, planted problems)
  web/               FastAPI app and the HTML/CSS/JS screens
scripts/             build the world, serve the app, score the agent
tests/               automated tests (run on GitHub for every change)
reports/             scorecards
deploy/              Hugging Face Space card
Dockerfile           image for hosting
```

Built with Python, FastAPI, scikit-learn and the Anthropic SDK.

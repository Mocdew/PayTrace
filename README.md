# PayTrace

[![tests](https://github.com/Mocdew/PayTrace/actions/workflows/tests.yml/badge.svg)](https://github.com/Mocdew/PayTrace/actions/workflows/tests.yml)

**An AI agent that finds out what happened to a payment, for small Nigerian businesses.**

**Live demo: [paytrace-rose.vercel.app](https://paytrace-rose.vercel.app/)**

Paste a transaction ID and PayTrace traces it across the shop's GTBank account, Paystack and OPay. It tells you
where the money is right now, whether it's actually late, why, and what to do next, with the letter already drafted.

![The agent's report for a card payment the gateway is holding](docs/screenshots/investigate.png)

> Everything runs on a simulated shop. GTBank, Paystack, OPay and the other banks named are real companies with no
> connection to this project; every transaction, failure and receipt is invented.

## What it does

- **Investigate.** Finds a payment from an ID, reference, invoice, amount or name. It matches it to the right
  provider record even when the reference is mangled, shows where the money is, explains the cause and drafts the
  next step.
- **Ask about this payment.** A chat under each report. Claude answers when `ANTHROPIC_API_KEY` is set; otherwise an
  offline helper answers from the report.
- **Protect.** Checks before money moves: stops a bill being paid twice, catches fake "I've paid" receipts, and
  flags emails asking to change a supplier's bank details.

## How it works

- A **simulator** builds six months of a shop's payments (about 4,000, in naira) with real-world problems planted in
  them. It writes what the business can see, plus a hidden **answer key** the agent never reads.
- The agent links records with a **matching model that teaches itself**: payments whose reference holds the exact
  ID train it, and are then shown again with the reference hidden, so it learns to match without one.
- The investigation is plain Python. **Claude only puts the finished report into words.**

## Results

Scored against the hidden answer key ([Stage 2](reports/stage2_scorecard.md), [Stage 3](reports/stage3_scorecard.md)):

| Check | Result |
|---|---|
| Linked to the right provider record | 3,965 / 3,968 (99.9%), no wrong links |
| "Where is the money right now?" | 99.9% correct |
| Cause of failed or reversed payments | 168 / 168 |
| Bad supplier payments stopped (replayed on every past payment) | 17 / 17, no good payment stopped |
| Fake receipts caught | 25 / 26, none accepted |
| Fraudulent bank-detail emails | 10 / 11 flagged as fraud, the last sent for a phone check |

The data is simulated and built alongside the agent, so expect lower scores on real data. A live version would
also need read access to each business's bank, Paystack and OPay accounts.

## Run it

Needs Python 3.9+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build_world.py
.venv/bin/python scripts/serve.py     # open http://127.0.0.1:8000
```

Tests: `.venv/bin/pip install -r requirements-dev.txt`, then `.venv/bin/python -m pytest -q`.

The demo cases are listed in [DEMO_CASES.md](DEMO_CASES.md). Built with Python, FastAPI, scikit-learn and the
Anthropic SDK.

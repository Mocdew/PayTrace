# PayTrace

**An AI agent for small businesses that finds out what happened to a payment.**
Paste a transaction ID (or upload a receipt), and PayTrace traces the payment across your bank, card gateway and
mobile money wallet, tells you where the money is, whether it's *actually* late, why it went wrong, and what to do.
It also stops you paying the same bill twice and catches fake "I've paid" receipts.

> Status: **Stage 1 of 5 done** - the simulated payment world. Everything runs locally and offline.

## The 19 features (all planned)

| Area | Features |
|---|---|
| Basics | ID/amount/date search, journey timeline, plain-English verdict, case history |
| Finding the money | One ID across every system, works from uploaded statements/receipts, "where is the money right now?" |
| Predicting | "Is it actually late?", silent-failure radar, provider outage detector |
| Protecting | Double-payment guard, fake receipt checker, wrong-recipient / impostor alert |
| Fixing | Root-cause diagnosis, auto-drafted trace/complaint, auto-updates the books |
| Sharing & learning | Shareable tracking link, chat with the agent, learns from every case |

## Build stages

1. **Simulated world and data** ✅
2. Agent + Investigate screen
3. Protection features (double-payment guard, receipt checker, impostor alert)
4. Prediction features (is-it-late, radar, outage detector)
5. Polish (tracking link, books, chat)

## Stage 1: the simulated world

A made-up online shop, **Demo Shop**, with 6 months of history (1 Jun – 2 Dec 2026). "Now" is fixed at
**Wed 2 Dec 2026, 09:00**.

- **300 customers, 40 suppliers**, each with hidden habits: how they write payment references, which way they pay,
  whether their bank shaves a fee off.
- **About 3,900 payments** across three simulated providers, each with its own reference format and only part of
  the story:
  - **Harbor Bank**: the shop's bank account (`HB…` refs, messy narrations).
  - **Gatewise**: the card gateway (`ch_…` charges, paid out in daily batches `po_…`).
  - **MoWallet**: mobile money (`MW…` refs).
- **Realistic banking rules**: 15:00 cut-off, weekends, holidays, and some banks slower than others.
- **Planted problems**: declines, delays, stuck transfers, name-mismatch returns, chargebacks, recalls, short
  payments, duplicates, fraud (supplier bank details "updated" by email), and three provider outages. One outage is
  still happening at "now".
- **15 showcase cases** near "now" for the demo. They're listed in [DEMO_CASES.md](DEMO_CASES.md).

There are two databases:

| File | What it holds | Who reads it |
|---|---|---|
| `data/paytrace.db` | The business's ledger + what each provider reports *up to now* | The app and the AI agent |
| `data/ground_truth.db` | The answer key: what really happened, including the future | Only for scoring the models |

The agent never sees the answer key. That's how we'll prove it really works.

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build_world.py          # builds data/ and prints a summary
```

Use `--seed N` for a different random world.

## Project layout

```
paytrace/
  db.py              database layout (visible + answer key)
  sim/
    world.py         the payment-world simulator
    calendar.py      business days, holidays, cut-off
    names.py         made-up names
scripts/
  build_world.py     generate the world + summary + DEMO_CASES.md
data/                generated databases (rebuildable)
```

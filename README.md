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

## The web app (UI preview)

```bash
.venv/bin/python scripts/serve.py                # then open http://127.0.0.1:8000
```

Three screens, styled after the [Bearer](https://bearer-near.vercel.app/) site (dark by default, light mode toggle,
gold accent, Geist fonts):

- **Home**: what PayTrace does, with real examples from the demo data.
- **Investigate**: paste a transaction ID (or just the number). It shows your books and what Harbor Bank, Gatewise
  and MoWallet each have on the payment, how each record was matched, and one combined timeline. The verdict box
  is a placeholder until the agent arrives in Stage 2.
- **Demo cases**: the 15 showcase cases as cards; click one to investigate it.

How records are matched (no agent yet, just lookup):

| Tag | Meaning |
|---|---|
| Reference | The transaction ID appears in the bank narration, the gateway order number or the wallet message. |
| Likely | No reference, but the amount, name or phone, and date fit. Treat with care. |
| Linked | Joined to a match: a gateway payout and its bank credit, or a return/recall of a transfer. |

The app opens the databases read-only. Traces only use `data/paytrace.db`; the Demo cases page reads each case's
title and story (never its outcome) from the answer-key file. Fonts load from Google Fonts and fall back to system
fonts offline.

## Project layout

```
paytrace/
  db.py              database layout (visible + answer key)
  sim/
    world.py         the payment-world simulator
    calendar.py      business days, holidays, cut-off
    names.py         made-up names
  web/
    server.py        FastAPI app: JSON API + pages
    trace.py         finds a payment's records in every system
    static/          HTML, CSS and JS for the three screens
scripts/
  build_world.py     generate the world + summary + DEMO_CASES.md
  serve.py           start the web app
data/                generated databases (rebuildable)
```

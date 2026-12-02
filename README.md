# PayTrace

**An AI agent for small businesses that finds out what happened to a payment.**
Paste a transaction ID (or upload a receipt), and PayTrace traces the payment across your bank, card gateway and
mobile money wallet, tells you where the money is, whether it's *actually* late, why it went wrong, and what to do.
It also stops you paying the same bill twice and catches fake "I've paid" receipts.

> Status: **Stage 2 of 5 done** - simulated payment world + the AI agent and Investigate screen. Everything runs locally and offline.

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
2. **Agent + Investigate screen** ✅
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

## Stage 2: the agent and the Investigate screen

Paste a transaction ID (or `HB…`/`ch_…`/`MW…`/`po_…` reference, invoice, amount or name) and the agent:

1. looks the payment up in your books
2. finds it at the right provider with the **linking model**, even when the reference is mangled
3. follows the money through gateway payouts, returns and recalls
4. shows **where the money is right now** on a money map
5. compares with how long such payments normally take
6. diagnoses the **cause** in plain English
7. checks for **double payments**, **wrong accounts** and **books that disagree with reality**
8. lists what to do and **drafts the letter** (trace request, recall, customer chase...)

Every step is shown under "How the agent worked it out", and every investigation is saved in **Case history**.

**How the linking model learns without labelled data:** payments where the reference has the exact ID and the
amount matches are certain. Those *easy* cases train a logistic-regression model. Each easy case is also shown
with its reference hidden or mangled, and with its amount shaved by a fee or mistyped, so the model learns to
match on account, name, amount patterns and timing. A final "leftovers" pass pairs the last unmatched payment
and record from the same account.

### Scorecard (vs the hidden answer key)

Full report: [reports/stage2_scorecard.md](reports/stage2_scorecard.md)

| Check | Result |
|---|---|
| Linked to the right provider record | **3,904 / 3,906 (99.9%)**, no wrong links |
| "Where is the money right now?" | **99.9%** |
| Cause of failed/returned/reversed payments | **159 / 159** |
| Bill paid twice | 18 caught, 0 missed, 0 false alarms |
| Paid to a fraudster's account | 3 caught, 0 missed, 0 false alarms |
| Books say paid but money isn't there | 39 caught, 0 missed, 0 false alarms |

These numbers are on simulated data built alongside the agent. Real bank data will be messier, so expect lower
scores until Stage 6 tests it against real providers. The live outage delays are mostly *not* flagged yet: each
one looks normal on its own, and spotting them is the Stage 4 outage detector's job.

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build_world.py          # builds data/ and prints a summary
.venv/bin/python scripts/serve.py                # then open http://127.0.0.1:8000
.venv/bin/python scripts/evaluate.py             # scorecard vs the answer key
```

Use `--seed N` for a different random world.

## The web app

Four screens, styled after the [Bearer](https://bearer-near.vercel.app/) site (dark by default, light mode toggle,
gold accent, Geist fonts):

- **Home**: what PayTrace does, with real examples from the demo data.
- **Investigate**: type a transaction ID (or just the number), a bank/gateway/wallet reference, an invoice, an
  amount or a name. One match opens the agent's full report; several show a list to pick from. The report has:
  - the **verdict**, plus any alerts (paid twice, wrong account, books that disagree)
  - a **money map** showing where the money is right now
  - **what to do**, with a **drafted letter** you can copy (nothing is ever sent)
  - **why**: the cause, and how long this payment has taken against how long it normally takes
  - other payments for the same invoice
  - the **evidence**: every provider record, how sure the matching model is, and why it matched
  - **how the agent worked it out**, step by step, and the whole journey on one timeline
- **Demo cases**: the 15 showcase cases as cards; click one to investigate it.
- **Case history**: every investigation is saved; reopen any of them exactly as it stood.

The app opens the payment databases read-only and saves investigations to `data/cases.db`. The agent only uses
`data/paytrace.db`; the Demo cases page reads each case's title and story (never its outcome) from the answer-key
file. Fonts load from Google Fonts and fall back to system fonts offline.

## Project layout

```
paytrace/
  db.py              database layout (visible + answer key)
  store.py           in-memory view of what the business can see
  text.py            fuzzy reference / name matching
  linking.py         ID-linking model (self-taught logistic regression)
  timing.py          how long payments normally take
  knowledge.py       status codes explained in plain English
  agent.py           the investigator agent
  cases.py           case history
  web/
    server.py        FastAPI app: JSON API + pages
    trace.py         shop details and the demo-case list
    static/          HTML, CSS and JS for the screens
  sim/
    world.py         the payment-world simulator
    calendar.py      business days, holidays, cut-off
    names.py         made-up names
scripts/
  build_world.py     generate the world + summary + DEMO_CASES.md
  serve.py           start the web app
  evaluate.py        score the agent against the answer key
reports/             scorecards
data/                generated databases (rebuildable)
```

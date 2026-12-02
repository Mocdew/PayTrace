# PayTrace

**An AI agent for small businesses that finds out what happened to a payment.**
Paste a transaction ID (or upload a receipt), and PayTrace traces the payment across your bank, card gateway and
mobile money wallet, tells you where the money is, whether it's *actually* late, why it went wrong, and what to do.
It also stops you paying the same bill twice and catches fake "I've paid" receipts.

> Status: **Stage 3 of 5 done** - simulated payment world, the AI agent and Investigate screen, and the Protect screen. Everything runs locally and offline.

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
3. **Protection features (double-payment guard, receipt checker, impostor alert)** ✅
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
| Bill paid twice (incl. copies of a bill) | 23 caught, 0 missed, 0 false alarms |
| Paid to a fraudster's account | 3 caught, 0 missed, 0 false alarms |
| Books say paid but money isn't there | 39 caught, 0 missed, 0 false alarms |

These numbers are on simulated data built alongside the agent. Real bank data will be messier, so expect lower
scores until Stage 6 tests it against real providers. The live outage delays are mostly *not* flagged yet: each
one looks normal on its own, and spotting them is the Stage 4 outage detector's job.

## Stage 3: Protect

Three checks you run *before* money moves. All three only read `data/paytrace.db`; nothing calls an AI service.

- **Before you pay.** Pick a bill (or type a payment with no bill). PayTrace answers **Safe to pay**,
  **Check first** or **Don't pay**, and says why: the bill is already paid, a payment for it is still on its way
  (paying again won't speed it up), it has *already* gone out twice (stop the second one), it's a copy of another
  bill sent under a slightly different number (`UP02294`, `UP02294-COPY`, `REMINDER UP02294`...), it's the same
  amount as another bill a few days earlier, or the money would go to an account the bank's name check says
  belongs to someone else. Monthly bills for the same amount (rent, software) are recognised as normal.
- **Receipt checker.** Paste the text of a customer's "I've paid" receipt. PayTrace reads it (five bank layouts
  plus MoWallet), checks it *could* be true (paid to your account, a real transaction-ID format for that bank,
  a date in the past that matches the date inside the ID, totals that add up), then looks for the money at
  Harbor Bank or MoWallet. Verdicts: **Real**, **Real, short** (a bank fee was deducted), **Not here yet**
  (still inside the normal time for that bank), **Not found**, **Edited** (the ID is real but the amount was
  changed), **Reused** (an old receipt, or someone else's), **Impossible** and **Reversed**.
  Photo upload waits until an AI model is plugged in.
- **Bank-detail change.** For an email saying "we've changed our bank details": is the sender's address a
  lookalike of the one on file (`coastal-31` vs `coastal31`, a free-mail account, a domain that just contains
  their name)? Who does Harbor Bank's name check say holds the new account? Does the email push you to rush?
  Verdicts: **Looks genuine**, **Phone first** (on the number you already have) or **Fraud**. If you already
  acted on a fraudulent email, it lists the payments that went to the fraudster.

Each answer comes with what to do, a drafted letter you can copy, and every step PayTrace took. The top of the
screen is a watchlist of everything waiting: bills, receipts from the last 14 days, bank-detail emails, and
bills that have been paid twice where one payment can still be stopped.

The demo data has new material for this: 51 customer receipts, 20 bank-detail emails, a name-check register,
and copy bills. The Protect demo cases are listed in [DEMO_CASES.md](DEMO_CASES.md).

### Scorecard (vs the hidden answer key)

Full report: [reports/stage3_scorecard.md](reports/stage3_scorecard.md)

| Check | Result |
|---|---|
| Before you pay, replayed at the moment of every past supplier payment | **29 / 29 bad payments stopped**, 0 of 345 good ones wrongly stopped (20 asked for a quick check) |
| Fake receipts | **26 / 26 caught** |
| Real receipts | **19 / 19 confirmed**, and 6 / 6 still on their way told to wait |
| Fraudulent bank-detail emails | **11 / 12 called fraud**, the 12th sent to a phone check (none let through) |
| Genuine bank-detail changes | **8 / 8 allowed** (2 after a phone call), none blocked |

The same caveat applies: this is simulated data built alongside the checks. Real fraudsters adapt, and real
receipts come in more layouts.

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build_world.py          # builds data/ and prints a summary
.venv/bin/python scripts/serve.py                # then open http://127.0.0.1:8000
.venv/bin/python scripts/evaluate.py             # Stage 2 scorecard vs the answer key
.venv/bin/python scripts/evaluate_protection.py  # Stage 3 scorecard (add --misses to list errors)
```

Use `--seed N` for a different random world.

## The web app

Five screens, styled after the [Bearer](https://bearer-near.vercel.app/) site (dark by default, light mode toggle,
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
- **Protect**: before you pay, the receipt checker and the bank-detail change check (see Stage 3 above).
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
  protect.py         the three protection checks
  cases.py           case history
  web/
    server.py        FastAPI app: JSON API + pages
    trace.py         shop details and the demo-case list
    static/          HTML, CSS and JS for the screens
  sim/
    world.py         the payment-world simulator
    calendar.py      business days, holidays, cut-off
    names.py         made-up names
    protection.py    plants copy bills, receipts and bank-detail emails
scripts/
  build_world.py     generate the world + summary + DEMO_CASES.md
  serve.py           start the web app
  evaluate.py        score the agent against the answer key
  evaluate_protection.py  score the protection checks
reports/             scorecards
data/                generated databases (rebuildable)
```

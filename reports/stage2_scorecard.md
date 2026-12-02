# PayTrace - Stage 2 scorecard

Agent run on **all 3,927 payments** in the demo world, simulated now = Wed 02 Dec 2026 09:00.
The agent never sees the answer key; this script compares its answers with it.

## 1. One ID, every system (linking model)

**3,925 of 3,927 payments linked to the right provider record (99.9%).**

| Channel | Payments | Linked correctly | Accuracy |
|---|---:|---:|---:|
| Card payments (Gatewise) | 2,026 | 2,026 | 100.0% |
| Customer bank transfers | 718 | 716 | 99.7% |
| Customer mobile money | 809 | 809 | 100.0% |
| Supplier bank transfers | 279 | 279 | 100.0% |
| Supplier mobile money | 95 | 95 | 100.0% |

Customer bank transfers are the hard case: references are typed by customers and mangled by banks. Where nothing had arrived (43 payments), the agent correctly said "not received" 43 times instead of guessing.
Average confidence when right: 100%; it made no wrong links.

How it learned (customer bank transfers): 135 easy matches (exact ID + exact amount) taught it, against 17,824 known non-matches. No human labelling.

## 2. "Where is the money right now?"

**Correct for 3,925 of 3,927 payments (99.9%).**

| Where the money really is | Payments |
|---|---:|
| in your bank | 2,595 |
| in your wallet | 757 |
| delivered | 345 |
| never taken | 98 |
| not arrived | 43 |
| taken back | 41 |
| at gateway | 13 |
| not sent | 13 |
| in transit | 8 |
| returned | 7 |
| held at gateway | 3 |
| not found | 2 |
| on hold | 1 |
| pending | 1 |

## 3. Cause diagnosis (failed, returned and reversed payments)

**Right cause for 159 of 159 failed payments (100.0%).**

## 4. Problems it raised on its own

| Check | Caught | Missed | False alarms |
|---|---:|---:|---:|
| Bill paid twice | 23 | 0 | 0 |
| Paid to a fraudster's account | 3 | 0 | 0 |
| Books say paid, money isn't there | 39 | 0 | 0 |

## 5. Early look: payments still unresolved right now (prediction comes in Stage 4)

49 recent payments are unresolved. 35 are real problems (incl. 10 caught in the live Riverside Bank outage). The Stage 2 agent flags 16 of them, with 0 false alarm(s).

The misses are mostly outage delays: on its own, each one still looks within normal time. Spotting that many payments to the same bank are stuck at once is the Stage 4 outage detector's job.

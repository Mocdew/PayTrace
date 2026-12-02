# PayTrace - Stage 2 scorecard

Agent run on **all 3,968 payments** in the demo world, simulated now = Wed 02 Dec 2026 09:00.
The agent never sees the answer key; this script compares its answers with it.

## 1. One ID, every system (linking model)

**3,965 of 3,968 payments linked to the right provider record (99.9%).**

| Channel | Payments | Linked correctly | Accuracy |
|---|---:|---:|---:|
| Card payments (Paystack) | 863 | 863 | 100.0% |
| Customer bank transfers | 887 | 884 | 99.7% |
| Customer OPay payments | 1,891 | 1,891 | 100.0% |
| Supplier bank transfers | 265 | 265 | 100.0% |
| Supplier OPay payments | 62 | 62 | 100.0% |

Customer bank transfers are the hard case: references are typed by customers and mangled by banks. Where nothing had arrived (47 payments), the agent correctly said "not received" 47 times instead of guessing.
Average confidence when right: 100%; it made no wrong links.

How it learned (customer bank transfers): 237 easy matches (exact ID + exact amount) taught it, against 36,470 known non-matches. No human labelling.

## 2. "Where is the money right now?"

**Correct for 3,965 of 3,968 payments (99.9%).**

| Where the money really is | Payments |
|---|---:|
| in your wallet | 1,785 |
| in your bank | 1,649 |
| delivered | 307 |
| never taken | 97 |
| taken back | 57 |
| not arrived | 47 |
| returned | 8 |
| not sent | 6 |
| in transit | 6 |
| held at gateway | 2 |
| not found | 2 |
| at gateway | 1 |
| pending | 1 |

## 3. Cause diagnosis (failed, returned and reversed payments)

**Right cause for 168 of 168 failed payments (100.0%).**

## 4. Problems it raised on its own

| Check | Caught | Missed | False alarms |
|---|---:|---:|---:|
| Bill paid twice | 13 | 0 | 0 |
| Paid to a fraudster's account | 2 | 0 | 0 |
| Books say paid, money isn't there | 50 | 0 | 0 |

## 5. Early look: payments still unresolved right now (prediction comes in Stage 4)

37 recent payments are unresolved. 35 are real problems (incl. 8 caught in the live UBA outage). The Stage 2 agent flags 24 of them, with 0 false alarm(s).

The misses are mostly outage delays: on its own, each one still looks within normal time. Spotting that many payments to the same bank are stuck at once is the Stage 4 outage detector's job.

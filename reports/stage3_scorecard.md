# PayTrace - Stage 3 scorecard (protection)

Simulated now = Wed 02 Dec 2026 09:00. The checks never see the answer key; this script compares their answers with it.

## 1. Before you pay: replayed on every supplier payment in the history

For each of the shop's payments to suppliers, the guard was run *at the moment just before the payment was made*, seeing only what was known then. Would it have stopped the bad ones, and let the good ones through?

| Payment | Count | Stopped | Asked to check | Let through |
|---|---:|---:|---:|---:|
| Paid the same bill again | 20 | 20 | 0 | 0 |
| Paid a copy of an already-paid bill | 5 | 5 | 0 | 0 |
| Paid a fraudster's account | 3 | 3 | 0 | 0 |
| Mistyped account number | 1 | 1 | 0 | 0 |
| Good payments | 345 | 0 | 20 | 325 |

**Stopped 29 of 29 bad payments (100%).** Of 345 good payments, 0 would have been wrongly stopped and 20 would have needed a quick check first.

Bills planted around *now*:

| Bill | What it really is | Guard says |
|---|---|---|
| BILL-5396 | copy open: original already paid; this copy is unpaid | Don't pay - a copy of BILL-5114, which is already paid |
| BILL-5397 | copy open: original already paid; this copy is unpaid | Don't pay - a copy of BILL-5136, which is already paid |
| BILL-5398 | copy open: original already paid; this copy is unpaid | Don't pay - a copy of BILL-5230, which is already paid |
| BILL-5399 | copy both open: neither bill paid yet; pay only one | Check before you pay - same invoice as BILL-5255 - pay only one |

Monthly bills for the same amount (rent, software, insurance...) are not copies: 5 open now, 0 wrongly called a copy.

## 2. Receipt checker

| Receipt | Count | Says real | Says wait | Says fake |
|---|---:|---:|---:|---:|
| Real, money arrived | 10 | 10 | 0 | 0 |
| Real, bank fee deducted | 3 | 3 | 0 | 0 |
| Real (mobile money) | 6 | 6 | 0 | 0 |
| Real, still on its way | 5 | 0 | 5 | 0 |
| Real, MoWallet still confirming | 1 | 0 | 1 | 0 |
| Made up (never sent) | 7 | 0 | 0 | 7 |
| Made up (mobile money) | 2 | 0 | 0 | 2 |
| Amount edited | 5 | 0 | 0 | 5 |
| Own old receipt reused | 3 | 0 | 0 | 3 |
| Someone else's receipt | 2 | 0 | 0 | 2 |
| Screenshot of a reversed payment | 2 | 0 | 0 | 2 |
| Wrong ID format | 1 | 0 | 0 | 1 |
| Paid to the wrong account | 1 | 0 | 0 | 1 |
| Dated in the future | 1 | 0 | 0 | 1 |
| ID date doesn't match | 1 | 0 | 0 | 1 |
| Totals don't add up | 1 | 0 | 0 | 1 |

**Fakes caught: 26 of 26** (0 more held as "not here yet", 0 wrongly accepted). **Real receipts confirmed: 19 of 19**, 0 wrongly called fake. Real payments still on their way: 6 of 6 correctly told to wait.

## 3. Bank-detail change emails

| Email | Count | Don't change | Phone first | Looks genuine |
|---|---:|---:|---:|---:|
| Lookalike address, urgent | 5 | 5 | 0 | 0 |
| Lookalike address, calm | 1 | 1 | 0 | 0 |
| Supplier's real (hacked) mailbox | 2 | 2 | 0 | 0 |
| Hacked mailbox, similar account name | 1 | 0 | 1 | 0 |
| Free email account | 2 | 2 | 0 | 0 |
| Domain containing their name | 1 | 1 | 0 | 0 |
| Genuine change | 5 | 0 | 0 | 5 |
| Genuine, with a deadline | 1 | 0 | 0 | 1 |
| Genuine, new domain (rebrand) | 1 | 0 | 1 | 0 |
| Genuine, account in a trading name | 1 | 0 | 1 | 0 |

**Fraud stopped: 11 of 12** (1 more sent to a phone check, 0 missed). **Genuine changes: 8 of 8 allowed** (2 after a phone call), 0 wrongly blocked.

These numbers are on simulated data built alongside the checks, so real-world results will be lower. Real fraudsters adapt, and real receipts come in more layouts than the six simulated here.

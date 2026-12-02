# Demo cases

The simulated 'now' is **Wednesday 02 December 2026, 09:00**. Paste these transaction IDs into the demo.
The *answer key* column is what really happens (including the future) - the agent never sees it.

| Transaction | Situation | Story | Answer key |
|---|---|---|---|
| `TXN111696` | Supplier says they were never paid | Metro Traders LLC called: the 23 Nov payment never arrived. Bank shows it left; nothing since. | returned at 2026-12-08 10:00:00; cause: lost_in_beneficiary_bank_queue |
| `TXN111702` | Paid the same bill twice | TXN111699 looked lost, so another staff member resent it as TXN111702. Both are still live. | delivered at 2026-12-02 12:04:32; cause: - |
| `TXN111705` | Caught in the Riverside Bank outage | Payment to Metro Supplies LLC sent into a live bank outage. | delivered at 2026-12-02 17:17:28; cause: outage: Riverside Bank delayed crediting incoming transfers |
| `TXN111707` | Caught in the Riverside Bank outage | Payment to Green Logistics LLC sent into a live bank outage. | delivered at 2026-12-02 17:08:24; cause: outage: Riverside Bank delayed crediting incoming transfers |
| `TXN111710` | Caught in the Riverside Bank outage | Payment to Iron Textiles sent into a live bank outage. | delivered at 2026-12-02 16:33:47; cause: outage: Riverside Bank delayed crediting incoming transfers |
| `TXN111711` | Caught in the Riverside Bank outage | Payment to Golden Freight Ltd sent into a live bank outage. | delivered at 2026-12-02 17:40:23; cause: outage: Riverside Bank delayed crediting incoming transfers |
| `TXN111713` | Customer payment delayed by the outage | Summit Electronics paid from Riverside Bank; not arrived yet. | delivered at 2026-12-02 15:37:29; cause: outage: Riverside Bank delayed crediting incoming transfers |
| `TXN111716` | Customer payment delayed by the outage | Victor Lopez paid from Riverside Bank; not arrived yet. | delivered at 2026-12-02 17:14:16; cause: outage: Riverside Bank delayed crediting incoming transfers |
| `TXN111717` | Customer payment delayed by the outage | Ines Reyes paid from Riverside Bank; not arrived yet. | delivered at 2026-12-02 16:06:40; cause: outage: Riverside Bank delayed crediting incoming transfers |
| `TXN111720` | Paid a fraudster | Payment for Rapid Logistics went to a brand-new account after an emailed change. | delivered at 2026-11-30 13:45:49; cause: payment_redirected_by_fraudster |
| `TXN111722` | Sent this morning (not late) | Staff worry because it hasn't arrived yet; it's on normal schedule. | delivered at 2026-12-02 09:55:24; cause: - |
| `TXN111723` | Books say paid, money came back | Rejected for a name mismatch and returned; books never noticed. | returned at 2026-11-30 10:00:00; cause: beneficiary_name_mismatch |
| `TXN111724` | Customer insists they paid | Maya Silva says the transfer went through. No provider has it. | never_arrived at never; cause: customer_never_sent |
| `TXN111727` | Mobile money stuck on pending | Nia Okafor's MoWallet payment is pending since 08:32. | delivered at 2026-12-02 18:51:17; cause: wallet_network_timeout |
| `TXN111728` | Card payment held by the gateway | Customer was charged, but Gatewise is holding the payout. | delivered at 2026-12-08 07:33:10; cause: gateway_risk_review |

## Stage 3: Protect

Open these on the **Protect** screen. The *answer key* column is what a careful person who knew the whole story would do.

### Before you pay (bill numbers)

| Item | Situation | Story | Answer key |
|---|---|---|---|
| `BILL-5396` | A bill that looks familiar | Urban Print Co & Co sent bill UP02294 for $9,476.14 on 17 Nov. Should you pay it? | Don't pay: a copy of BILL-5114, which is already paid |
| `BILL-5383` | A bill a colleague already paid | Iron Studio Inc sent bill IS06668 for $3,150.00 on 16 Nov. Should you pay it? | Don't pay: already sent twice (the first payment is stuck, then it was resent) |
| `BILL-5389` | A bill paid this morning | Bright Traders & Co sent bill BT-3332 for $1,240.50 on 20 Nov. Should you pay it? | Don't pay again: the payment sent this morning is on schedule |
| `BILL-5390` | A bill your books say is paid | Maple Foods & Co sent bill INV/2026/05816 for $975.00 on 10 Nov. Should you pay it? | Pay again once the account details are fixed: the payment came back (name mismatch) |
| `BILL-5399` | Two bills, same invoice number | Rapid Print Co LLC sent bill RP-5651 for $6,611.84 on 02 Dec. Should you pay it? | Pay only one: the same invoice as BILL-5255, neither paid yet |
| `BILL-5032` | This month's bill, same as last month | Atlas Insurance sent bill INV/2026/07504 for $4,800.00 on 01 Dec. Should you pay it? | Safe to pay: a monthly bill, not a copy (but a fraudulent bank-change email is pending) |
| `BILL-5203` | An ordinary new bill | North Supplies Ltd sent bill 4687 for $2,204.41 on 01 Dec. Should you pay it? | Safe to pay |

### Receipt checker (receipt numbers)

| Item | Situation | Story | Answer key |
|---|---|---|---|
| `RCP-4042` | Customer insists they paid | Maya Silva sent this proof of payment for INV-23467 on 30 Nov, 16:51. Can you ship? | fake: fabricated - no such payment was ever sent |
| `RCP-4049` | Sent last night, not here yet | Victor Lopez sent this proof of payment for INV-23465 on 01 Dec, 20:48. Can you ship? | wait: in transit - real; money still on its way |
| `RCP-4024` | Receipt for the full amount | Ben Reyes sent this proof of payment for INV-23005 on 08 Nov, 00:24. Can you ship? | fake: edited amount - real transfer was $84.65; receipt edited to the invoice amount |
| `RCP-4037` | A receipt from a new customer | Ben Ito sent this proof of payment for INV-23474 on 27 Nov, 16:54. Can you ship? | fake: reused other - another customer's real receipt (TXN109379, Wen Garcia) |
| `RCP-4043` | A receipt that looks perfect | Iron Solutions LLC sent this proof of payment for INV-23478 on 30 Nov, 17:44. Can you ship? | fake: impossible wrong payee - paid to account 4410093371, not Demo Shop's |
| `RCP-4027` | A real transfer | Sven Silva sent this proof of payment for INV-23029 on 11 Nov, 00:41. Can you ship? | real: genuine short - their bank deducted a fee, so a little less arrived |
| `RCP-4028` | Mobile money screenshot | Nia Okafor sent this proof of payment for INV-23243 on 20 Nov, 08:10. Can you ship? | fake: wallet reversed - screenshot taken before MoWallet reversed the payment - no money arrived |

### Bank-detail change emails (request numbers)

| Item | Situation | Story | Answer key |
|---|---|---|---|
| `CHG-204` | Urgent: new bank details | Email from accounts@coastal-31.example.com on 17 Nov: “Change of bank account”. Update the supplier's details? | fraud (lookalike urgent) |
| `CHG-218` | From the supplier's real address | Email from accounts@atlas4.example.com on 01 Dec: “Change of bank account”. Update the supplier's details? | fraud (compromised mule) |
| `CHG-205` | Supplier moving banks | Email from accounts@brightline3.example.com on 21 Nov: “Updated payment information”. Update the supplier's details? | legit (legit) |
| `CHG-206` | Rebranded supplier, new bank | Email from accounts@securenethosting.example.com on 21 Nov: “Updated payment information”. Update the supplier's details? | legit (legit rebrand) |


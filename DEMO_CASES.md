# Demo cases

The simulated 'now' is **Wednesday 02 December 2026, 09:00**. Paste these transaction IDs into the demo.
The *answer key* column is what really happens (including the future) - the agent never sees it.

| Transaction | Situation | Story | Answer key |
|---|---|---|---|
| `TXN111840` | Supplier says they were never paid | Golden Electronics called: the 23 Nov transfer never arrived. GTBank shows it debited; nothing since. | delivered at 2026-12-04 14:00:00; cause: lost_in_beneficiary_bank_queue |
| `TXN111844` | Paid the same bill twice | TXN111843 looked lost, so another staff member resent it as TXN111844. Both are still live. | delivered at 2026-12-01 16:42:47; cause: - |
| `TXN111847` | Caught in the UBA outage | Payment to Lekki Wholesale Nig. Ltd sent into a live bank outage. | delivered at 2026-12-02 15:53:54; cause: outage: UBA delayed crediting incoming transfers |
| `TXN111850` | Caught in the UBA outage | Payment to Eko Imports sent into a live bank outage. | delivered at 2026-12-02 16:12:16; cause: outage: UBA delayed crediting incoming transfers |
| `TXN111853` | Caught in the UBA outage | Payment to Cedar Hardware Enterprises sent into a live bank outage. | delivered at 2026-12-02 17:19:51; cause: outage: UBA delayed crediting incoming transfers |
| `TXN111855` | Caught in the UBA outage | Payment to Ikeja Fabrics Ltd sent into a live bank outage. | delivered at 2026-12-02 15:23:42; cause: outage: UBA delayed crediting incoming transfers |
| `TXN111858` | Customer payment delayed by the outage | Ikeja Foods Nig. Ltd paid from UBA; not arrived yet. | delivered at 2026-12-02 15:31:08; cause: outage: UBA delayed crediting incoming transfers |
| `TXN111861` | Customer payment delayed by the outage | Ebere Oyelaran paid from UBA; not arrived yet. | delivered at 2026-12-02 15:25:11; cause: outage: UBA delayed crediting incoming transfers |
| `TXN111864` | Customer payment delayed by the outage | Obinna Abubakar paid from UBA; not arrived yet. | delivered at 2026-12-02 16:58:04; cause: outage: UBA delayed crediting incoming transfers |
| `TXN111866` | Paid a fraudster | Payment for Marina Labs Nig. Ltd went to a brand-new account after an emailed change. | delivered at 2026-11-30 11:20:21; cause: payment_redirected_by_fraudster |
| `TXN111867` | Supplier says it hasn't arrived (it has) | Golden Prints Nig. Ltd says the 08:41 transfer isn't there. Zenith Bank credited it within a minute. | delivered at 2026-12-02 08:41:15; cause: - |
| `TXN111868` | Books say paid, money came back | The receiving bank refused it and it was reversed; books never noticed. | returned at 2026-11-25 04:46:43; cause: beneficiary_name_mismatch |
| `TXN111869` | Customer insists they paid | Arewa Textiles Nig. Ltd says the transfer went through. No provider has it. | never_arrived at never; cause: customer_never_sent |
| `TXN111872` | OPay payment stuck on pending | Halima Usman's OPay payment is pending since 08:32. | delivered at 2026-12-03 00:40:00; cause: wallet_network_timeout |
| `TXN111873` | Card payment held by Paystack | Customer was charged, but Paystack is holding the settlement. | delivered at 2026-12-07 07:31:39; cause: gateway_risk_review |

## Stage 3: Protect

Open these on the **Protect** screen. The *answer key* column is what a careful person who knew the whole story would do.

### Before you pay (bill numbers)

| Item | Situation | Story | Answer key |
|---|---|---|---|
| `BILL-5357` | A bill that looks familiar | Unity Supplies sent bill 4721-COPY for ₦514,033.10 on 22 Nov. Should you pay it? | Don't pay: a copy of BILL-5319, which is already paid |
| `BILL-5344` | A bill a colleague already paid | Delta Prints Enterprises sent bill INV/2026/02930 for ₦945,000.00 on 16 Nov. Should you pay it? | Don't pay: already sent twice (the first payment is stuck, then it was resent) |
| `BILL-5350` | A bill paid this morning | Golden Prints Nig. Ltd sent bill 7969 for ₦372,150.00 on 20 Nov. Should you pay it? | Don't pay again: the transfer sent this morning was credited within a minute |
| `BILL-5351` | A bill your books say is paid | Cedar Traders Nig. Ltd sent bill 5119 for ₦292,500.00 on 10 Nov. Should you pay it? | Pay again once the account details are fixed: the payment was refused and reversed |
| `BILL-5360` | Two bills, same invoice number | Cedar Textiles Enterprises sent bill REMINDER CT-5296 for ₦817,105.54 on 02 Dec. Should you pay it? | Pay only one: the same invoice as BILL-5304, neither paid yet |
| `BILL-5013` | This month's bill, same as last month | CloudDesk Software sent bill 2977 for ₦269,500.00 on 20 Nov. Should you pay it? | Safe to pay: a monthly bill, not a copy |
| `BILL-5052` | An ordinary new bill | Unity Imports Enterprises sent bill UI-7325 for ₦1,576,446.98 on 30 Nov. Should you pay it? | Safe to pay |

### Receipt checker (receipt numbers)

| Item | Situation | Story | Answer key |
|---|---|---|---|
| `RCP-4035` | Customer insists they paid | Arewa Textiles Nig. Ltd sent this proof of payment for INV-23540 on 27 Nov, 18:43. Can you ship? | fake: fabricated - no such payment was ever sent |
| `RCP-4048` | Sent last night, not here yet | Eko Labs sent this proof of payment for INV-23526 on 02 Dec, 01:53. Can you ship? | wait: in transit - real; money still on its way |
| `RCP-4023` | Receipt for the full amount | Chidi Nwosu sent this proof of payment for INV-22866 on 02 Nov, 19:33. Can you ship? | fake: edited amount - real transfer was ₦20,943.00; receipt edited to the invoice amount |
| `RCP-4032` | A receipt from a new customer | Tunde Chukwu sent this proof of payment for INV-23546 on 27 Nov, 11:02. Can you ship? | fake: reused other - another customer's real receipt (TXN105412, Segun Nnamdi) |
| `RCP-4030` | A receipt that looks perfect | Nneka Balogun sent this proof of payment for INV-23551 on 26 Nov, 00:33. Can you ship? | fake: impossible wrong payee - paid to account 0123456798, not Demo Shop's |
| `RCP-4007` | A real transfer | Ebere Chukwu sent this proof of payment for INV-22180 on 20 Sep, 20:23. Can you ship? | real: genuine short - their bank deducted a fee, so a little less arrived |
| `RCP-4026` | OPay screenshot | Chidi Nwosu sent this proof of payment for INV-23183 on 13 Nov, 15:55. Can you ship? | fake: wallet reversed - screenshot taken before OPay reversed the payment - no money arrived |

### Bank-detail change emails (request numbers)

| Item | Situation | Story | Answer key |
|---|---|---|---|
| `CHG-207` | Urgent: new bank details | Email from accounts@delta22example.com on 20 Nov: “Updated bank details - action required”. Update the supplier's details? | fraud (lookalike urgent) |
| `CHG-205` | From the supplier's real address | Email from accounts@unity36.example.com on 19 Nov: “Updated bank details - action required”. Update the supplier's details? | fraud (compromised mule) |
| `CHG-202` | Supplier moving banks | Email from accounts@coastal24.example.com on 17 Nov: “Updated payment information”. Update the supplier's details? | legit (legit) |
| `CHG-209` | Rebranded supplier, new bank | Email from accounts@admiraltycourtproperties.example.com on 21 Nov: “Updated payment information”. Update the supplier's details? | legit (legit rebrand) |


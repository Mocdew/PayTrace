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

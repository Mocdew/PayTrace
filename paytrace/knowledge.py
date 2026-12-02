"""Plain-English meaning of provider status codes, and what to do about them."""
from __future__ import annotations

CAUSES: dict[str, dict] = {
    # Harbor Bank / bank network
    "AM04": dict(title="Not enough money in your account",
                 explain="Harbor Bank rejected the payment because the account balance was too low at the time.",
                 fix="Top up the account, then send the payment again. Nothing left your account."),
    "AC01": dict(title="Account number doesn't exist",
                 explain="The account number you entered isn't valid at the receiving bank, so the payment was refused "
                         "before any money moved.",
                 fix="Confirm the supplier's account number by phone (not email), correct it, then resend."),
    "AC04": dict(title="Account name doesn't match",
                 explain="The receiving bank found that the account name didn't match the account number and sent "
                         "the money back. Usually a typo in the account number or an outdated supplier record.",
                 fix="Confirm the supplier's bank details by phone, update their record, then resend."),
    "TM01": dict(title="Receiving bank timed out",
                 explain="The receiving bank never confirmed the payment, so it was cancelled and returned.",
                 fix="Resend once the money is back in your account. If it happens again, try another day."),
    "COMPLIANCE_REVIEW": dict(title="Held for a compliance check",
                              explain="Harbor Bank paused the payment for a routine anti-fraud/compliance review. "
                                      "Large or unusual payments are sometimes checked by hand.",
                              fix="Usually cleared within 1-2 business days. Call Harbor Bank if it's taking longer."),
    "PROCESSING_DELAY": dict(title="Receiving bank reported a delay",
                             explain="The receiving bank confirmed it has the payment but hasn't credited it yet "
                                     "because of a processing backlog.",
                             fix="Wait - it normally clears within 1-3 business days. Don't resend."),
    "no_confirmation": dict(title="No confirmation from the receiving bank",
                            explain="The money left your account and was sent to the receiving bank, but that bank "
                                    "has not confirmed crediting it. Most often it's sitting in their processing "
                                    "queue; sometimes it's about to be rejected and returned.",
                            fix="Ask Harbor Bank to trace it. Don't resend - you could end up paying twice."),
    "FRAUD_RECALL": dict(title="Sender's bank pulled the money back",
                         explain="The customer's bank recalled the transfer, usually because the payment was "
                                 "reported as fraud or sent by mistake.",
                         fix="Treat the invoice as unpaid. Don't release goods until you are paid again."),
    "not_received": dict(title="Not received - no provider has any record of it",
                         explain="None of your providers has seen this payment. Most likely the customer never "
                                 "completed the transfer, or their own bank is still holding it.",
                         fix="Ask the customer for their bank's transfer receipt and reference before releasing "
                             "anything."),
    "wrong_amount": dict(title="Customer sent the wrong amount",
                         explain="The payment arrived but the amount doesn't match the invoice.",
                         fix="Ask the customer to pay the difference, or refund the extra."),
    "fee_deducted": dict(title="Customer's bank took a fee",
                         explain="The payment arrived short by a typical bank fee - the sender's bank deducted its "
                                 "charge from the amount.",
                         fix="Decide whether to write off the small difference or ask the customer to cover it."),
    # Gatewise
    "RISK_REVIEW": dict(title="Gateway is holding the payout",
                        explain="Gatewise charged the customer's card successfully but is holding the money for a "
                                "risk review before paying it out to you.",
                        fix="Usually released within a week. Gatewise may ask for proof of delivery - have it ready."),
    "payout_late": dict(title="Gateway payout is overdue",
                        explain="The card was charged but the money hasn't been paid out to you on the usual schedule.",
                        fix="Contact Gatewise support with the charge reference."),
    "card_declined": dict(title="Card declined", explain="The customer's bank declined the card.",
                          fix="Ask the customer to use another card or pay by bank transfer."),
    "insufficient_funds": dict(title="Card declined: insufficient funds",
                               explain="The customer didn't have enough money on the card.",
                               fix="Ask the customer to try again or use another payment method."),
    "do_not_honor": dict(title="Card declined by the customer's bank",
                         explain="The card issuer refused the payment without giving a reason (often a fraud "
                                 "precaution).", fix="Ask the customer to call their bank or use another method."),
    "expired_card": dict(title="Card expired", explain="The card used has expired.",
                         fix="Ask the customer to use a valid card."),
    "fraud_suspected": dict(title="Card blocked as suspected fraud",
                            explain="The card issuer blocked this payment as possible fraud.",
                            fix="Be careful with this order. Only accept another payment method from the customer."),
    "chargeback_fraudulent": dict(title="Chargeback: customer says they didn't make this payment",
                                  explain="The cardholder told their bank the charge was fraudulent and the money "
                                          "was taken back from your payouts.",
                                  fix="If the order was genuine, submit evidence through Gatewise."),
    "chargeback_product_not_received": dict(title="Chargeback: customer says the item never arrived",
                                            explain="The customer disputed the charge and the money was taken back.",
                                            fix="Send proof of delivery to Gatewise to win it back."),
    "chargeback_duplicate": dict(title="Chargeback: customer says they were charged twice",
                                 explain="The customer disputed the charge as a duplicate.",
                                 fix="Check for a second charge; if none, send evidence to Gatewise."),
    # MoWallet
    "INSUFFICIENT_BALANCE": dict(title="Customer's wallet balance too low",
                                 explain="MoWallet refused the payment: not enough money in the customer's wallet.",
                                 fix="Ask the customer to top up and try again."),
    "WRONG_PIN": dict(title="Customer entered the wrong PIN", explain="The customer failed to authorise it.",
                      fix="Ask the customer to try again."),
    "TIMEOUT": dict(title="Customer didn't confirm in time", explain="The payment request expired.",
                    fix="Ask the customer to try again."),
    "LIMIT_EXCEEDED": dict(title="Customer's wallet limit reached",
                           explain="The payment would exceed the customer's daily wallet limit.",
                           fix="Ask the customer to pay tomorrow or use another method."),
    "INVALID_NUMBER": dict(title="Phone number not registered",
                           explain="The recipient's number isn't a MoWallet account. Nothing was sent.",
                           fix="Confirm the supplier's wallet number, then resend."),
    "NETWORK_TIMEOUT": dict(title="Waiting for MoWallet to confirm",
                            explain="MoWallet hasn't confirmed the payment yet - its network is slow or "
                                    "temporarily down.",
                            fix="Wait. It either completes or is automatically reversed within a few hours."),
    "AUTO_REVERSAL": dict(title="MoWallet reversed the payment",
                          explain="MoWallet automatically sent the money back after it couldn't confirm the payment "
                                  "or the customer disputed it.",
                          fix="Treat it as unpaid and ask for payment again."),
}


def cause(code: str | None) -> dict | None:
    if not code:
        return None
    c = CAUSES.get(code)
    return dict(code=code, **c) if c else dict(code=code, title=code.replace("_", " ").capitalize(),
                                                explain="The provider returned this status code.",
                                                fix="Contact the provider for details.")


# What each bank's own transaction IDs look like, as printed on its customers' receipts. Public
# knowledge (it's on every receipt that bank issues), used by the receipt checker.
BANK_REF_FORMATS: dict[str, tuple[str, str]] = {
    "Summit Bank": (r"SMB\d{9}", "SMB followed by 9 digits"),
    "Riverside Bank": (r"RVB\d{11}", "RVB, the date (YYMMDD), then 5 digits"),
    "Crest Bank": (r"CRT-[A-Z0-9]{4}-\d{4}", "CRT-XXXX-1234"),
    "Pioneer Bank": (r"PNR\d{10}", "PNR followed by 10 digits"),
    "Lakeshore Bank": (r"LK\d{12}", "LK, the date (YYYYMMDD), then 4 digits"),
}
# Banks that put the payment date inside the transaction ID: (where the date starts, its format).
BANK_REF_DATES: dict[str, tuple[int, str]] = {"Riverside Bank": (3, "%y%m%d"), "Lakeshore Bank": (2, "%Y%m%d")}
WALLET_REF_FORMAT = (r"MW\d{9}", "MW followed by 9 digits")
FREE_MAIL_DOMAINS = {"quickmail.example", "freemail.example", "inboxly.example"}

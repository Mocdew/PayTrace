"""Plain-English meaning of provider status codes, and what to do about them."""
from __future__ import annotations

from . import region

CAUSES: dict[str, dict] = {
    # GTBank / NIP (NIBSS Instant Payments) response codes
    "51": dict(title="Not enough money in your account",
               explain="GTBank declined the transfer (NIP code 51) because the account balance was too low at "
                       "the time.",
               fix="Top up the account, then send the payment again. Nothing left your account."),
    "07": dict(title="Account number doesn't exist",
               explain="The receiving bank said the account number is invalid (NIP code 07), so the transfer was "
                       "refused before any money moved.",
               fix="Confirm the supplier's account number by phone (not email), check the name enquiry shows "
                   "their name, then resend."),
    "57": dict(title="Receiving bank refused to credit the account",
               explain="The receiving bank declined to credit the account (NIP code 57) and the money was reversed "
                       "to you. Usually the account name doesn't match the supplier, or the account is restricted.",
               fix="Confirm the supplier's bank details by phone, check the name enquiry, update their record, "
                   "then resend."),
    "97": dict(title="Receiving bank timed out",
               explain="The receiving bank never confirmed the transfer (NIP code 97), so it was cancelled and "
                       "reversed.",
               fix="Resend once the money is back in your account. If it happens again, try another bank."),
    "91": dict(title="Receiving bank not available",
               explain="The receiving bank was unavailable (NIP code 91). The transfer left your account but "
                       "hasn't been credited yet.",
               fix="Wait - it is either credited or reversed to you within 24 hours. Don't resend."),
    "COMPLIANCE_REVIEW": dict(title="Held for a compliance check",
                              explain="GTBank paused the transfer for a routine anti-fraud/compliance review. "
                                      "Large or unusual payments are sometimes checked by hand.",
                              fix="Usually cleared within 1-2 business days. Call GTBank if it's taking longer."),
    "no_confirmation": dict(title="No confirmation from the receiving bank",
                            explain="You were debited, but the receiving bank hasn't confirmed crediting the "
                                    "supplier (\"debited but not credited\"). The transfer is either credited late "
                                    "or reversed to you.",
                            fix="Ask GTBank to trace it with the session ID. Don't resend - you could end up "
                                "paying twice."),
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
                         explain="The payment arrived short by exactly an NIP transfer charge (₦10.75, ₦26.88 or "
                                 "₦53.75) - the customer took their bank's fee out of what they sent.",
                         fix="Decide whether to write off the small difference or ask the customer to cover it."),
    # Paystack
    "RISK_REVIEW": dict(title="Paystack is holding the settlement",
                        explain="Paystack charged the customer's card successfully but is holding the money for a "
                                "risk review before settling it to you.",
                        fix="Usually released within a week. Paystack may ask for proof of delivery - have it "
                            "ready."),
    "payout_late": dict(title="Settlement is overdue",
                        explain="The card was charged but the money hasn't been settled to you on the usual schedule.",
                        fix="Contact Paystack support with the transaction reference."),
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
                                  fix="If the order was genuine, submit evidence through Paystack."),
    "chargeback_product_not_received": dict(title="Chargeback: customer says the item never arrived",
                                            explain="The customer disputed the charge and the money was taken back.",
                                            fix="Send proof of delivery to Paystack to win it back."),
    "chargeback_duplicate": dict(title="Chargeback: customer says they were charged twice",
                                 explain="The customer disputed the charge as a duplicate.",
                                 fix="Check for a second charge; if none, send evidence to Paystack."),
    # OPay
    "INSUFFICIENT_BALANCE": dict(title="Customer's wallet balance too low",
                                 explain="OPay refused the payment: not enough money in the customer's wallet.",
                                 fix="Ask the customer to top up and try again."),
    "WRONG_PIN": dict(title="Customer entered the wrong PIN", explain="The customer failed to authorise it.",
                      fix="Ask the customer to try again."),
    "TIMEOUT": dict(title="Customer didn't confirm in time", explain="The payment request expired.",
                    fix="Ask the customer to try again."),
    "LIMIT_EXCEEDED": dict(title="Customer's wallet limit reached",
                           explain="The payment would exceed the customer's daily wallet limit.",
                           fix="Ask the customer to pay tomorrow or use another method."),
    "INVALID_NUMBER": dict(title="Phone number not registered",
                           explain="The recipient's number isn't a OPay account. Nothing was sent.",
                           fix="Confirm the supplier's wallet number, then resend."),
    "NETWORK_TIMEOUT": dict(title="Waiting for OPay to confirm",
                            explain="OPay hasn't confirmed the payment yet - its network is slow or "
                                    "temporarily down.",
                            fix="Wait. It either completes or is automatically reversed within a few hours."),
    "AUTO_REVERSAL": dict(title="OPay reversed the payment",
                          explain="OPay automatically sent the money back after it couldn't confirm the payment "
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


# What a genuine receipt's reference looks like. Every Nigerian bank prints the NIP session ID: the sending
# bank's NIBSS code, then the date and time, then 12 digits. Public knowledge, used by the receipt checker.
BANK_REF_FORMATS: dict[str, tuple[str, str]] = {
    bank: (rf"{code}\d{{24}}", f"a 30-digit session ID starting with {code}, {bank}'s NIBSS code, then the date")
    for bank, code in region.BANK_CODES.items() if bank != region.HOME_BANK
}
# Where the date sits inside the session ID, and its format (the time follows it).
BANK_REF_DATES: dict[str, tuple[int, str]] = {bank: (6, "%y%m%d") for bank in BANK_REF_FORMATS}
WALLET_REF_FORMAT = (r"\d{20}", region.WALLET_REF_DESC)
FREE_MAIL_DOMAINS = {"quickmail.example", "freemail.example", "inboxly.example"}

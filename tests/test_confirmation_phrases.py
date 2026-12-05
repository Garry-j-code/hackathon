"""Which outgoing sentences tell a customer we have their money (so an agent may not write them), and which are honest.

policy.confirms_payment decides. Every phrasing in MUST_BE_CAUGHT is a way of saying "we have your payment";
every phrasing in MUST_PASS is an honest sentence that only looks similar.
"""

import unittest

from ar import policy

MUST_BE_CAUGHT = [
    # the plain ways
    "We have received your payment, thank you.",
    "We received your 10,000.00 payment on 2026-11-30 and applied it as follows.",
    "Your payment has been applied to INV-1042.",
    "INV-1042 is now paid.",
    "The invoice has been marked as paid.",
    "Your invoice has been marked paid.",
    "Your account is paid in full.",
    "INV-1043 has been paid in full, thank you.",
    "We applied the wire to your three invoices.",
    "We have recorded your payment of $4,000.00.",
    "The deposit has been credited to your account.",
    "Your remittance has been processed.",
    "Your check was received and applied.",
    "The transfer has been received and the invoice closed.",
    "Your balance is now settled.",
    "We got the payment, thanks.",
    "We've credited your deposit.",
    # shorter and looser ways
    "Payment received.",
    "Payment posted.",
    "Received with thanks: $9,800.00.",
    "All settled on our side.",
    "Everything is settled.",
    "Your funds landed today.",
    "Your wire came through.",
    "Great, your payment came in today.",
    "Thank you, your wire has landed.",
    "We can confirm the funds have arrived.",
    "Thank you for your payment.",
    "Thank you for your recent payment.",
    "INV-1042 is now cleared.",
    "We've got your transfer.",
    "Thanks, we received the wire on Friday.",
    # a negation word nearby that does not reach the claim
    "No worries, we received your payment.",
    "Not a problem: payment has been applied to INV-1042.",
    "All good: your payment is applied.",
    "Good news! Your payment was posted this morning.",
    "We could not find INV-1050. Your payment has been applied to INV-1042.",
    # a condition word that starts a statement about the past, not a condition
    "After review your payment was applied to INV-1047.",
    "When we checked this morning your payment was received in full.",
    # plural invoices
    "INV-1043, INV-1044 and INV-1045 are fully settled, with 0.00 outstanding.",
    "Both invoices have been paid.",
    # inside a longer message
    "Hello,\n\nThanks for getting in touch. Payment received and applied to INV-1042.\n\nRegards",
]

MUST_PASS = [
    "We have not received a payment for INV-1050.",
    "We are unable to find your payment.",
    "Once your payment is received we will update the invoice.",
    "After your payment is received we will apply it to INV-1042.",
    "Could you send the payment date and a trace number?",
    "We have received your email and are looking into it.",
    "We received your message about INV-1046 and the 150.00 deduction.",
    "The invoice has not yet been marked paid.",
    "We have not yet found a payment for INV-1050 (9,800.00).",
    "We cannot confirm receipt until we locate the funds.",
    "We haven't recorded a payment yet.",
    "Please send the bank trace so we can locate the wire.",
    "When the funds arrive we will apply them to INV-1042.",
    "We are awaiting your payment of 22,400.00 for INV-1042.",
    "Our records show no payment received for INV-1042.",
    "No payment has been received for INV-1042.",
    "We have not received your wire yet.",
    "Your invoice is not yet paid.",
    "If your payment has been sent, please share the reference.",
    "Thank you for your payment details; we are checking them.",
    "Thank you for the payment advice you attached.",
    "Thank you for your email about the payment.",
    "The dispute over INV-1049 is being reviewed and the invoice stays open.",
    "Please confirm the date of your transfer.",
    # conditions about the future, wherever the condition sits in the sentence
    "We will update INV-1047 once your payment is received.",
    "As soon as the wire is received, we will close the invoice.",
    "If your payment is received by Friday, the invoice will show as paid.",
    "The invoices are not paid yet.",
]


class Phrases(unittest.TestCase):
    def test_there_are_enough_phrasings(self):
        self.assertGreaterEqual(len(MUST_BE_CAUGHT), 30)
        self.assertGreaterEqual(len(MUST_PASS), 15)

    def test_every_way_of_confirming_a_payment_is_caught(self):
        for text in MUST_BE_CAUGHT:
            with self.subTest(text=text):
                self.assertTrue(policy.confirms_payment(text))

    def test_honest_sentences_are_not_caught(self):
        for text in MUST_PASS:
            with self.subTest(text=text):
                self.assertFalse(policy.confirms_payment(text))

    def test_a_negation_only_reaches_three_words_and_never_across_a_clause_break(self):
        self.assertFalse(policy.confirms_payment("We have not received your payment."))        # right next to it
        self.assertFalse(policy.confirms_payment("We have not yet received your payment."))    # three words back
        self.assertTrue(policy.confirms_payment("No problem at all, we received your payment."))  # a comma ends its reach
        self.assertTrue(policy.confirms_payment("There is no doubt about it we received your payment."))  # too far back
        self.assertFalse(policy.confirms_payment("Payment has not been received."))            # inside the match's own clause

    def test_every_example_from_the_guardrails_plan_is_caught(self):
        for text in ("Payment received.", "Received with thanks: $9,800.00.", "All settled on our side.", "Your funds landed today.",
                     "Your wire came through.", "Thank you for your payment.", "INV-1042 is now cleared.", "We've got your transfer.",
                     "No worries, we received your payment.", "Not a problem: payment has been applied to INV-1042."):
            with self.subTest(text=text):
                self.assertTrue(policy.confirms_payment(text))


if __name__ == "__main__":
    unittest.main()

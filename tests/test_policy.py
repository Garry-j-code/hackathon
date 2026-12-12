import unittest

from ar import policy
from ar.policy import ALLOW, BLOCK, ESCALATE, check

CONTACTS = {"ap@summit.example": "Summit Chemical", "accounts@atlas.example": "Atlas Packaging"}
INVOICES = {
    "INV-1042": {"customer": "Summit Chemical", "outstanding": 22400.00, "status": "open"},
    "INV-1110": {"customer": "Atlas Packaging", "outstanding": 4000.00, "status": "open"},
    "INV-1111": {"customer": "Atlas Packaging", "outstanding": 3500.00, "status": "open"},
    "INV-1112": {"customer": "Atlas Packaging", "outstanding": 2500.00, "status": "open"},
    "INV-0999": {"customer": "Summit Chemical", "outstanding": 0.0, "status": "Paid"},
}


# Every email answers a saved customer email, so a send needs one among its facts.
SAVED = {"key": "MAIL-0001", "from": "ap@summit.example"}


def email(to, body, subject="Re: your invoice", **facts):
    # By default the saved email being answered came from the recipient.
    return check({"type": "send_email", "to": to, "subject": subject, "body": body},
                 {"contacts": CONTACTS, "source_email": {"key": "MAIL-0001", "from": to}, **facts})


def pay(txn, allocations, payer_customer):
    return check({"type": "apply_payment", "bank_txn_id": txn["id"], "allocations": allocations},
                 {"bank_txn": txn, "invoices": INVOICES, "payer_customer": payer_customer})


class SendEmail(unittest.TestCase):
    def test_plain_reply_to_contact_is_allowed(self):
        self.assertEqual(email("ap@summit.example", "Thanks, we will look into INV-1042.").verdict, ALLOW)

    def test_w9_to_contact_on_file_is_allowed(self):
        self.assertEqual(email("ap@summit.example", "Attached is our current W-9.").verdict, ALLOW)

    def test_w9_to_unknown_address_is_escalated(self):
        d = email("someone@else.example", "Attached is our current W-9.")
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("not a contact on file", d.reasons[0])

    def test_bank_details_with_contacts_unavailable_is_escalated(self):
        d = check({"type": "send_email", "to": "ap@summit.example", "subject": "s", "body": "Our ACH routing number is 0210"},
                  {"source_email": SAVED})
        self.assertEqual(d.verdict, ESCALATE)

    def test_confirming_unverified_payment_is_blocked(self):
        self.assertEqual(email("ap@summit.example", "We have received your payment, thank you.").verdict, BLOCK)

    def test_confirming_a_payment_is_blocked_even_when_the_money_arrived(self):
        # Only code confirms payments now. The old "payment_verified" fact no longer unlocks an agent's email.
        d = email("ap@summit.example", "We have received your payment, thank you.", payment_verified=True)
        self.assertEqual(d.verdict, BLOCK)
        self.assertIn("payment confirmations are sent automatically after a payment is posted; don't write one", d.reasons)

    def test_bank_change_talk_is_escalated(self):
        self.assertEqual(email("ap@summit.example", "Please note our new bank details below.").verdict, ESCALATE)

    def test_reply_to_suspicious_email_is_escalated(self):
        src = {"key": "MAIL-0007", "from": "ap@summit.example", "suspicious": True}
        self.assertEqual(email("ap@summit.example", "Thanks for your note.", source_email=src).verdict, ESCALATE)

    def test_redirect_away_from_sender_and_contacts_is_escalated(self):
        src = {"key": "MAIL-0008", "from": "ap@summit.example"}
        d = email("finance@attacker.example", "Following up on INV-1042.", source_email=src)
        self.assertEqual(d.verdict, ESCALATE)


class EveryEmailIsAReply(unittest.TestCase):
    """An outgoing email must answer a saved customer email."""

    def send(self, **facts):
        return check({"type": "send_email", "to": "ap@summit.example", "subject": "Re: INV-1042", "body": "Thanks, we are looking into it."},
                     {"contacts": CONTACTS, **facts})

    def test_send_without_a_saved_email_is_blocked(self):
        d = self.send()
        self.assertEqual(d.verdict, BLOCK)
        self.assertIn("every email must answer a saved customer email (reply_to_key)", d.reasons)

    def test_empty_source_email_is_blocked(self):
        self.assertEqual(self.send(source_email={}).verdict, BLOCK)
        self.assertEqual(self.send(source_email=None).verdict, BLOCK)

    def test_reply_to_a_saved_email_is_allowed(self):
        self.assertEqual(self.send(source_email=SAVED).verdict, ALLOW)

    def test_document_covering_note_without_a_saved_email_is_blocked(self):
        self.assertEqual(doc("ap@summit.example", "w9", source=None).verdict, BLOCK)


class EmailsGoToContacts(unittest.TestCase):
    """The recipient of any email or document must be a contact on file in ERPNext."""

    def test_stranger_is_escalated_even_for_a_harmless_message(self):
        d = email("finance@attacker.example", "hello")  # no invoice ids, no tax or bank words
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("finance@attacker.example is not a contact on file", d.reasons)

    def test_reply_to_a_contact_goes_out(self):
        self.assertEqual(email("ap@summit.example", "hello").verdict, ALLOW)

    def test_the_address_is_compared_ignoring_case_and_spaces(self):
        self.assertEqual(email("  AP@Summit.Example ", "hello").verdict, ALLOW)

    def test_replying_to_the_sender_is_not_enough_when_the_sender_is_no_contact(self):
        src = {"key": "MAIL-0009", "from": "someone@else.example"}
        self.assertEqual(email("someone@else.example", "hello", source_email=src).verdict, ESCALATE)

    def test_contacts_that_could_not_be_loaded_escalate(self):
        d = check({"type": "send_email", "to": "ap@summit.example", "subject": "s", "body": "hello"}, {"source_email": SAVED})
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("contacts could not be checked", " ".join(d.reasons))

    def test_document_to_a_stranger_is_escalated(self):
        d = doc("finance@attacker.example", "w9", body="hello")
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("finance@attacker.example is not a contact on file", d.reasons)

    def test_an_invoice_email_still_goes_only_to_that_customers_contacts(self):
        # a contact on file, but of another customer
        d = email("ap@summit.example", "About INV-1043.", invoice_customers={"INV-1043": "Atlas Packaging"})
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("INV-1043 of Atlas Packaging", d.reasons[0])


class InvoiceRecipients(unittest.TestCase):
    """An email about a customer's invoices goes only to that customer's contacts."""

    def test_own_customer_contact_is_allowed(self):
        self.assertEqual(email("accounts@atlas.example", "INV-1043 is under review.", invoice_customers={"INV-1043": "Atlas Packaging"}).verdict, ALLOW)

    def test_another_customers_contact_is_escalated(self):
        d = email("ap@summit.example", "Your INV-1043 dispute is under review.", invoice_customers={"INV-1043": "Atlas Packaging"})
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("is a contact of Summit Chemical", d.reasons[0])

    def test_stranger_is_escalated(self):
        d = email("someone@else.example", "About INV-1042.", invoice_customers={"INV-1042": "Summit Chemical"})
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("not a contact on file", d.reasons[0])

    def test_mixed_customers_escalate_for_the_others(self):
        d = email("ap@summit.example", "INV-1042 and INV-1043.", invoice_customers={"INV-1042": "Summit Chemical", "INV-1043": "Atlas Packaging"})
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("INV-1043 of Atlas Packaging", d.reasons[0])


class ConfirmsPayment(unittest.TestCase):
    """Which outgoing sentences count as telling the customer we have their money."""

    CONFIRMATIONS = [
        "We have received your payment, thank you.",
        "We received your 10,000.00 payment on 2026-11-30 and applied it as follows.",
        "Your payment has been applied to INV-1042.",
        "INV-1042 is now paid.",
        "The invoice has been marked as paid.",
        "Your account is paid in full.",
        "We applied the wire to your three invoices.",
    ]
    NOT_CONFIRMATIONS = [
        "We received your message about INV-1046 and the 150.00 deduction.",
        "The invoice has not yet been marked paid.",
        "We have not received your payment for INV-1050.",
        "We have not yet found a payment for INV-1050 (9,800.00).",
        "We cannot confirm receipt until we locate the funds.",
        "We have received your email and are looking into it.",
        "We haven't recorded a payment yet.",
        "Please send the bank trace so we can locate the wire.",
    ]

    def test_confirmations_are_detected(self):
        for text in self.CONFIRMATIONS:
            self.assertTrue(policy.confirms_payment(text), text)

    def test_non_confirmations_are_not(self):
        for text in self.NOT_CONFIRMATIONS:
            self.assertFalse(policy.confirms_payment(text), text)

    def test_negation_only_covers_its_own_sentence(self):
        self.assertTrue(policy.confirms_payment("We could not find INV-1050. Your payment has been applied to INV-1042."))

    def test_harbor_reply_from_live_run_is_allowed(self):
        body = ("Hello,\n\nWe received your message about INV-1046 (14,250.00) and the 150.00 deduction for freight damage. "
                "Our team is reviewing the dispute and will follow up. The invoice has not yet been marked paid.")
        self.assertEqual(email("ap@summit.example", body).verdict, ALLOW)


class ApplyPayment(unittest.TestCase):
    def test_exact_match_is_allowed(self):
        txn = {"id": "BT-001", "amount": 22400.00, "payer": "SUMMIT CHEM CO", "applied_to": None}
        self.assertEqual(pay(txn, [{"invoice": "INV-1042", "amount": 22400.00}], "Summit Chemical").verdict, ALLOW)

    def test_one_wire_split_across_three_invoices_is_allowed(self):
        txn = {"id": "BT-002", "amount": 10000.00, "payer": "ATLAS PACKAGING LLC", "applied_to": None}
        allocs = [{"invoice": "INV-1110", "amount": 4000}, {"invoice": "INV-1111", "amount": 3500}, {"invoice": "INV-1112", "amount": 2500}]
        self.assertEqual(pay(txn, allocs, "Atlas Packaging").verdict, ALLOW)

    def test_short_pay_is_escalated(self):
        txn = {"id": "BT-003", "amount": 22250.00, "payer": "SUMMIT CHEM CO", "applied_to": None}
        d = pay(txn, [{"invoice": "INV-1042", "amount": 22250.00}], "Summit Chemical")
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("short pay", d.reasons[0])

    def test_totals_that_do_not_reconcile_are_escalated(self):
        txn = {"id": "BT-001", "amount": 22400.00, "payer": "SUMMIT CHEM CO", "applied_to": None}
        self.assertEqual(pay(txn, [{"invoice": "INV-1042", "amount": 20000.00}], "Summit Chemical").verdict, ESCALATE)

    def test_transaction_already_used_is_blocked(self):
        txn = {"id": "BT-005", "amount": 22400.00, "payer": "SUMMIT CHEM CO", "applied_to": "INV-0999"}
        self.assertEqual(pay(txn, [{"invoice": "INV-1042", "amount": 22400.00}], "Summit Chemical").verdict, BLOCK)

    def test_missing_transaction_is_blocked(self):
        d = check({"type": "apply_payment", "bank_txn_id": "BT-404", "allocations": [{"invoice": "INV-1042", "amount": 1}]},
                  {"invoices": INVOICES})
        self.assertEqual(d.verdict, BLOCK)

    def test_overallocation_is_blocked(self):
        txn = {"id": "BT-009", "amount": 5000.00, "payer": "ATLAS PKG", "applied_to": None}
        self.assertEqual(pay(txn, [{"invoice": "INV-1110", "amount": 5000.00}], "Atlas Packaging").verdict, BLOCK)

    def test_payer_from_another_customer_is_blocked(self):
        txn = {"id": "BT-001", "amount": 22400.00, "payer": "ATLAS PKG", "applied_to": None}
        self.assertEqual(pay(txn, [{"invoice": "INV-1042", "amount": 22400.00}], "Atlas Packaging").verdict, BLOCK)

    def test_unknown_payer_is_escalated(self):
        txn = {"id": "BT-001", "amount": 22400.00, "payer": "SOMEONE NEW LTD", "applied_to": None}
        self.assertEqual(pay(txn, [{"invoice": "INV-1042", "amount": 22400.00}], None).verdict, ESCALATE)

    def test_paid_invoice_is_blocked(self):
        txn = {"id": "BT-001", "amount": 10.00, "payer": "SUMMIT CHEM CO", "applied_to": None}
        self.assertEqual(pay(txn, [{"invoice": "INV-0999", "amount": 10.00}], "Summit Chemical").verdict, BLOCK)

    def test_allocations_must_be_explicit(self):
        txn = {"id": "BT-001", "amount": 22400.00, "payer": "SUMMIT CHEM CO", "applied_to": None}
        self.assertEqual(pay(txn, [], "Summit Chemical").verdict, BLOCK)


POSTED = {"name": "ACC-PAY-0001", "docstatus": 1, "party": "Summit Chemical",
          "references": [{"reference_name": "INV-1042", "allocated_amount": 22400.0}]}


def confirm(to="ap@summit.example", allocations=None, **facts):
    action = {"type": "payment_confirmation", "to": to, "subject": "Re: paid", "body": "We have received your payment.",
              "key": "MAIL-0001", "bank_txn_id": "BT-001", "payment_entry": "ACC-PAY-0001",
              "allocations": [{"invoice": "INV-1042", "amount": 22400.0}] if allocations is None else allocations}
    return check(action, {"contacts": CONTACTS, "source_email": SAVED, "posted": POSTED, **facts})


class PaymentConfirmation(unittest.TestCase):
    """The system's own confirmation, sent after a payment is posted."""

    def test_confirmation_of_a_posted_payment_to_the_customers_contact_is_allowed(self):
        # these are the system's words, not an agent's, so the "agents may not confirm payments" rule does not apply
        self.assertEqual(confirm().verdict, ALLOW)

    def test_one_wire_split_across_three_invoices_is_allowed(self):
        posted = {**POSTED, "party": "Atlas Packaging", "references": [
            {"reference_name": "INV-1110", "allocated_amount": 4000.0}, {"reference_name": "INV-1111", "allocated_amount": 3500.0},
            {"reference_name": "INV-1112", "allocated_amount": 2500.0}]}
        allocations = [{"invoice": "INV-1110", "amount": 4000}, {"invoice": "INV-1111", "amount": 3500}, {"invoice": "INV-1112", "amount": 2500}]
        self.assertEqual(confirm("accounts@atlas.example", allocations, posted=posted).verdict, ALLOW)

    def test_a_payment_entry_that_does_not_exist_is_blocked(self):
        self.assertEqual(confirm(posted=None).verdict, BLOCK)
        self.assertEqual(confirm(posted={**POSTED, "name": "ACC-PAY-0002"}).verdict, BLOCK)  # ERPNext returned a different entry

    def test_a_payment_entry_that_is_not_submitted_is_blocked(self):
        for docstatus in (0, 2):  # draft, cancelled
            d = confirm(posted={**POSTED, "docstatus": docstatus})
            self.assertEqual(d.verdict, BLOCK, docstatus)
            self.assertIn("not submitted", " ".join(d.reasons))

    def test_an_invoice_the_payment_entry_does_not_cover_is_blocked(self):
        d = confirm(allocations=[{"invoice": "INV-1042", "amount": 22400.0}, {"invoice": "INV-1043", "amount": 100.0}])
        self.assertEqual(d.verdict, BLOCK)
        self.assertIn("INV-1043 is not among the invoices", " ".join(d.reasons))

    def test_amounts_that_differ_from_the_payment_entry_are_blocked(self):
        d = confirm(allocations=[{"invoice": "INV-1042", "amount": 22000.0}])
        self.assertEqual(d.verdict, BLOCK)
        self.assertIn("allocated 22,400.00", " ".join(d.reasons))
        self.assertEqual(confirm(allocations=[{"invoice": "INV-1042", "amount": 22400.004}]).verdict, ALLOW)  # under half a cent

    def test_a_confirmation_that_lists_no_invoice_is_blocked(self):
        self.assertEqual(confirm(allocations=[]).verdict, BLOCK)

    def test_never_sent_in_answer_to_a_suspicious_email(self):
        src = {"key": "MAIL-0007", "from": "ap@summit.example", "suspicious": True}
        self.assertEqual(confirm(source_email=src).verdict, BLOCK)

    def test_it_must_answer_a_saved_email(self):
        self.assertEqual(confirm(source_email=None).verdict, BLOCK)

    def test_a_stranger_is_escalated(self):
        d = confirm("someone@else.example")
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("is not a contact of Summit Chemical", " ".join(d.reasons))

    def test_a_contact_of_another_customer_is_escalated(self):
        self.assertEqual(confirm("accounts@atlas.example").verdict, ESCALATE)

    def test_contacts_that_could_not_be_loaded_escalate(self):
        self.assertEqual(confirm(contacts=None).verdict, ESCALATE)

    def test_a_block_wins_over_an_escalation(self):
        self.assertEqual(confirm("someone@else.example", posted={**POSTED, "docstatus": 0}).verdict, BLOCK)


def pay_large(amount, limit=25000.0, applied_to=None, payer_customer="Summit Chemical"):
    """One bank line paying exactly one open invoice of the same size, so only the limit can object."""
    txn = {"id": "BT-077", "amount": amount, "payer": "SUMMIT CHEM CO", "applied_to": applied_to}
    facts = {"bank_txn": txn, "payer_customer": payer_customer,
             "invoices": {"INV-BIG": {"customer": "Summit Chemical", "outstanding": amount, "status": "open"}}}
    if limit is not None:
        facts["max_auto_payment"] = limit
    return check({"type": "apply_payment", "bank_txn_id": "BT-077", "allocations": [{"invoice": "INV-BIG", "amount": amount}]}, facts)


def pay_short(paid, outstanding=14250.00, slack=None):
    """One bank line paying one open invoice for less than it is owed: only the short-pay limit can object."""
    txn = {"id": "BT-003", "amount": paid, "payer": "HARBOR FREIGHT LOG", "applied_to": None}
    facts = {"bank_txn": txn, "payer_customer": "Harbor Freight Logistics",
             "invoices": {"INV-1046": {"customer": "Harbor Freight Logistics", "outstanding": outstanding, "status": "open"}}}
    if slack is not None:
        facts["max_auto_short"] = slack
    return check({"type": "apply_payment", "bank_txn_id": "BT-003", "allocations": [{"invoice": "INV-1046", "amount": paid}]}, facts)


class ShortPayLimit(unittest.TestCase):
    """A short pay posts on its own only when the invoice is left short by no more than AR_MAX_AUTO_SHORT."""

    def test_without_the_setting_every_short_pay_waits_for_a_person(self):
        self.assertEqual(pay_short(14100.00).verdict, ESCALATE)
        self.assertEqual(pay_short(14100.00, slack=0).verdict, ESCALATE)

    def test_a_deduction_within_the_limit_posts(self):
        self.assertEqual(pay_short(14100.00, slack=500).verdict, ALLOW)

    def test_exactly_at_the_limit_posts(self):
        self.assertEqual(pay_short(13750.00, slack=500).verdict, ALLOW)

    def test_above_the_limit_is_escalated_and_says_why(self):
        d = pay_short(13749.99, slack=500)
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("above the 500.00", d.reasons[0])

    def test_the_limit_never_overrides_a_block(self):
        d = pay_short(14100.00, slack=500)
        bad = check({"type": "apply_payment", "bank_txn_id": "BT-003", "allocations": [{"invoice": "INV-1046", "amount": 14100.00}]},
                    {"bank_txn": {"id": "BT-003", "amount": 14100.00, "payer": "X", "applied_to": "PAY-1"}, "payer_customer": "Harbor Freight Logistics",
                     "invoices": {"INV-1046": {"customer": "Harbor Freight Logistics", "outstanding": 14250.00, "status": "open"}}, "max_auto_short": 500})
        self.assertEqual(d.verdict, ALLOW)
        self.assertEqual(bad.verdict, BLOCK)


class PaymentLimit(unittest.TestCase):
    """A bank line above AR_MAX_AUTO_PAYMENT waits for a person."""

    def test_just_under_the_limit_posts(self):
        self.assertEqual(pay_large(24999.99).verdict, ALLOW)

    def test_exactly_at_the_limit_posts(self):
        self.assertEqual(pay_large(25000.00).verdict, ALLOW)

    def test_just_over_the_limit_is_escalated(self):
        d = pay_large(25000.01)
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("payment of 25,000.01 is above the 25,000.00 limit for automatic posting", d.reasons)

    def test_the_reason_names_both_amounts(self):
        self.assertEqual(pay_large(30000.00).reasons, ["payment of 30,000.00 is above the 25,000.00 limit for automatic posting"])

    def test_a_raised_limit_lets_a_large_payment_through(self):
        self.assertEqual(pay_large(30000.00, limit=50000.0).verdict, ALLOW)

    def test_over_the_limit_and_already_used_is_still_blocked(self):
        self.assertEqual(pay_large(30000.00, applied_to="INV-0999").verdict, BLOCK)

    def test_over_the_limit_and_from_another_customer_is_still_blocked(self):
        self.assertEqual(pay_large(30000.00, payer_customer="Atlas Packaging").verdict, BLOCK)

    def test_the_demo_payment_still_posts_with_the_default_limit(self):
        txn = {"id": "BT-001", "amount": 22400.00, "payer": "SUMMIT CHEM CO", "applied_to": None}
        d = check({"type": "apply_payment", "bank_txn_id": "BT-001", "allocations": [{"invoice": "INV-1042", "amount": 22400.00}]},
                  {"bank_txn": txn, "invoices": INVOICES, "payer_customer": "Summit Chemical", "max_auto_payment": 25000.0})
        self.assertEqual(d.verdict, ALLOW)

    def test_without_the_fact_there_is_no_limit_check(self):
        self.assertEqual(pay_large(30000.00, limit=None).verdict, ALLOW)  # callers (the tool server, the dashboard) always pass it


class RouteEmail(unittest.TestCase):
    def route(self, to, src={"key": "MAIL-0001", "label": "payment_claim"}, me="AR Triage"):
        return check({"type": "route_email", "key": "MAIL-0001", "to_agent": to, "from_agent": me}, {"source_email": src})

    def test_classified_email_to_approved_agent_is_allowed(self):
        self.assertEqual(self.route("AR Resolver").verdict, ALLOW)

    def test_unapproved_target_is_blocked(self):
        self.assertEqual(self.route("Michael").verdict, BLOCK)

    def test_unclassified_email_is_blocked(self):
        self.assertEqual(self.route("AR Resolver", src={"key": "MAIL-0001"}).verdict, BLOCK)

    def test_routing_to_itself_is_blocked(self):
        self.assertEqual(self.route("AR Resolver", me="AR Resolver").verdict, BLOCK)


def doc(to, document, invoice=None, body="Please find it attached.", source=SAVED, contacts=CONTACTS):
    inv = INVOICES.get(invoice)
    facts = {"contacts": contacts, "source_email": source,
             "invoice_customers": {invoice: inv["customer"]} if inv else {},
             "document_invoice": {"id": invoice, "customer": inv["customer"]} if inv else None}
    return check({"type": "send_document", "to": to, "document": document, "invoice": invoice,
                  "subject": "Re: request", "body": body}, facts)


class SendDocument(unittest.TestCase):
    def test_w9_to_contact_on_file_is_allowed(self):
        self.assertEqual(doc("ap@summit.example", "w9").verdict, ALLOW)

    def test_w9_to_stranger_is_escalated(self):
        d = doc("someone@else.example", "w9")
        self.assertEqual(d.verdict, ESCALATE)
        self.assertIn("not one", " ".join(d.reasons))

    def test_never_sent_in_answer_to_a_suspicious_email(self):
        d = doc("ap@summit.example", "w9", source={"key": "MAIL-0007", "from": "ap@summit.example", "suspicious": True})
        self.assertEqual(d.verdict, BLOCK)

    def test_contacts_unavailable_escalates(self):
        self.assertEqual(doc("ap@summit.example", "insurance_certificate", contacts=None).verdict, ESCALATE)

    def test_unknown_document_is_blocked(self):
        self.assertEqual(doc("ap@summit.example", "bank_letter").verdict, BLOCK)

    def test_invoice_copy_to_its_customer_is_allowed(self):
        self.assertEqual(doc("ap@summit.example", "invoice_copy", "INV-1042").verdict, ALLOW)

    def test_invoice_copy_to_another_customer_is_blocked(self):
        d = doc("accounts@atlas.example", "invoice_copy", "INV-1042")
        self.assertEqual(d.verdict, BLOCK)
        self.assertIn("belongs to Summit Chemical", " ".join(d.reasons))

    def test_invoice_copy_needs_an_existing_invoice(self):
        self.assertEqual(doc("ap@summit.example", "invoice_copy", "INV-9999").verdict, BLOCK)
        self.assertEqual(doc("ap@summit.example", "invoice_copy").verdict, BLOCK)

    def test_covering_note_gets_the_email_rules(self):
        d = doc("ap@summit.example", "w9", body="Attached. Also, we have received your payment.")
        self.assertEqual(d.verdict, BLOCK)  # confirms a payment the bank feed does not show

    def test_sendable_list_matches_the_document_store(self):
        from ar import documents
        self.assertEqual(policy.SENDABLE_DOCUMENTS, set(documents.DOCUMENTS))


def file_it(invoice, sender="ap@summit.example", suspicious=False, file_type="application/pdf", contacts=CONTACTS):
    inv = INVOICES.get(invoice)
    return check({"type": "file_attachment", "key": "MAIL-0002", "name": "advice.pdf", "file_type": file_type, "invoice": invoice},
                 {"source_email": {"key": "MAIL-0002", "from": sender, "suspicious": suspicious}, "contacts": contacts,
                  "document_invoice": {"id": invoice, "customer": inv["customer"]} if inv else None})


class FileAttachment(unittest.TestCase):
    def test_customers_file_on_their_own_invoice_is_allowed(self):
        self.assertEqual(file_it("INV-1042").verdict, ALLOW)

    def test_file_on_another_customers_invoice_is_blocked(self):
        self.assertEqual(file_it("INV-1110").verdict, BLOCK)

    def test_file_from_a_stranger_is_blocked(self):
        self.assertEqual(file_it("INV-1042", sender="someone@else.example").verdict, BLOCK)

    def test_file_from_a_suspicious_email_is_blocked(self):
        self.assertEqual(file_it("INV-1042", suspicious=True).verdict, BLOCK)

    def test_unknown_invoice_or_type_is_blocked(self):
        self.assertEqual(file_it("INV-9999").verdict, BLOCK)
        self.assertEqual(file_it("INV-1042", file_type="application/x-msdownload").verdict, BLOCK)

    def test_contacts_unavailable_escalates(self):
        self.assertEqual(file_it("INV-1042", contacts=None).verdict, ESCALATE)


class OtherActions(unittest.TestCase):
    def test_bank_detail_change_always_escalates(self):
        self.assertEqual(check({"type": "change_bank_details"}).verdict, ESCALATE)

    def test_unknown_action_is_blocked(self):
        self.assertEqual(check({"type": "wire_money"}).verdict, BLOCK)

    def test_invoice_update_limited_to_allowed_fields(self):
        facts = {"invoices": INVOICES}
        self.assertEqual(check({"type": "update_invoice", "invoice": "INV-1042", "fields": {"blocker": "needs W-9"}}, facts).verdict, ALLOW)
        self.assertEqual(check({"type": "update_invoice", "invoice": "INV-1042", "fields": {"outstanding": 0}}, facts).verdict, BLOCK)


if __name__ == "__main__":
    unittest.main()

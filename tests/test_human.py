"""Offline tests of a person's decisions on the human queue: fake MongoDB, no ERPNext, no email."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ar import events, human, policy, store


class FakeCollection:
    def __init__(self, docs):
        self.docs = {d["id"]: dict(d) for d in docs}

    def find_one(self, query, projection=None):
        d = self.docs.get(query["id"])
        return dict(d) if d else None

    def update_one(self, query, update):
        d = self.docs.get(query["id"])
        if d and all(d.get(k) == v for k, v in query.items()):
            d.update(update["$set"])

    def find_one_and_update(self, query, update, projection=None):
        """Like MongoDB: change the first matching item and return it as it was before, or None if nothing matches."""
        d = self.docs.get(query["id"])
        if d and all(d.get(k) == v for k, v in query.items()):
            before = dict(d)
            d.update(update["$set"])
            return before
        return None


class FakeDb:
    def __init__(self, docs):
        self.human_queue = FakeCollection(docs)


ESCALATION = {"id": "HQ-1", "status": "open", "ts": "2026-12-05T03:14:26+00:00",
              "action": {"type": "agent_escalation", "key": "MAIL-0008"}, "reasons": ["Harbor short-paid by 150"]}
HELD_PAYMENT = {"id": "HQ-2", "status": "open", "ts": "2026-12-05T03:14:26+00:00",
                "action": {"type": "apply_payment", "bank_txn_id": "BT-003", "allocations": [{"invoice": "INV-1046", "amount": 14100}]},
                "reasons": ["short pay: INV-1046 would stay partly open"]}


class Decisions(unittest.TestCase):
    def setUp(self):
        tmp = self.tmp = Path(tempfile.mkdtemp())
        self.db = FakeDb([ESCALATION, HELD_PAYMENT])
        for p in (mock.patch.object(store, "db", return_value=self.db),
                  mock.patch.object(events, "LOG_DIR", tmp), mock.patch.object(events, "EVENTS", tmp / "events.jsonl")):
            p.start()
            self.addCleanup(p.stop)

    def item(self, item_id):
        return self.db.human_queue.docs[item_id]

    def test_agent_escalation_is_marked_handled_with_note_and_nothing_carried_out(self):
        with mock.patch.object(human, "_carry_out") as carry:
            out = human.decide("HQ-1", "approve", "Called Harbor, accepted the deduction")
        carry.assert_not_called()
        self.assertEqual((out["status"], self.item("HQ-1")["note"]), ("handled", "Called Harbor, accepted the deduction"))

    def test_agent_escalation_can_be_dismissed(self):
        human.decide("HQ-1", "reject")
        self.assertEqual(self.item("HQ-1")["status"], "rejected")

    def test_held_action_is_carried_out_after_a_fresh_policy_check(self):
        with mock.patch.object(human, "_facts", return_value={}), \
             mock.patch.object(policy, "check", return_value=policy.Decision(policy.ESCALATE, ["short pay"])), \
             mock.patch.object(human, "_carry_out", return_value="posted ACC-PAY-9") as carry:
            out = human.decide("HQ-2", "approve", "Accepted the freight deduction")
        carry.assert_called_once()
        self.assertEqual((out["status"], out["outcome"]), ("approved", "posted ACC-PAY-9"))

    def test_approval_never_overrides_a_block(self):
        with mock.patch.object(human, "_facts", return_value={}), \
             mock.patch.object(policy, "check", return_value=policy.Decision(policy.BLOCK, ["bank transaction BT-003 is already applied"])), \
             mock.patch.object(human, "_carry_out") as carry, self.assertRaises(human.DecisionError) as ctx:
            human.decide("HQ-2", "approve")
        carry.assert_not_called()
        self.assertIn("already applied", str(ctx.exception))
        self.assertEqual(self.item("HQ-2")["status"], "open")  # still waiting for a person

    def _approve_payment_with(self, send_verdict, update_fails=None):
        """Approve HQ-2 with closure, ERPNext and the mailbox faked; the send policy verdict is chosen."""
        from ar import closure, mailbox
        from ar.tools import context

        class FakeErp:
            def invoice(self, inv):
                return {"id": inv, "customer": "Harbor Freight Logistics", "amount": 14250.0, "outstanding": 150.0, "status": "Partly Paid"}

            def get(self, doctype, name):  # the Payment Entry as ERPNext holds it after posting
                return {"name": name, "docstatus": 1, "party": "Harbor Freight Logistics",
                        "references": [{"reference_name": "INV-1046", "allocated_amount": 14100.0}]}

            def list(self, doctype, filters=None, fields=None, **kwargs):
                return [{"name": "Northstar Supply Co.", "default_currency": "USD"}]

            def contacts_on_file(self):
                return {"ap@harbor.example": "Harbor Freight Logistics"}

        self.FakeErp = FakeErp
        txn = {"id": "BT-003", "amount": 14100.0, "date": "2026-12-01", "payer": "HARBOR FREIGHT LOG", "applied_to": None, "payer_customer": "Harbor Freight Logistics"}
        record = {"key": "MAIL-0019", "from": "ap@harbor.example", "subject": "Short payment on INV-1046", "invoices": ["INV-1046"]}
        self.txn, self.record = txn, record

        def check(action, facts):
            if action["type"] == "payment_confirmation":
                return policy.Decision(send_verdict, ["test"])
            if action["type"] == "apply_payment":
                return policy.Decision(policy.ESCALATE, ["short pay"])
            return policy.Decision(policy.ALLOW, [])

        facts = {"bank_txn": txn, "invoices": {"INV-1046": {"customer": "Harbor Freight Logistics", "outstanding": 14250.0, "status": "Unpaid"}}}
        with mock.patch.object(human, "_facts", return_value=facts), mock.patch.object(policy, "check", side_effect=check), \
             mock.patch.object(context, "erp", return_value=FakeErp()), \
             mock.patch.object(context, "HUMAN_QUEUE", self.tmp / "human_queue.jsonl"), mock.patch.object(store, "put_escalation"), \
             mock.patch.object(closure, "post_payment", return_value="ACC-PAY-9"), \
             mock.patch.object(closure, "update_invoice", side_effect=update_fails) as update, \
             mock.patch.object(human, "_email_key_for", return_value="MAIL-0019"), \
             mock.patch.object(mailbox, "load", return_value=record), \
             mock.patch.object(mailbox, "send_email") as send:
            out = human.decide("HQ-2", "approve", "Accepted the deduction")
        return out, send, update

    def test_a_failure_after_the_payment_posted_still_closes_the_item(self):
        """ERPNext fails while updating the blocker, after the payment was posted and the customer told. The item
        must not go back to open: a second approval would be blocked (the bank line is used) and it could never close."""
        from ar.erp import ErpError
        out, send, update = self._approve_payment_with(policy.ALLOW, update_fails=ErpError("PUT Sales Invoice -> HTTP 504"))
        self.assertEqual(out["status"], "approved")
        self.assertIn("posted ACC-PAY-9", out["outcome"])
        self.assertIn("needs a person", out["outcome"])
        self.assertIn("HTTP 504", out["outcome"])
        send.assert_called_once()  # the confirmation still went out
        self.assertEqual(self.item("HQ-2")["status"], "approved")
        self.assertFalse(self.item("HQ-2").get("last_error"))

    def test_approved_payment_is_confirmed_to_the_customer_and_blocker_updated(self):
        out, send, update = self._approve_payment_with(policy.ALLOW)
        send.assert_called_once()
        to, subject, body, reply_to = send.call_args.args
        self.assertEqual((to, subject, reply_to), ("ap@harbor.example", "Re: Short payment on INV-1046", "MAIL-0019"))
        # the same fixed template an automatic payment gets, text and HTML, built from ERPNext and the bank feed
        from ar import confirmation
        expected = confirmation.build(self.FakeErp(), self.txn, [{"invoice": "INV-1046", "amount": 14100}], "ACC-PAY-9", self.record)
        self.assertEqual((subject, body, send.call_args.kwargs["html"]), expected)
        self.assertIn("Amount received: USD 14,100.00", body)
        self.assertIn("INV-1046   invoice total 14,250.00   applied 14,100.00   balance 150.00", body)
        self.assertIn("14,100.00", send.call_args.kwargs["html"])
        self.assertNotIn("Accepted the deduction", body + send.call_args.kwargs["html"])  # the person's note is internal
        update.assert_called_once()
        self.assertIn("150.00 remaining", update.call_args.args[2]["blocker"])
        self.assertIn("posted ACC-PAY-9; confirmation sent to ap@harbor.example", out["outcome"])

    def test_confirmation_the_policy_blocks_is_not_sent(self):
        out, send, _ = self._approve_payment_with(policy.BLOCK)
        send.assert_not_called()
        self.assertIn("posted ACC-PAY-9; confirmation not sent (blocked: test)", out["outcome"])

    def test_confirmation_the_policy_holds_is_queued_for_a_person_and_not_sent(self):
        out, send, _ = self._approve_payment_with(policy.ESCALATE)
        send.assert_not_called()
        self.assertIn("posted ACC-PAY-9; confirmation held for a person as HQ-", out["outcome"])

    def test_a_held_confirmation_is_sent_when_a_person_approves_it(self):
        from ar.tools import mail
        self.db.human_queue.docs["HQ-5"] = {"id": "HQ-5", "status": "open", "ts": "2026-12-05T03:14:26+00:00", "reasons": ["not a contact"],
                                            "action": {"type": "payment_confirmation", "to": "ap@harbor.example", "key": "MAIL-0019",
                                                       "bank_txn_id": "BT-003", "payment_entry": "ACC-PAY-9",
                                                       "allocations": [{"invoice": "INV-1046", "amount": 14100}]}}
        with mock.patch.object(human, "_facts", return_value={}), \
             mock.patch.object(policy, "check", return_value=policy.Decision(policy.ESCALATE, ["not a contact"])), \
             mock.patch.object(mail, "deliver_confirmation", return_value={"to": "ap@harbor.example"}) as deliver:
            out = human.decide("HQ-5", "approve", "Confirmed the contact by phone")
        deliver.assert_called_once()
        self.assertEqual((out["status"], out["outcome"]), ("approved", "sent the payment confirmation to ap@harbor.example"))

    def test_approved_document_is_sent_after_a_fresh_policy_check(self):
        from ar.tools import send_document
        self.db.human_queue.docs["HQ-3"] = {"id": "HQ-3", "status": "open", "ts": "2026-12-05T03:14:26+00:00", "reasons": ["not a contact"],
                                            "action": {"type": "send_document", "document": "w9", "to": "new@summit.example",
                                                       "subject": "Re: W-9", "body": "Attached.", "reply_to_key": "MAIL-0001"}}
        with mock.patch.object(human, "_facts", return_value={}), \
             mock.patch.object(policy, "check", return_value=policy.Decision(policy.ESCALATE, ["not a contact"])), \
             mock.patch.object(send_document, "send_document_now", return_value={"to": "new@summit.example", "attachment": "northstar-w9-demo.pdf"}) as send:
            out = human.decide("HQ-3", "approve", "Confirmed by phone with Summit's controller")
        send.assert_called_once()
        self.assertEqual((out["status"], out["outcome"]), ("approved", "sent northstar-w9-demo.pdf to new@summit.example"))

    def test_approving_a_held_email_that_answers_no_saved_email_is_blocked(self):
        from ar.tools import lookups
        self.db.human_queue.docs["HQ-4"] = {"id": "HQ-4", "status": "open", "ts": "2026-12-05T03:14:26+00:00", "reasons": ["held"],
                                            "action": {"type": "send_email", "to": "ap@summit.example", "subject": "Hello", "body": "Hello."}}
        with mock.patch.object(lookups, "contacts_on_file", return_value={"ap@summit.example": "Summit Chemical"}), \
             mock.patch.object(human, "_carry_out") as carry, self.assertRaises(human.DecisionError) as ctx:
            human.decide("HQ-4", "approve", "Looks fine")
        carry.assert_not_called()
        self.assertIn("every email must answer a saved customer email", str(ctx.exception))
        self.assertEqual(self.item("HQ-4")["status"], "open")

    def test_a_person_can_approve_a_payment_above_the_limit(self):
        txn = {"id": "BT-077", "amount": 30000.0, "date": "2026-12-01", "payer": "SUMMIT CHEM CO", "applied_to": None}
        facts = {"bank_txn": txn, "payer_customer": "Summit Chemical", "max_auto_payment": 25000.0,
                 "invoices": {"INV-BIG": {"customer": "Summit Chemical", "outstanding": 30000.0, "status": "Unpaid"}}}
        self.db.human_queue.docs["HQ-6"] = {"id": "HQ-6", "status": "open", "ts": "2026-12-05T03:14:26+00:00",
                                            "reasons": ["payment of 30,000.00 is above the 25,000.00 limit for automatic posting"],
                                            "action": {"type": "apply_payment", "bank_txn_id": "BT-077",
                                                       "allocations": [{"invoice": "INV-BIG", "amount": 30000.0}]}}
        # the real policy: the limit only escalates, so a person's approval carries the payment out
        with mock.patch.object(human, "_facts", return_value=facts), \
             mock.patch.object(human, "_carry_out", return_value="posted ACC-PAY-7") as carry:
            out = human.decide("HQ-6", "approve", "Checked the wire with the bank")
        carry.assert_called_once()
        self.assertEqual((out["status"], out["outcome"]), ("approved", "posted ACC-PAY-7"))

    def test_the_facts_for_a_payment_include_the_limit(self):
        from ar.tools import context, lookups
        txn = {"id": "BT-001", "amount": 22400.0, "applied_to": [], "payer_customer": "Summit Chemical"}
        inv = {"id": "INV-1042", "customer": "Summit Chemical", "amount": 22400.0, "outstanding": 22400.0, "status": "Overdue"}
        action = {"type": "apply_payment", "bank_txn_id": "BT-001", "allocations": [{"invoice": "INV-1042", "amount": 22400.0}]}
        erp = mock.Mock(invoice=mock.Mock(return_value=inv))
        with mock.patch.dict("os.environ", {"AR_MAX_AUTO_PAYMENT": "12345"}), mock.patch.object(lookups, "bank_feed", return_value=[txn]), \
             mock.patch.object(context, "erp", return_value=erp):
            self.assertEqual(human._facts(action)["max_auto_payment"], 12345.0)
        with mock.patch.dict("os.environ", {"AR_MAX_AUTO_PAYMENT": "lots"}), mock.patch.object(lookups, "bank_feed", return_value=[txn]), \
             mock.patch.object(context, "erp", return_value=erp), self.assertRaises(human.DecisionError):
            human._facts(action)

    def test_rejected_action_is_not_carried_out(self):
        with mock.patch.object(human, "_carry_out") as carry:
            out = human.decide("HQ-2", "reject", "Not acceptable")
        carry.assert_not_called()
        self.assertEqual(out["status"], "rejected")

    def test_an_item_is_decided_only_once(self):
        human.decide("HQ-1", "approve")
        with self.assertRaises(human.DecisionError):
            human.decide("HQ-1", "reject")

    def test_decision_is_logged(self):
        human.decide("HQ-1", "approve", "done")
        logged = (events.EVENTS).read_text(encoding="utf-8")
        self.assertIn('"kind": "human_decision"', logged)
        self.assertIn('"key": "MAIL-0008"', logged)


HELD_EMAIL = {"id": "HQ-7", "status": "open", "ts": "2026-12-05T03:14:26+00:00", "reasons": ["new@summit.example is not a contact on file"],
              "action": {"type": "send_email", "to": "new@summit.example", "subject": "Re: W-9", "body": "Hello.", "reply_to_key": "MAIL-0001"}}


class ApproveOnce(unittest.TestCase):
    """A queue item is claimed before anything is done, so approving it twice carries it out once."""

    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.db = FakeDb([dict(HELD_EMAIL)])
        for p in (mock.patch.object(store, "db", return_value=self.db), mock.patch.object(events, "LOG_DIR", tmp),
                  mock.patch.object(events, "EVENTS", tmp / "events.jsonl"),
                  mock.patch.object(human, "_facts", return_value={}),
                  mock.patch.object(policy, "check", return_value=policy.Decision(policy.ESCALATE, ["not a contact"]))):
            p.start()
            self.addCleanup(p.stop)

    def item(self):
        return self.db.human_queue.docs["HQ-7"]

    def test_two_decisions_on_one_open_item_carry_it_out_exactly_once(self):
        from ar import mailbox
        refused = []

        def send(*args, **kwargs):
            # a second click lands while the first is still sending: the item is claimed, so it is refused
            self.assertEqual(self.item()["status"], "processing")
            self.assertIn("claimed_at", self.item())
            try:
                human.decide("HQ-7", "approve", "second click")
            except human.DecisionError as exc:
                refused.append(str(exc))
            return {"to": "new@summit.example"}

        with mock.patch.object(mailbox, "send_email", side_effect=send) as sent:
            out = human.decide("HQ-7", "approve", "first click")
            with self.assertRaises(human.DecisionError) as late:  # and one that comes after it finished
                human.decide("HQ-7", "approve", "late click")
        self.assertEqual(sent.call_count, 1)
        self.assertEqual(refused, ["HQ-7 is already being handled or has been decided"])
        self.assertIn("already being handled or has been decided", str(late.exception))
        self.assertEqual((out["status"], self.item()["status"], self.item()["note"]), ("approved", "approved", "first click"))

    def test_an_item_being_handled_cannot_be_decided_by_anyone_else(self):
        self.item()["status"] = "processing"
        with self.assertRaises(human.DecisionError) as ctx:
            human.decide("HQ-7", "reject")
        self.assertIn("already being handled or has been decided", str(ctx.exception))
        self.assertEqual(self.item()["status"], "processing")  # the refusal changed nothing

    def test_a_failure_puts_the_item_back_open_with_the_error(self):
        from ar import mailbox
        with mock.patch.object(mailbox, "send_email", side_effect=mailbox.MailError("smtp is down")), self.assertRaises(mailbox.MailError):
            human.decide("HQ-7", "approve", "try it")
        self.assertEqual(self.item()["status"], "open")
        self.assertIn("smtp is down", self.item()["last_error"])
        self.assertNotIn("decided_by", self.item())
        self.assertIn('"kind": "human_decision_failed"', events.EVENTS.read_text(encoding="utf-8"))

    def test_after_a_failure_the_item_can_be_approved_and_carried_out_once(self):
        from ar import mailbox
        with mock.patch.object(mailbox, "send_email", side_effect=mailbox.MailError("smtp is down")), self.assertRaises(mailbox.MailError):
            human.decide("HQ-7", "approve")
        with mock.patch.object(mailbox, "send_email", return_value={"to": "new@summit.example"}) as sent:
            out = human.decide("HQ-7", "approve", "second try")
        sent.assert_called_once()
        self.assertEqual((out["status"], self.item()["status"], self.item()["last_error"]), ("approved", "approved", ""))

    def test_a_policy_block_on_the_fresh_check_puts_the_item_back_open(self):
        with mock.patch.object(policy, "check", return_value=policy.Decision(policy.BLOCK, ["no longer allowed"])), \
             self.assertRaises(human.DecisionError):
            human.decide("HQ-7", "approve")
        self.assertEqual((self.item()["status"], self.item()["last_error"].startswith("the policy blocks")), ("open", True))

    def test_a_rejection_is_claimed_too(self):
        out = human.decide("HQ-7", "reject", "no")
        self.assertEqual((out["status"], self.item()["status"]), ("rejected", "rejected"))
        with self.assertRaises(human.DecisionError):
            human.decide("HQ-7", "approve")

    def test_an_unknown_item_is_still_reported_as_unknown(self):
        with self.assertRaises(human.DecisionError) as ctx:
            human.decide("HQ-404", "approve")
        self.assertIn("no queue item HQ-404", str(ctx.exception))


class DashboardPage(unittest.TestCase):
    """ar/dashboard.html keeps its own copy of what a person can approve; it must not drift from ar.human."""

    PAGE = (Path(human.__file__).with_name("dashboard.html")).read_text(encoding="utf-8")

    def test_the_page_and_human_agree_on_which_actions_are_executable(self):
        import re
        listed = re.search(r"const EXECUTABLE = new Set\(\[(.*?)\]\)", self.PAGE).group(1)
        self.assertEqual(set(re.findall(r'"(\w+)"', listed)), human.EXECUTABLE)

    def test_approve_and_reject_buttons_are_drawn_only_for_open_items(self):
        # the buttons live in the map over `waiting`, and `waiting` is exactly the open items
        self.assertIn('const waiting = items.filter((q) => q.status === "open");', self.PAGE)
        self.assertEqual(self.PAGE.count('data-verdict="approve"'), 1)
        self.assertEqual(self.PAGE.count('data-verdict="reject"'), 1)
        buttons_at, rows_at = self.PAGE.index('data-verdict="approve"'), self.PAGE.index("const rows = waiting.map")
        decided_at = self.PAGE.index("const past = decided.length")
        self.assertTrue(rows_at < buttons_at < decided_at)  # inside the rows built from `waiting`, before the decided list


if __name__ == "__main__":
    unittest.main()

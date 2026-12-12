"""Offline tests of the default email template (ar.emailtemplate)."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ar import emailtemplate, events, mailbox


class Wrap(unittest.TestCase):
    def test_message_text_and_fixed_parts_are_in_both_versions(self):
        text, html = emailtemplate.wrap("Hello Summit,\n\nYour W-9 is attached.")
        for part in (text, html):
            self.assertIn("Your W-9 is attached.", part)
            self.assertIn("Kind regards,", part)
            self.assertIn("Accounts Receivable", part)
            self.assertIn("never ask you to change bank details", part)
        self.assertIn("Northstar Supply Co.", html)

    def test_what_the_agent_wrote_is_escaped_never_markup_or_links(self):
        _, html = emailtemplate.wrap('Hi <script>alert(1)</script> & <a href="https://evil.example">click</a>')
        self.assertNotIn("<script>", html)
        self.assertNotIn("<a href", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&amp;", html)

    def test_a_placeholder_typed_in_the_message_is_not_filled(self):
        text, html = emailtemplate.wrap("Reference {{company}} please")
        self.assertIn("{{company}}", text)
        self.assertIn("{{company}}", html)

    def test_lines_and_paragraphs_are_kept(self):
        _, html = emailtemplate.wrap("Line one\nLine two\n\nSecond paragraph")
        self.assertIn("Line one<br>Line two", html)
        self.assertEqual(html.count("margin:0 0 14px 0"), 2)

    def test_a_sign_off_the_agent_wrote_is_not_doubled(self):
        text, html = emailtemplate.wrap("Hello,\n\nDone.\n\nKind regards,\nAccounts Receivable\nNorthstar Supply Co.")
        self.assertEqual(text.count("Kind regards"), 1)
        self.assertEqual(html.count("Kind regards"), 1)
        text, _ = emailtemplate.wrap("Hello,\n\nDone.\n\nThanks,\nThe AR desk")
        self.assertNotIn("The AR desk", text)

    def test_a_sentence_that_starts_like_a_sign_off_is_kept(self):
        text, _ = emailtemplate.wrap("Hello,\n\nThank you for your patience while we review this.")
        self.assertIn("Thank you for your patience", text)
        text, _ = emailtemplate.wrap("Hello,\n\nWe checked.\n\nThank you.")
        self.assertIn("Thank you.", text)

    def test_a_message_that_is_only_a_sign_off_is_kept(self):
        text, _ = emailtemplate.wrap("Kind regards")
        self.assertIn("Kind regards", text)

    def test_company_name_comes_from_the_environment(self):
        with mock.patch.dict("os.environ", {"AR_COMPANY_NAME": "Acme & Sons", "AR_COMPANY_DEPARTMENT": "Collections"}):
            text, html = emailtemplate.wrap("Hello")
        self.assertIn("Acme &amp; Sons", html)
        self.assertIn("Collections\nAcme & Sons", text)


class FakeSMTP:
    sent = []

    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def login(self, *a): pass
    def send_message(self, msg): FakeSMTP.sent.append(msg)


class SentThroughTheTemplate(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        for p in (mock.patch.object(mailbox, "MAILBOX", tmp / "mailbox"), mock.patch.object(events, "LOG_DIR", tmp / "logs"),
                  mock.patch.object(events, "EVENTS", tmp / "logs" / "events.jsonl"), mock.patch.object(mailbox.smtplib, "SMTP_SSL", FakeSMTP),
                  mock.patch.dict("os.environ", {"AR_MAIL_ADDRESS": "desk@example.com", "AR_MAIL_APP_PASSWORD": "x"})):
            p.start()
            self.addCleanup(p.stop)
        FakeSMTP.sent = []
        mailbox._save({"key": "MAIL-0001", "from": "ap@summit.example", "subject": "Paid", "message_id": "<m1@summit.example>"})

    def test_a_document_reply_keeps_its_attachment_inside_the_template(self):
        mailbox.send_email("ap@summit.example", "x", "Our W-9 is attached.", reply_to_key="MAIL-0001", attachment=("w9.pdf", b"%PDF-1.4\n%%EOF\n"))
        msg = FakeSMTP.sent[0]
        self.assertEqual([p.get_filename() for p in msg.iter_attachments()], ["w9.pdf"])
        self.assertIn("Our W-9 is attached.", msg.get_body(("html",)).get_content())

    def test_an_email_with_its_own_html_is_not_wrapped_again(self):
        mailbox.send_email("ap@summit.example", "x", "Plain.", reply_to_key="MAIL-0001", html="<p>Own layout</p>")
        html = FakeSMTP.sent[0].get_body(("html",)).get_content()
        self.assertIn("Own layout", html)
        self.assertNotIn("Kind regards", html)


if __name__ == "__main__":
    unittest.main()

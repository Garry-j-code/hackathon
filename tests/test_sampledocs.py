"""The demo PDFs (data/samples) and the invoice print format: present, readable, and consistent with the demo data."""

import csv
import json
import re
import unicodedata
import unittest
from pathlib import Path

from ar import documents, sampledocs

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "data" / "samples"

try:
    from pypdf import PdfReader
except ImportError:  # pypdf is optional for the offline tests
    PdfReader = None


def text_of(name: str) -> str:
    text = "\n".join(page.extract_text() for page in PdfReader(SAMPLES / f"{name}.pdf").pages)
    return unicodedata.normalize("NFKC", text)  # Chrome sets "fi" as one ligature character


@unittest.skipIf(PdfReader is None, "pypdf is not installed")
class SamplePdfs(unittest.TestCase):
    def test_every_document_is_a_one_page_pdf_with_the_demo_notice(self):
        for name in sampledocs.DOCS:
            data = (SAMPLES / f"{name}.pdf").read_bytes()
            self.assertTrue(data.startswith(b"%PDF-"), name)
            self.assertLess(len(data), documents.MAX_BYTES, name)
            self.assertEqual(len(PdfReader(SAMPLES / f"{name}.pdf").pages), 1, name)
            self.assertIn("fictional", text_of(name), name)

    def test_the_files_we_send_have_the_names_erpnext_looks_up(self):
        for doc in ("w9", "insurance_certificate"):
            self.assertTrue((SAMPLES / documents.DOCUMENTS[doc]["file_name"]).exists(), doc)

    def test_remittance_totals_match_the_bank_feed_line_they_describe(self):
        bank = {r["id"]: float(r["amount"]) for r in csv.DictReader((ROOT / "data" / "bank_feed.csv").open())}
        expected = {"atlas-remittance-demo": "BT-007", "harbor-remittance-demo": "BT-003", "northwind-remittance-demo": "BT-004"}
        for name, txn in expected.items():
            total = re.search(r"Total\s+paid\s+\(USD\)\s+([\d,]+\.\d\d)", text_of(name))
            self.assertIsNotNone(total, name)
            self.assertEqual(float(total.group(1).replace(",", "")), bank[txn], name)

    def test_remittance_lines_can_be_read_as_text_rows(self):
        self.assertIn("INV-1051 2026-11-12 AP-318 6,200.00 - 6,200.00", text_of("atlas-remittance-demo"))
        self.assertIn("INV-1052 2026-11-15 AP-321 1,850.00 - 1,850.00", text_of("atlas-remittance-demo"))
        self.assertIn("INV-1046 2026-11-15 HFL-2291 14,250.00 150.00 14,100.00", text_of("harbor-remittance-demo"))


class InvoiceFormat(unittest.TestCase):
    def test_company_details_are_filled_in(self):
        html = documents.invoice_format_html()
        self.assertNotIn("@@", html)
        self.assertIn(documents.COMPANY_PROFILE["name"], html)
        self.assertIn(documents.COMPANY_PROFILE["email"], html)

    def test_every_customer_with_an_invoice_has_an_address(self):
        invoices = json.loads((ROOT / "data" / "invoices.json").read_text(encoding="utf-8"))
        rows = invoices if isinstance(invoices, list) else next(v for v in invoices.values() if isinstance(v, list))
        customers = {r["customer"] for r in rows if isinstance(r, dict) and "customer" in r}
        self.assertTrue(customers)
        self.assertLessEqual(customers, set(documents.CUSTOMER_ADDRESSES))


if __name__ == "__main__":
    unittest.main()

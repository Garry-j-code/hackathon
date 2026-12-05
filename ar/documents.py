"""Documents the AR desk can send customers: a fixed list, always fetched from ERPNext at send time.

  w9                     our W-9, a private file attached to the Company in ERPNext
  insurance_certificate  our certificate of insurance, a private file attached to the Company
  invoice_copy           a PDF of one Sales Invoice, printed by ERPNext at send time

Only the tool server (send_document) and a person's approval on the human queue call fetch(); the
policy decides who may receive what (ar.policy, send_document). The demo files are made-up samples,
marked as demo copies on every page.

  python -m ar.documents seed     upload the demo W-9 and insurance certificate to the Company (once)
  python -m ar.documents check    fetch each document and print its size
"""

import argparse

from .erp import Erp, ErpError
from .erp_setup import COMPANY

MAX_BYTES = 5 * 1024 * 1024
DOCUMENTS = {
    "w9": {"title": "W-9", "file_name": "northstar-w9-demo.pdf"},
    "insurance_certificate": {"title": "Insurance certificate", "file_name": "northstar-insurance-certificate-demo.pdf"},
    "invoice_copy": {"title": "Invoice copy", "file_name": None},
}
COMPANY_NAME = COMPANY["company_name"]


class DocumentError(Exception):
    pass


def title(document: str) -> str:
    return DOCUMENTS[document]["title"]


def _check_pdf(data: bytes, what: str) -> bytes:
    if not data.startswith(b"%PDF-"):
        raise DocumentError(f"{what} from ERPNext is not a PDF")
    if len(data) > MAX_BYTES:
        raise DocumentError(f"{what} is {len(data) // 1024} KB, over the {MAX_BYTES // 1024} KB limit")
    return data


def fetch(erp: Erp, document: str, invoice: str | None = None) -> tuple[str, bytes]:
    """(file name, PDF bytes) for a document, straight from ERPNext."""
    if document not in DOCUMENTS:
        raise DocumentError(f"unknown document {document!r}; one of {sorted(DOCUMENTS)}")
    try:
        if document == "invoice_copy":
            if not invoice:
                raise DocumentError("invoice_copy needs an invoice")
            data, _ = erp.download("/api/method/frappe.utils.print_format.download_pdf",
                                   {"doctype": "Sales Invoice", "name": invoice, "format": "Standard", "no_letterhead": 1,
                                    # v16's default (Chromium) does not start in the frappe_docker image; wkhtmltopdf
                                    # needs the site's host_name set (README: documents).
                                    "pdf_generator": "wkhtmltopdf"})
            return f"{invoice}.pdf", _check_pdf(data, f"{invoice} PDF")
        name = DOCUMENTS[document]["file_name"]
        rows = erp.list("File", [["attached_to_doctype", "=", "Company"], ["attached_to_name", "=", COMPANY_NAME], ["file_name", "=", name]],
                        ["file_url"], limit=1)
        if not rows:
            raise DocumentError(f"{title(document)} is not on file in ERPNext (run: python -m ar.documents seed)")
        data, _ = erp.download(rows[0]["file_url"])
        return name, _check_pdf(data, title(document))
    except ErpError as exc:
        raise DocumentError(f"could not fetch {title(document)} from ERPNext: {exc}") from None


# --- demo files -------------------------------------------------------------------------------------

def make_pdf(lines: list[str]) -> bytes:
    """A one-page PDF with plain text lines (Helvetica), built by hand so no library is needed."""
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    text = ["BT", "/F1 12 Tf", "16 TL", "72 740 Td"]
    for i, line in enumerate(lines):
        text.append(("/F1 16 Tf " if i == 0 else "/F1 12 Tf ") + f"({esc(line)}) Tj T*")
    text.append("ET")
    stream = "\n".join(text).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for n, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


DEMO_NOTICE = "DEMO COPY - sample data for a hackathon demo, not a real document."
DEMO_FILES = {
    "w9": [
        "Form W-9 (sample)", DEMO_NOTICE, "",
        f"Name: {COMPANY_NAME}", "Business type: C Corporation", "Address: 100 Example Street, New York, NY 10001",
        "Taxpayer identification number: 00-0000000 (placeholder)", "", "Signed: A. Example, Controller", "Date: 2026-01-15",
    ],
    "insurance_certificate": [
        "Certificate of Liability Insurance (sample)", DEMO_NOTICE, "",
        f"Insured: {COMPANY_NAME}", "Insurer: Example Mutual Insurance (fictional)", "Policy number: DEMO-0000-0000",
        "General liability: 1,000,000 per occurrence", "Policy period: 2026-01-01 to 2026-12-31",
        "Certificate holder: on request",
    ],
}


def seed() -> None:
    erp = Erp(admin=True)
    for doc, lines in DEMO_FILES.items():
        name = DOCUMENTS[doc]["file_name"]
        found = erp.list("File", [["attached_to_doctype", "=", "Company"], ["attached_to_name", "=", COMPANY_NAME], ["file_name", "=", name]], ["name"])
        if found:
            print(f"{title(doc)}: already on file ({found[0]['name']})")
            continue
        rec = erp.upload_file(name, make_pdf(lines), "Company", COMPANY_NAME, private=True)
        print(f"{title(doc)}: uploaded as {rec.get('name')} ({rec.get('file_url')})")


def check(invoice: str | None) -> None:
    erp = Erp()
    for doc in DOCUMENTS:
        if doc == "invoice_copy" and not invoice:
            continue
        name, data = fetch(erp, doc, invoice)
        print(f"{title(doc)}: {name}, {len(data) // 1024 or 1} KB")


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m ar.documents")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed")
    c = sub.add_parser("check")
    c.add_argument("--invoice", default="INV-1042")
    args = p.parse_args()
    seed() if args.cmd == "seed" else check(args.invoice)


if __name__ == "__main__":
    main()

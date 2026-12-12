"""Documents the AR desk can send customers: a fixed list, always fetched from ERPNext at send time.

  w9                     our W-9, a private file attached to the Company in ERPNext
  insurance_certificate  our certificate of insurance, a private file attached to the Company
  invoice_copy           a PDF of one Sales Invoice, printed by ERPNext at send time

Only the tool server (send_document) and a person's approval on the human queue call fetch(); the
policy decides who may receive what (ar.policy, send_document). The demo files are made-up samples,
marked as demo copies on every page.

  python -m ar.documents seed             upload the demo W-9 and insurance certificate to the Company, add the
                                          invoice print format and the demo customer addresses (safe to repeat)
  python -m ar.documents seed --replace   also replace a W-9 / certificate already on file with the current PDFs
  python -m ar.documents check            fetch each document and print its size

The PDFs come from data/samples/ (made by ar.sampledocs). The invoice copy is ERPNext's own print of the invoice
in the "Northstar Invoice" print format defined below, so it always shows the invoice as it is now.
"""

import argparse
from pathlib import Path

from .erp import Erp, ErpError
from .erp_setup import COMPANY

MAX_BYTES = 5 * 1024 * 1024
DOCUMENTS = {
    "w9": {"title": "W-9", "file_name": "northstar-w9-demo.pdf"},
    "insurance_certificate": {"title": "Insurance certificate", "file_name": "northstar-insurance-certificate-demo.pdf"},
    "invoice_copy": {"title": "Invoice copy", "file_name": None},
}
COMPANY_NAME = COMPANY["company_name"]
SAMPLES = Path(__file__).resolve().parent.parent / "data" / "samples"
PRINT_FORMAT = "Northstar Invoice"
# Demo letterhead for our own documents (fictional; .example and 555-01xx numbers are reserved for fiction).
COMPANY_PROFILE = {"name": COMPANY_NAME, "address": ["100 Example Street", "New York, NY 10001"], "phone": "+1 (212) 555-0142",
                   "email": "ar@northstar-supply.example", "web": "northstar-supply.example", "ein": "12-3456789"}
# Demo billing addresses for the customers (fictional streets). Used on the invoice copy and on the sample
# remittance advices (ar.sampledocs), so a customer's letterhead and our invoice agree.
CUSTOMER_ADDRESSES = {
    "Atlas Packaging": ("2200 Harbor Industrial Parkway", "Newark", "NJ", "07105"),
    "Cedar Point Foods": ("410 Orchard Lane", "Columbus", "OH", "43215"),
    "Harbor Freight Logistics": ("77 Pier Road", "Baltimore", "MD", "21224"),
    "Northwind Labs": ("1500 Research Drive", "Cambridge", "MA", "02142"),
    "Summit Chemical": ("900 Refinery Way", "Houston", "TX", "77002"),
}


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
                                   {"doctype": "Sales Invoice", "name": invoice, "format": PRINT_FORMAT, "no_letterhead": 1,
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


# --- demo files, print format, addresses -----------------------------------------------------------

INVOICE_FORMAT = """
{%- set links = frappe.get_all("Dynamic Link", filters={"link_doctype": "Customer", "link_name": doc.customer, "parenttype": "Address"}, fields=["parent"], limit=1) -%}
{%- set addr = frappe.get_doc("Address", links[0].parent) if links else None -%}
{%- set paid = doc.grand_total - doc.outstanding_amount -%}
{%- set terms_days = frappe.utils.date_diff(doc.due_date, doc.posting_date) -%}
<style>
.nv { font-family: Helvetica, Arial, sans-serif; color: #1c1f24; font-size: 11px; line-height: 1.45; }
.nv table { width: 100%; border-collapse: collapse; }
.nv td, .nv th { vertical-align: top; }
.nv .navy { color: #1f4e79; }
.nv .lbl { font-size: 9px; font-weight: bold; letter-spacing: 1px; color: #6b727d; text-transform: uppercase; padding-bottom: 3px; }
.nv .items th { background: #1f4e79; color: #fff; font-size: 9px; letter-spacing: 1px; text-transform: uppercase; padding: 8px 10px; text-align: left; }
.nv .items td { padding: 11px 10px; border-bottom: 1px solid #e3e6ea; }
.nv .r { text-align: right; }
.nv .tot td { padding: 5px 10px; }
.nv .due td { border-top: 2px solid #1f4e79; padding: 9px 10px; font-size: 15px; font-weight: bold; }
.nv .box { background: #f4f6f8; border-left: 4px solid #1f4e79; padding: 10px 14px; }
.nv .stamp { display: inline-block; border: 3px solid #2e7d32; color: #2e7d32; font-weight: bold; font-size: 18px; letter-spacing: 3px; padding: 2px 14px; }
</style>
<div class="nv">
<table><tr>
  <td style="width:58%"><div class="navy" style="font-size:24px;font-weight:bold;">@@NAME@@</div>
    <div style="color:#4a505a;margin-top:4px;">@@ADDRESS1@@<br>@@ADDRESS2@@<br>@@PHONE@@ &middot; @@EMAIL@@</div></td>
  <td class="r"><div style="font-size:26px;font-weight:bold;letter-spacing:4px;">INVOICE</div>
    <div style="margin-top:6px;font-size:13px;">No. <b>{{ doc.name }}</b></div>
    {% if doc.outstanding_amount == 0 %}<div style="margin-top:10px;"><span class="stamp">PAID</span></div>{% endif %}</td>
</tr></table>

<table style="margin-top:26px;"><tr>
  <td style="width:34%"><div class="lbl">Bill to</div><b style="font-size:13px;">{{ doc.customer_name }}</b>
    {% if addr %}<br>{{ addr.address_line1 }}<br>{{ addr.city }}, {{ addr.state }} {{ addr.pincode }}{% endif %}<br>Accounts Payable</td>
  <td style="width:33%"><div class="lbl">Invoice date</div>{{ frappe.utils.formatdate(doc.posting_date, "MMMM d, yyyy") }}
    <div class="lbl" style="margin-top:8px;">Payment terms</div>Net {{ terms_days }} days</td>
  <td><div class="lbl">Due date</div><b>{{ frappe.utils.formatdate(doc.due_date, "MMMM d, yyyy") }}</b>
    <div class="lbl" style="margin-top:8px;">Your purchase order</div>{{ doc.po_no or "-" }}</td>
</tr></table>

<table class="items" style="margin-top:26px;">
  <tr><th style="width:6%">#</th><th>Description</th><th class="r" style="width:9%">Qty</th><th class="r" style="width:16%">Unit price</th><th class="r" style="width:16%">Amount</th></tr>
  {% for item in doc.items %}
  <tr><td>{{ loop.index }}</td>
      <td><b>{{ item.item_name }}</b>{% if doc.po_no %}<br><span style="color:#6b727d;">Supplied against purchase order {{ doc.po_no }}</span>{% endif %}</td>
      <td class="r">{{ "{:,.0f}".format(item.qty) }}</td>
      <td class="r">{{ "{:,.2f}".format(item.rate) }}</td>
      <td class="r">{{ "{:,.2f}".format(item.amount) }}</td></tr>
  {% endfor %}
</table>

<table style="margin-top:14px;"><tr><td style="width:48%"></td><td>
  <table class="tot">
    <tr><td>Subtotal</td><td class="r">{{ "{:,.2f}".format(doc.total) }}</td></tr>
    {% if doc.total_taxes_and_charges %}<tr><td>Tax</td><td class="r">{{ "{:,.2f}".format(doc.total_taxes_and_charges) }}</td></tr>{% endif %}
    <tr><td><b>Invoice total ({{ doc.currency }})</b></td><td class="r"><b>{{ "{:,.2f}".format(doc.grand_total) }}</b></td></tr>
    {% if paid > 0 %}<tr><td>Paid to date</td><td class="r">-{{ "{:,.2f}".format(paid) }}</td></tr>{% endif %}
  </table>
  <table class="due"><tr><td>Balance due</td><td class="r">{{ doc.currency }} {{ "{:,.2f}".format(doc.outstanding_amount) }}</td></tr></table>
</td></tr></table>

<div class="box" style="margin-top:34px;"><b>Payment instructions.</b> Pay by wire or ACH to the account on file for @@NAME@@, quoting the invoice number.
  Our bank details are given when your account is set up and are never changed by email: if you receive such a request, please call @@PHONE@@ before acting on it.</div>
<div style="margin-top:22px;color:#6b727d;font-size:10px;">Thank you for your business. Questions about this invoice? Contact @@EMAIL@@, quoting {{ doc.name }}.</div>
<div style="margin-top:26px;border-top:1px solid #d5d8de;padding-top:6px;color:#8a909a;font-size:9px;">@@NOTICE@@</div>
</div>
"""


def invoice_format_html() -> str:
    p = COMPANY_PROFILE
    html = INVOICE_FORMAT
    for token, value in {"@@NAME@@": p["name"], "@@ADDRESS1@@": p["address"][0], "@@ADDRESS2@@": p["address"][1], "@@PHONE@@": p["phone"],
                         "@@EMAIL@@": p["email"],
                         "@@NOTICE@@": "Sample document for demonstration only. Northstar Supply Co. and its customers are fictional."}.items():
        html = html.replace(token, value)
    return html


def seed_print_format(erp: Erp) -> str:
    fields = {"html": invoice_format_html(), "print_format_type": "Jinja", "custom_format": 1, "standard": "No", "disabled": 0}
    if erp.exists("Print Format", PRINT_FORMAT):
        erp.update("Print Format", PRINT_FORMAT, fields)
        return "updated"
    erp.insert({"doctype": "Print Format", "name": PRINT_FORMAT, "doc_type": "Sales Invoice", **fields})
    return "created"


def seed_addresses(erp: Erp) -> int:
    added = 0
    for customer, (street, city, state, zip_code) in CUSTOMER_ADDRESSES.items():
        if not erp.exists("Customer", customer):
            continue
        linked = erp.list("Dynamic Link", [["link_doctype", "=", "Customer"], ["link_name", "=", customer], ["parenttype", "=", "Address"]], ["parent"], limit=1)
        if linked:
            continue
        erp.insert({"doctype": "Address", "address_title": customer, "address_type": "Billing", "address_line1": street, "city": city,
                    "state": state, "pincode": zip_code, "country": "United States", "links": [{"link_doctype": "Customer", "link_name": customer}]})
        added += 1
    return added


def seed(replace: bool = False) -> None:
    erp = Erp(admin=True)
    for doc in ("w9", "insurance_certificate"):
        name = DOCUMENTS[doc]["file_name"]
        source = SAMPLES / name
        if not source.exists():
            raise DocumentError(f"{source} is missing (build it with: python -m ar.sampledocs build)")
        found = erp.list("File", [["attached_to_doctype", "=", "Company"], ["attached_to_name", "=", COMPANY_NAME], ["file_name", "=", name]], ["name"])
        if found and not replace:
            print(f"{title(doc)}: already on file ({found[0]['name']}); use --replace to upload the current PDF")
            continue
        for old in found:
            erp.delete("File", old["name"])
        rec = erp.upload_file(name, source.read_bytes(), "Company", COMPANY_NAME, private=True)
        print(f"{title(doc)}: {'replaced' if found else 'uploaded'} as {rec.get('name')} ({rec.get('file_url')})")
    print(f"Invoice print format {PRINT_FORMAT!r}: {seed_print_format(erp)}")
    print(f"Customer addresses: {seed_addresses(erp)} added")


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
    seed_cmd = sub.add_parser("seed")
    seed_cmd.add_argument("--replace", action="store_true", help="replace a W-9 / certificate already on file")
    c = sub.add_parser("check")
    c.add_argument("--invoice", default="INV-1042")
    args = p.parse_args()
    seed(args.replace) if args.cmd == "seed" else check(args.invoice)


if __name__ == "__main__":
    main()

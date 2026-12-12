"""The demo documents, made to look like the real thing: our W-9 and insurance certificate (what we send customers)
and a customer's remittance advice (what customers send us).

  python -m ar.sampledocs build [name ...]    render the PDFs into data/samples/ (needs Google Chrome or Chromium)

The PDFs are committed, so the demo does not need Chrome: only run this after changing the layout or the figures
below. Every document carries a small notice that it is sample data for a fictional company. The figures on the
remittance advices are the ones in the demo invoices and bank feed (data/bank_feed.csv, ar.seed), so the agents'
checks against ERPNext and the bank feed line up with what the document says.
"""

import html
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .documents import COMPANY_PROFILE as CO, CUSTOMER_ADDRESSES

SAMPLES = Path(__file__).resolve().parent.parent / "data" / "samples"
BROWSERS = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome", "chromium", "chromium-browser", "chrome"]
NOTICE = "Sample document for demonstration only. Northstar Supply Co. and its customers are fictional."
e = html.escape

BASE_CSS = """
@page { size: Letter; margin: 0; }
* { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; color: #1c1f24; font-size: 10.5pt; line-height: 1.35; }
.page { width: 8.5in; height: 11in; padding: 0.55in 0.6in 0.5in; position: relative; overflow: hidden; }
.notice { position: absolute; left: 0.6in; right: 0.6in; bottom: 0.32in; border-top: 1px solid #d5d8de; padding-top: 6px; font-size: 7.5pt; color: #7a808a; display: flex; justify-content: space-between; }
table { border-collapse: collapse; width: 100%; }
"""


# --- W-9 -------------------------------------------------------------------------------------------

def w9() -> str:
    def box(on=False): return f'<span class="cb">{"X" if on else "&nbsp;"}</span>'
    def digits(s): return "".join(f'<span class="d">{c}</span>' if c != "-" else '<span class="dash">-</span>' for c in s)
    ein, blank_ssn = CO["ein"], "---------"
    return f"""<html><head><meta charset="utf-8"><style>{BASE_CSS}
.page {{ font-family: Arial, Helvetica, sans-serif; font-size: 9pt; color: #000; }}
.top {{ display: flex; border: 2px solid #000; border-bottom: 0; }}
.top > div {{ padding: 6px 8px; }}
.form-id {{ width: 1.55in; border-right: 2px solid #000; font-size: 8pt; }}
.form-id b {{ display: block; font-size: 20pt; line-height: 1.1; }}
.title {{ flex: 1; text-align: center; border-right: 2px solid #000; }}
.title h1 {{ margin: 2px 0 2px; font-size: 14pt; }}
.give {{ width: 1.7in; font-size: 8pt; }}
.sec {{ border: 2px solid #000; border-bottom: 0; }}
.sec.closed {{ border-bottom: 2px solid #000; }}
.line {{ border-bottom: 1px solid #000; padding: 4px 8px 6px; min-height: 0.46in; }}
.line:last-child {{ border-bottom: 0; }}
.lab {{ font-size: 7.5pt; color: #222; }}
.val {{ font-size: 11pt; font-family: "Courier New", monospace; margin-top: 2px; letter-spacing: 0.02em; }}
.row {{ display: flex; }}
.row > div {{ border-right: 1px solid #000; padding: 4px 8px 6px; }}
.row > div:last-child {{ border-right: 0; }}
.cb {{ display: inline-block; width: 11px; height: 11px; border: 1px solid #000; text-align: center; font-size: 9px; line-height: 10px; font-weight: bold; vertical-align: -1px; margin-right: 4px; }}
.cls span {{ margin-right: 14px; white-space: nowrap; }}
.part {{ display: flex; border: 2px solid #000; border-bottom: 0; }}
.part .tag {{ background: #000; color: #fff; font-weight: bold; padding: 6px 10px; width: 0.85in; font-size: 10pt; }}
.part .body {{ flex: 1; padding: 6px 10px; }}
.d {{ display: inline-block; width: 19px; height: 23px; border: 1px solid #000; text-align: center; font-family: "Courier New", monospace; font-size: 12pt; line-height: 21px; margin-right: 2px; }}
.dash {{ display: inline-block; width: 12px; text-align: center; font-size: 12pt; }}
.sig {{ font-family: "Snell Roundhand", "Apple Chancery", "Zapfino", cursive; font-size: 24pt; line-height: 1; color: #11246b; }}
ol.cert {{ margin: 4px 0 0 18px; padding: 0; font-size: 8.5pt; }}
ol.cert li {{ margin-bottom: 2px; }}
</style></head><body><div class="page">
<div class="top">
  <div class="form-id"><b>W-9</b>(Rev. March 2024)<br>Department of the Treasury<br>Internal Revenue Service</div>
  <div class="title"><h1>Request for Taxpayer<br>Identification Number and Certification</h1>Go to www.irs.gov/FormW9 for instructions and the latest information.</div>
  <div class="give"><b>Give form to the requester.</b> Do not send to the IRS.</div>
</div>
<div class="sec closed">
  <div class="line"><div class="lab">1&nbsp; Name of entity/individual. An entry is required. (For a sole proprietor or disregarded entity, enter the owner's name on line 1.)</div><div class="val">{e(CO["name"])}</div></div>
  <div class="line"><div class="lab">2&nbsp; Business name/disregarded entity name, if different from above.</div><div class="val">&nbsp;</div></div>
  <div class="row">
    <div style="flex:1.9"><div class="lab">3a&nbsp; Check the appropriate box for federal tax classification of the entity/individual named on line 1. Check only one of the following seven boxes.</div>
      <div class="cls" style="margin-top:6px">
        <span>{box()} Individual/sole proprietor</span><span>{box(True)} C corporation</span><span>{box()} S corporation</span><span>{box()} Partnership</span><span>{box()} Trust/estate</span>
        <div style="margin-top:6px">{box()} Limited liability company. Enter the tax classification (C = C corporation, S = S corporation, P = Partnership) ______</div>
        <div style="margin-top:6px">{box()} Other (see instructions) ______</div>
      </div></div>
    <div style="flex:1"><div class="lab">4&nbsp; Exemptions (codes apply only to certain entities, not individuals)</div>
      <div class="lab" style="margin-top:8px">Exempt payee code (if any) <span style="font-family:monospace">&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;</span></div>
      <div class="lab" style="margin-top:8px">Exemption from FATCA reporting code (if any) <span style="font-family:monospace">&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;</span></div></div>
  </div>
  <div class="row" style="border-top:1px solid #000">
    <div style="flex:1.9"><div class="lab">5&nbsp; Address (number, street, and apt. or suite no.)</div><div class="val">{e(CO["address"][0])}</div>
      <div class="lab" style="margin-top:8px">6&nbsp; City, state, and ZIP code</div><div class="val">{e(CO["address"][1])}</div></div>
    <div style="flex:1"><div class="lab">Requester's name and address (optional)</div></div>
  </div>
  <div class="line" style="border-top:1px solid #000; border-bottom:0"><div class="lab">7&nbsp; List account number(s) here (optional)</div><div class="val">&nbsp;</div></div>
</div>
<div class="part" style="margin-top:10px"><div class="tag">Part I</div><div class="body">
  <b>Taxpayer Identification Number (TIN)</b><br>Enter your TIN in the appropriate box. The TIN provided must match the name given on line 1 to avoid backup withholding. For individuals, this is generally your social security number (SSN). For other entities, it is your employer identification number (EIN).
  <div style="display:flex; gap:40px; margin-top:8px">
    <div><div class="lab" style="margin-bottom:3px">Social security number</div>{digits("---------".replace("-", " ")[:3])}<span class="dash">-</span>{digits("  ")}<span class="dash">-</span>{digits("    ")}</div>
    <div><div class="lab" style="margin-bottom:3px">or</div></div>
    <div><div class="lab" style="margin-bottom:3px">Employer identification number</div>{digits(ein)}</div>
  </div></div></div>
<div class="part" style="border-bottom:2px solid #000"><div class="tag">Part II</div><div class="body">
  <b>Certification</b><br>Under penalties of perjury, I certify that:
  <ol class="cert">
    <li>The number shown on this form is my correct taxpayer identification number (or I am waiting for a number to be issued to me); and</li>
    <li>I am not subject to backup withholding because (a) I am exempt from backup withholding, or (b) I have not been notified by the Internal Revenue Service (IRS) that I am subject to backup withholding as a result of a failure to report all interest or dividends, or (c) the IRS has notified me that I am no longer subject to backup withholding; and</li>
    <li>I am a U.S. citizen or other U.S. person (defined below); and</li>
    <li>The FATCA code(s) entered on this form (if any) indicating that I am exempt from FATCA reporting is correct.</li>
  </ol></div></div>
<div class="sec" style="margin-top:10px; border-bottom:2px solid #000">
  <div class="row"><div style="width:0.9in; background:#000; color:#fff; font-weight:bold; font-size:10pt">Sign<br>Here</div>
    <div style="flex:2.4"><div class="lab">Signature of U.S. person</div><div class="sig">A. Example</div></div>
    <div style="flex:1"><div class="lab">Date</div><div class="val" style="margin-top:12px">01/15/2026</div></div></div>
  <div class="line" style="border-top:1px solid #000; border-bottom:0; min-height:0"><div class="lab">Printed name and title</div><div class="val" style="font-size:10pt">A. Example, Controller</div></div>
</div>
<div style="margin-top:8px; font-size:8pt; color:#333">Cat. No. 10231X&nbsp;&nbsp;&nbsp;&nbsp;Form <b>W-9</b> (Rev. 3-2024)</div>
<div class="notice"><span>{e(NOTICE)}</span><span>Form W-9</span></div>
</div></body></html>"""


# --- certificate of insurance ----------------------------------------------------------------------

def coi() -> str:
    cover = [
        ("A", "COMMERCIAL GENERAL LIABILITY", "Claims-made &#9744; &nbsp;Occurrence &#9746;", "GL-NSC-4471902", "07/01/2026", "07/01/2027",
         "Each occurrence $1,000,000<br>Damage to rented premises $100,000<br>Medical expense (any one person) $5,000<br>Personal &amp; adv. injury $1,000,000<br>General aggregate $2,000,000<br>Products - comp/op aggregate $2,000,000"),
        ("A", "AUTOMOBILE LIABILITY", "Any auto &#9746;", "CA-NSC-2208315", "07/01/2026", "07/01/2027", "Combined single limit (each accident) $1,000,000"),
        ("B", "UMBRELLA LIABILITY", "Occurrence &#9746;", "UMB-NSC-9035518", "07/01/2026", "07/01/2027", "Each occurrence $5,000,000<br>Aggregate $5,000,000"),
        ("C", "WORKERS COMPENSATION AND EMPLOYERS' LIABILITY", "Statutory limits &#9746;", "WC-NSC-6612047", "07/01/2026", "07/01/2027",
         "E.L. each accident $1,000,000<br>E.L. disease - each employee $1,000,000<br>E.L. disease - policy limit $1,000,000"),
    ]
    rows = "".join(f"<tr><td class='c'>{a}</td><td><b>{b}</b><br><span class='s'>{c}</span></td><td>{d}</td><td class='c'>{f}</td><td class='c'>{g}</td><td class='lim'>{h}</td></tr>"
                   for a, b, c, d, f, g, h in cover)
    return f"""<html><head><meta charset="utf-8"><style>{BASE_CSS}
.page {{ font-size: 8.5pt; }}
h1 {{ margin: 0; font-size: 17pt; letter-spacing: 0.02em; }}
.head {{ display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 3px solid #1f4e79; padding-bottom: 8px; }}
.head .date {{ font-size: 9pt; text-align: right; }}
.fine {{ font-size: 7.3pt; color: #333; margin: 8px 0; line-height: 1.3; }}
.grid {{ display: flex; gap: 0; border: 1px solid #333; margin-top: 8px; }}
.grid > div {{ flex: 1; padding: 6px 8px; border-right: 1px solid #333; }}
.grid > div:last-child {{ border-right: 0; }}
.lbl {{ font-size: 7pt; font-weight: bold; color: #444; letter-spacing: 0.04em; text-transform: uppercase; }}
.val {{ font-size: 9.5pt; margin-top: 2px; }}
table.cov {{ margin-top: 10px; border: 1px solid #333; }}
.cov th {{ background: #e6edf4; font-size: 7pt; text-transform: uppercase; letter-spacing: 0.04em; padding: 5px 6px; border: 1px solid #333; text-align: left; }}
.cov td {{ border: 1px solid #333; padding: 6px; vertical-align: top; font-size: 8pt; }}
.cov td.c {{ text-align: center; white-space: nowrap; }}
.cov td.lim {{ font-size: 7.6pt; line-height: 1.45; }}
.s {{ font-size: 7.5pt; color: #444; }}
.box {{ border: 1px solid #333; padding: 6px 8px; margin-top: 8px; }}
.sig {{ font-family: "Snell Roundhand", "Apple Chancery", cursive; font-size: 20pt; color: #11246b; line-height: 1; }}
</style></head><body><div class="page">
<div class="head"><div><h1>CERTIFICATE OF LIABILITY INSURANCE</h1></div><div class="date"><b>DATE (MM/DD/YYYY)</b><br>12/08/2026</div></div>
<div class="fine"><b>THIS CERTIFICATE IS ISSUED AS A MATTER OF INFORMATION ONLY AND CONFERS NO RIGHTS UPON THE CERTIFICATE HOLDER. THIS CERTIFICATE DOES NOT AFFIRMATIVELY OR NEGATIVELY AMEND, EXTEND OR ALTER THE COVERAGE AFFORDED BY THE POLICIES BELOW. THIS CERTIFICATE OF INSURANCE DOES NOT CONSTITUTE A CONTRACT BETWEEN THE ISSUING INSURER(S), AUTHORIZED REPRESENTATIVE OR PRODUCER, AND THE CERTIFICATE HOLDER.</b></div>
<div class="grid">
  <div><div class="lbl">Producer</div><div class="val"><b>Harlow &amp; Pike Insurance Brokers</b><br>45 Example Avenue, Suite 900<br>New York, NY 10005<br>Tel (212) 555-0177</div></div>
  <div><div class="lbl">Insured</div><div class="val"><b>{e(CO["name"])}</b><br>{e(CO["address"][0])}<br>{e(CO["address"][1])}</div></div>
</div>
<div class="grid" style="border-top:0">
  <div style="flex:1.2"><div class="lbl">Insurers affording coverage</div>
    <div class="val">Insurer A: <b>Example Mutual Insurance Company</b> &nbsp;<span class="s">NAIC # 00001</span><br>Insurer B: <b>Meridian Surplus Lines Ltd.</b> &nbsp;<span class="s">NAIC # 00002</span><br>Insurer C: <b>Example State Compensation Fund</b> &nbsp;<span class="s">NAIC # 00003</span></div></div>
  <div><div class="lbl">Certificate number</div><div class="val">NSC-2026-0412</div><div class="lbl" style="margin-top:6px">Revision number</div><div class="val">1</div></div>
</div>
<div class="fine" style="margin-top:10px">THIS IS TO CERTIFY THAT THE POLICIES OF INSURANCE LISTED BELOW HAVE BEEN ISSUED TO THE INSURED NAMED ABOVE FOR THE POLICY PERIOD INDICATED. NOTWITHSTANDING ANY REQUIREMENT, TERM OR CONDITION OF ANY CONTRACT OR OTHER DOCUMENT WITH RESPECT TO WHICH THIS CERTIFICATE MAY BE ISSUED OR MAY PERTAIN, THE INSURANCE AFFORDED BY THE POLICIES DESCRIBED HEREIN IS SUBJECT TO ALL THE TERMS, EXCLUSIONS AND CONDITIONS OF SUCH POLICIES. LIMITS SHOWN MAY HAVE BEEN REDUCED BY PAID CLAIMS.</div>
<table class="cov"><tr><th>Ltr</th><th>Type of insurance</th><th>Policy number</th><th>Policy effective</th><th>Policy expires</th><th>Limits</th></tr>{rows}</table>
<div class="box"><div class="lbl">Description of operations / locations / vehicles</div><div class="val" style="font-size:8.5pt">Wholesale distribution of industrial supplies. Certificate issued for general information. Additional insured status, waiver of subrogation and primary/non-contributory wording apply only where required by written contract and as endorsed on the policies.</div></div>
<div class="grid" style="margin-top:8px">
  <div><div class="lbl">Certificate holder</div><div class="val"><b>Issued on request to the named holder</b><br>Customer accounts payable file</div></div>
  <div><div class="lbl">Cancellation</div><div class="val" style="font-size:8pt">SHOULD ANY OF THE ABOVE DESCRIBED POLICIES BE CANCELLED BEFORE THE EXPIRATION DATE THEREOF, NOTICE WILL BE DELIVERED IN ACCORDANCE WITH THE POLICY PROVISIONS.</div></div>
</div>
<div class="box" style="display:flex; justify-content:space-between; align-items:flex-end"><div><div class="lbl">Authorized representative</div><div class="sig">H. Pike</div></div><div class="s">Harlow &amp; Pike Insurance Brokers</div></div>
<div class="notice"><span>{e(NOTICE)}</span><span>Certificate of Liability Insurance</span></div>
</div></body></html>"""


# --- remittance advices ----------------------------------------------------------------------------

REMITTANCES = {
    "atlas-remittance-demo": {
        "payer": "Atlas Packaging LLC", "accent": "#0f5e58", "customer": "Atlas Packaging", "phone": "(973) 555-0128",
        "email": "payables@atlas-packaging.example", "advice": "RA-88412", "date": "December 4, 2026", "method": "Wire transfer", "reference": "88412",
        "bank": "First Example Bank, N.A.", "lines": [("INV-1051", "2026-11-12", "AP-318", 6200.00, 0.00), ("INV-1052", "2026-11-15", "AP-321", 1850.00, 0.00)],
        "remarks": "Payment covers the invoices listed above in full. Please apply this wire to the invoices as shown.",
    },
    "harbor-remittance-demo": {
        "payer": "Harbor Freight Logistics", "accent": "#7a3b0c", "customer": "Harbor Freight Logistics", "phone": "(410) 555-0163",
        "email": "ap@harborfreight.example", "advice": "HFL-PA-20261201", "date": "December 1, 2026", "method": "Wire transfer", "reference": "HFL-120126",
        "bank": "Chesapeake Example Trust", "lines": [("INV-1046", "2026-11-15", "HFL-2291", 14250.00, 150.00)],
        "remarks": "Deduction of 150.00: freight damage claim FD-2026-0417, per delivery receipt dated 2026-11-19. Credit note requested for the balance.",
    },
    "northwind-remittance-demo": {
        "payer": "Northwind Labs Inc.", "accent": "#1f3a7a", "customer": "Northwind Labs", "phone": "(617) 555-0191",
        "email": "accountspayable@northwind-labs.example", "advice": "NW-PMT-5527", "date": "December 2, 2026", "method": "Wire transfer", "reference": "NWL-5527",
        "bank": "Commonwealth Example Bank", "lines": [("INV-1047", "2026-11-05", "-", 8150.00, 28.55)],
        "remarks": "Deduction of 28.55: bank wire fee withheld by our bank. No purchase order was issued for this invoice.",
    },
}


def money(v: float) -> str:
    return f"{v:,.2f}"


def remittance(r: dict) -> str:
    street, city, state, zip_code = CUSTOMER_ADDRESSES[r["customer"]]
    r = {**r, "address": [street, f"{city}, {state} {zip_code}"]}
    paid_total = sum(amount - ded for _, _, _, amount, ded in r["lines"])
    gross = sum(amount for _, _, _, amount, _ in r["lines"])
    ded_total = sum(ded for *_, ded in r["lines"])
    rows = "".join(f"<tr><td><b>{e(i)}</b></td><td>{e(d)}</td><td>{e(po)}</td><td class='n'>{money(a)}</td><td class='n'>{money(ded) if ded else '-'}</td><td class='n'><b>{money(a - ded)}</b></td></tr>"
                   for i, d, po, a, ded in r["lines"])
    return f"""<html><head><meta charset="utf-8"><style>{BASE_CSS}
.bar {{ height: 8px; background: {r["accent"]}; position: absolute; left: 0; right: 0; top: 0; }}
.top {{ display: flex; justify-content: space-between; align-items: flex-start; margin-top: 8px; }}
.name {{ font-size: 20pt; font-weight: 700; color: {r["accent"]}; letter-spacing: -0.01em; }}
.addr {{ font-size: 9pt; color: #4a505a; margin-top: 4px; line-height: 1.45; }}
h1 {{ margin: 0; font-size: 15pt; letter-spacing: 0.14em; color: #1c1f24; text-align: right; }}
.meta {{ margin-top: 30px; display: flex; gap: 40px; }}
.meta .box {{ flex: 1; }}
.lbl {{ font-size: 7.5pt; font-weight: 700; letter-spacing: 0.08em; color: #6b727d; text-transform: uppercase; margin-bottom: 4px; }}
.kv {{ display: flex; justify-content: space-between; padding: 5px 0; border-bottom: 1px solid #e6e8ec; font-size: 10pt; }}
.kv span:first-child {{ color: #5b626d; }}
table.items {{ margin-top: 30px; }}
.items th {{ text-align: left; font-size: 8pt; letter-spacing: 0.06em; text-transform: uppercase; color: #fff; background: {r["accent"]}; padding: 8px 10px; }}
.items th.n, .items td.n {{ text-align: right; }}
.items td {{ padding: 10px; border-bottom: 1px solid #e6e8ec; font-size: 10pt; }}
.tot {{ margin-left: auto; width: 3.2in; margin-top: 14px; }}
.tot .kv {{ border-bottom: 0; padding: 4px 0; }}
.tot .grand {{ border-top: 2px solid {r["accent"]}; margin-top: 6px; padding-top: 8px; font-size: 13pt; font-weight: 700; }}
.rem {{ margin-top: 30px; background: #f4f6f8; border-left: 4px solid {r["accent"]}; padding: 12px 14px; font-size: 10pt; }}
.contact {{ margin-top: 24px; font-size: 9pt; color: #4a505a; }}
</style></head><body><div class="page"><div class="bar"></div>
<div class="top"><div><div class="name">{e(r["payer"])}</div><div class="addr">{e(r["address"][0])}<br>{e(r["address"][1])}<br>Accounts Payable &middot; {e(r["phone"])}<br>{e(r["email"])}</div></div>
  <div><h1>REMITTANCE ADVICE</h1><div class="addr" style="text-align:right">Advice no. <b>{e(r["advice"])}</b></div></div></div>
<div class="meta">
  <div class="box"><div class="lbl">Payee</div><div style="font-size:11pt"><b>{e(CO["name"])}</b><br>{e(CO["address"][0])}<br>{e(CO["address"][1])}<br>Accounts Receivable</div></div>
  <div class="box"><div class="lbl">Payment details</div>
    <div class="kv"><span>Payment date</span><b>{e(r["date"])}</b></div><div class="kv"><span>Method</span><span>{e(r["method"])}</span></div>
    <div class="kv"><span>Bank reference</span><b>{e(r["reference"])}</b></div><div class="kv"><span>Paid from</span><span>{e(r["bank"])}</span></div></div>
</div>
<table class="items"><tr><th>Invoice no.</th><th>Invoice date</th><th>Your PO</th><th class="n">Invoice amount</th><th class="n">Deductions</th><th class="n">Amount paid</th></tr>{rows}</table>
<div class="tot"><div class="kv"><span>Invoice total</span><span>{money(gross)}</span></div><div class="kv"><span>Deductions</span><span>{money(ded_total) if ded_total else "0.00"}</span></div>
  <div class="kv grand"><span>Total paid (USD)</span><span>{money(paid_total)}</span></div></div>
<div class="rem"><b>Remarks.</b> {e(r["remarks"])}</div>
<div class="contact">Questions about this payment? Contact {e(r["payer"])} Accounts Payable at {e(r["email"])}, quoting advice no. {e(r["advice"])}.</div>
<div class="notice"><span>{e(NOTICE)}</span><span>{e(r["advice"])}</span></div>
</div></body></html>"""


# --- build -----------------------------------------------------------------------------------------

DOCS = {"northstar-w9-demo": w9, "northstar-insurance-certificate-demo": coi,
        **{name: (lambda r=r: remittance(r)) for name, r in REMITTANCES.items()}}


def browser() -> str:
    found = next((b for b in BROWSERS if shutil.which(b) or Path(b).exists()), None)
    if not found:
        sys.exit("Google Chrome or Chromium is needed to build the PDFs (they are committed, so this is only for changing them).")
    return found


def render(name: str, out_dir: Path = SAMPLES) -> Path:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"{name}.html"
        src.write_text(DOCS[name](), encoding="utf-8")
        target = out_dir / f"{name}.pdf"
        subprocess.run([browser(), "--headless=new", "--disable-gpu", f"--user-data-dir={tmp}/profile", "--no-pdf-header-footer",
                        f"--print-to-pdf={target}", src.as_uri()], check=True, capture_output=True, timeout=90)
    return target


def main() -> None:
    names = [n for n in sys.argv[2:]] or list(DOCS)
    if len(sys.argv) < 2 or sys.argv[1] != "build" or any(n not in DOCS for n in names):
        sys.exit(f"usage: python -m ar.sampledocs build [{' | '.join(DOCS)}]")
    SAMPLES.mkdir(parents=True, exist_ok=True)
    for n in names:
        path = render(n)
        print(f"{path.name}: {path.stat().st_size // 1024 or 1} KB")


if __name__ == "__main__":
    main()

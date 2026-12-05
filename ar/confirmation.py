"""The payment confirmation email, built only from ERPNext and bank-feed values.

Nothing an agent wrote and nothing from the customer's email text goes into it. Code sends it, right after
a payment is posted in ERPNext (see ar.mcp_server.send_payment_confirmation); an agent never writes a
confirmation itself. The wording lives in ar/templates/: payment_confirmation.html and .txt, with
{{name}} placeholders, and payment_confirmation_row.html for each invoice row.
"""

import html
import re
from pathlib import Path

from . import mailbox
from .erp import Erp, ErpError

TEMPLATES = Path(__file__).resolve().parent / "templates"
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")
GREEN, AMBER = "#2e7d32", "#b26a00"  # a balance of 0.00 is green, anything still owed is amber


class ConfirmationError(Exception):
    pass


def money(value) -> str:
    return f"{float(value):,.2f}"


def _template(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


def render(template: str, values: dict, escape: bool = False, raw: tuple[str, ...] = ()) -> str:
    """Fill the {{name}} placeholders in one pass, so a value that itself contains {{x}} is never filled again.
    With escape=True every value is HTML-escaped, except the names in raw (already-built, already-escaped HTML)."""
    def fill(match: re.Match) -> str:
        name = match.group(1)
        if name not in values:
            raise ConfirmationError(f"the template needs a value for {{{{{name}}}}}")
        value = str(values[name])
        return value if (not escape or name in raw) else html.escape(value)
    return PLACEHOLDER.sub(fill, template)


def currency(erp: Erp) -> str:
    """The company's default currency in ERPNext, or USD if it cannot be read."""
    try:
        return str(erp.list("Company", fields=["name", "default_currency"], limit=1)[0].get("default_currency") or "USD")
    except (ErpError, OSError, IndexError, KeyError, TypeError):
        return "USD"


def build(erp: Erp, txn: dict, allocations: list[dict], payment_entry: str, record: dict) -> tuple[str, str, str]:
    """(subject, plain text, html) for the email that tells the customer a payment was applied.

    subject: the reply subject of the customer's email, so Gmail keeps the thread.
    txn: the bank-feed row (id, date, amount). allocations: [{invoice, amount}] as posted.
    Customer name, invoice totals and balances are read from ERPNext now, after the payment was posted."""
    if not allocations:
        raise ConfirmationError("there are no invoices to confirm")
    customer, total_applied = None, 0.0
    html_rows, text_rows = [], []
    row_template = _template("payment_confirmation_row.html")
    for a in allocations:
        inv = erp.invoice(a["invoice"])
        if inv is None:
            raise ConfirmationError(f"invoice {a['invoice']} was not found in ERPNext")
        customer = customer or inv["customer"]
        applied, balance = round(float(a["amount"]), 2), round(float(inv["outstanding"]), 2)
        total_applied += applied
        html_rows.append(render(row_template, {
            "invoice": inv["id"], "invoice_total": money(inv["amount"]), "applied": money(applied),
            "balance": money(balance), "balance_color": GREEN if balance == 0 else AMBER}, escape=True))
        text_rows.append(f"{inv['id']}   invoice total {money(inv['amount'])}   applied {money(applied)}   balance {money(balance)}")
    values = {"customer_name": customer, "amount": money(txn["amount"]), "currency": currency(erp), "received_date": txn["date"],
              "bank_reference": txn["id"], "payment_entry": payment_entry, "total_applied": money(total_applied)}
    text = render(_template("payment_confirmation.txt"), {**values, "text_rows": "\n".join(text_rows)})
    body = render(_template("payment_confirmation.html"), {**values, "rows": "".join(html_rows)}, escape=True, raw=("rows",))
    return mailbox.reply_subject(record), text, body

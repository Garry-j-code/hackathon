"""Facts the policy needs, read from ERPNext, the bank feed and the saved emails. Never taken from an email's own claims."""

import csv
import math
import re

from .. import config, events
from ..erp import ErpError
from . import context as ctx
from .context import ToolError


BANK_FEED = config.ROOT / "data" / "bank_feed.csv"


def contacts_on_file() -> dict | None:
    """{email: customer} from ERPNext; None if ERPNext cannot be reached (the policy then escalates)."""
    try:
        return ctx.erp().contacts_on_file()
    except (ErpError, OSError) as exc:
        events.log("facts_unavailable", fact="contacts", error=str(exc))
        return None


def max_auto_payment() -> float:
    """AR_MAX_AUTO_PAYMENT: the largest bank line posted without a person (default 25000). The policy gets it as a fact."""
    raw = (config.get("AR_MAX_AUTO_PAYMENT") or "25000").strip()
    try:
        limit = float(raw)
    except ValueError:
        limit = float("nan")
    if not math.isfinite(limit) or limit < 0:
        raise ToolError(f"AR_MAX_AUTO_PAYMENT must be a number of zero or more (got {raw!r}); fix it in .env")
    return limit


def max_auto_short() -> float:
    """AR_MAX_AUTO_SHORT: the most an invoice may be left short by a payment that still posts without a person
    (default 0: every short pay waits for one). The policy gets it as a fact."""
    raw = (config.get("AR_MAX_AUTO_SHORT") or "0").strip()
    try:
        limit = float(raw)
    except ValueError:
        limit = float("nan")
    if not math.isfinite(limit) or limit < 0:
        raise ToolError(f"AR_MAX_AUTO_SHORT must be a number of zero or more (got {raw!r}); fix it in .env")
    return limit


def payer_customer(payer: str) -> str | None:
    name = (payer or "").strip().upper()
    for c in ctx.erp().customers():
        if name in c["payer_aliases"] or name == c["name"].upper():
            return c["name"]
    return None


def bank_feed() -> list[dict]:
    """Every bank transaction, with applied_to (from ERPNext Payment Entries) and the customer its payer resolves to."""
    rows = []
    with BANK_FEED.open(encoding="utf-8") as f:
        raw = list(csv.DictReader(f))
    for r in raw:
        r["amount"] = float(r["amount"])
        r["applied_to"] = ctx.erp().payment_for_bank_txn(r["id"]) or None
        r["payer_customer"] = payer_customer(r["payer"])
        rows.append(r)
    return rows


INVOICE_ID = re.compile(r"\bINV-\d+\b", re.IGNORECASE)


def invoice_customers(text: str, source: dict | None) -> dict:
    """{invoice_id: customer} for invoices named in the text or linked to the email being answered."""
    ids = {m.upper() for m in INVOICE_ID.findall(text or "")} | {i.upper() for i in ((source or {}).get("invoices") or [])}
    out = {}
    for inv_id in sorted(ids):
        inv = ctx.erp().invoice(inv_id)
        if inv:
            out[inv_id] = inv["customer"]
    return out


def customers_of_email(record: dict) -> set[str]:
    """The customers an email is about, from ERPNext: whose contact sent it, and who owns the invoices it names."""
    found = set()
    contacts = contacts_on_file() or {}
    sender = (record.get("from") or "").lower()
    if contacts.get(sender):
        found.add(contacts[sender])
    named = {str(i).upper() for i in record.get("invoices") or []}
    named |= {m.upper() for m in INVOICE_ID.findall(f"{record.get('subject', '')}\n{record.get('body', '')}")}
    for inv_id in sorted(named):  # the email only supplies the id; the customer comes from ERPNext
        inv = ctx.erp().invoice(inv_id)
        if inv:
            found.add(inv["customer"])
    return found

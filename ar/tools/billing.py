"""Tools that look up invoices and bank lines, and apply a payment or update an invoice once the policy allows it."""

import json

from .. import closure, mailbox
from . import attachments, context as ctx, lookups, mail, recall
from .context import Escalated, ToolError


def t_lookup_invoice(args: dict) -> str:
    if args.get("invoice"):
        inv = ctx.erp().invoice(args["invoice"].strip().upper())
        if inv is None:
            raise ToolError(f"no invoice {args['invoice']!r}")
        return json.dumps(inv, indent=2)
    return json.dumps(ctx.erp().open_invoices(args.get("customer")), indent=2)


def t_search_bank_feed(args: dict) -> str:
    rows = lookups.bank_feed()
    if args.get("amount") is not None:
        target, tol = float(args["amount"]), float(args.get("tolerance") or 0.0)
        rows = [r for r in rows if abs(r["amount"] - target) <= tol + 0.005]
    if args.get("text"):
        needle = str(args["text"]).upper()
        rows = [r for r in rows if needle in r["payer"].upper() or needle in r["memo"].upper()]
    if args.get("customer"):
        rows = [r for r in rows if r["payer_customer"] == args["customer"]]
    if args.get("unused_only"):
        rows = [r for r in rows if not r["applied_to"]]
    return json.dumps(rows, indent=2)


def t_propose_payment(args: dict) -> str:
    allocations = [{"invoice": str(a.get("invoice", "")).strip().upper(), "amount": float(a.get("amount") or 0)}
                   for a in args.get("allocations") or []]
    action = {"type": "apply_payment", "bank_txn_id": args.get("bank_txn_id", ""), "allocations": allocations, "reason": args.get("reason", "")}
    if args.get("key"):
        action["key"] = str(args["key"])  # the email it answers, so a later approval can reply to it
    txn = next((r for r in lookups.bank_feed() if r["id"] == action["bank_txn_id"]), None)
    invoices = {}
    for a in allocations:
        inv = ctx.erp().invoice(a["invoice"])
        if inv:
            invoices[a["invoice"]] = {"customer": inv["customer"], "outstanding": inv["outstanding"], "status": inv["status"]}
    facts = {"bank_txn": txn and {**txn, "applied_to": ", ".join(txn["applied_to"]) if txn["applied_to"] else None},
             "invoices": invoices, "payer_customer": txn and txn["payer_customer"],
             "source_email": mailbox.load(args["key"]) if args.get("key") else None, "max_auto_payment": lookups.max_auto_payment(),
             "max_auto_short": lookups.max_auto_short()}
    try:
        ctx.decide(action, facts, note=str(args.get("reason", "")))
    except Escalated as esc:
        return str(esc)
    customer = next(iter({v["customer"] for v in invoices.values()}))
    pe = closure.post_payment(ctx.erp(), txn, customer, allocations)
    # The customer is told by code, from a fixed template, never by the agent. Neither step can undo the payment.
    told = (mail.send_payment_confirmation(action["key"], txn, allocations, pe) if action.get("key")
            else "confirmation not sent: the call named no customer email (key) to reply to")
    filed = attachments.file_email_attachments(action.get("key"), [a["invoice"] for a in allocations])
    learned = recall.remember_payment(txn, allocations, customer, action.get("key"), ctx.AGENT_ID)
    return (f"Payment {txn['id']} posted as {pe}: " + ", ".join(f"{a['invoice']} {a['amount']:.2f}" for a in allocations)
            + f". {told[0].upper() + told[1:]}" + (f". Remittance {filed}" if filed else "") + (f". Memory: {learned}" if learned else ""))


def t_update_invoice(args: dict) -> str:
    fields = {k: args[k] for k in ("blocker", "reminders_paused") if k in args}
    invoice = str(args.get("invoice", "")).strip().upper()
    action = {"type": "update_invoice", "invoice": invoice, "fields": fields}
    inv = ctx.erp().invoice(invoice)
    facts = {"invoices": {invoice: {"customer": inv["customer"], "outstanding": inv["outstanding"], "status": inv["status"]}} if inv else {},
             "source_email": mailbox.load(args["key"]) if args.get("key") else None}
    try:
        ctx.decide(action, facts)
    except Escalated as esc:
        return str(esc)
    closure.update_invoice(ctx.erp(), invoice, fields)
    return f"{invoice} updated: {fields}"

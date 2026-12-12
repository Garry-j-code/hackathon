"""Send one of our documents (W-9, insurance certificate, invoice copy) as a reply, after the policy allows it."""


from .. import documents, events, mailbox
from . import context as ctx, lookups
from .context import Escalated, ToolError


def document_facts(action: dict) -> dict:
    """What the policy needs to judge a send_document action, fetched fresh (also used on a person's approval)."""
    source = mailbox.load(action.get("reply_to_key") or "") if action.get("reply_to_key") else None
    text = f"{action.get('subject', '')}\n{action.get('body', '')}\n{action.get('invoice') or ''}"
    facts = {"contacts": lookups.contacts_on_file(), "source_email": source,
             "invoice_customers": lookups.invoice_customers(text, source), "document_invoice": None}
    if action.get("invoice"):
        inv = ctx.erp().invoice(action["invoice"])
        facts["document_invoice"] = {"id": inv["id"], "customer": inv["customer"]} if inv else None
    return facts


def send_document_now(action: dict) -> dict:
    """Fetch the document from ERPNext and send it as a reply. Only after the policy allowed it."""
    try:
        attachment = documents.fetch(ctx.erp(), action["document"], action.get("invoice"))
    except documents.DocumentError as exc:
        raise ToolError(str(exc)) from None
    sent = mailbox.send_email(action["to"], action["subject"], action["body"], action.get("reply_to_key"), attachment=attachment)
    events.log("document_sent", agent=ctx.AGENT_ID, key=action.get("reply_to_key"), document=action["document"],
               invoice=action.get("invoice"), to=sent["to"], file=attachment[0])
    return sent


def t_send_document(args: dict) -> str:
    key = str(args.get("key", "")).strip()
    source = mailbox.load(key)
    if source is None:
        raise ToolError(f"no saved email {key!r}")
    invoice = str(args.get("invoice") or "").strip().upper() or None
    action = {"type": "send_document", "document": args.get("document", ""), "invoice": invoice,
              "to": (args.get("to") or source["from"]).strip().lower(), "subject": "Re: " + (source.get("subject") or ""),
              "body": args.get("body", ""), "reply_to_key": key, "key": key, "reason": args.get("reason", "")}
    try:
        ctx.decide(action, document_facts(action), note=str(args.get("reason", "")))
    except Escalated as esc:
        return str(esc)
    sent = send_document_now(action)
    return f"Sent {documents.title(action['document'])} ({sent['attachment']}) to {sent['to']}: {sent['subject']}"

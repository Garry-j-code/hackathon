"""A person's decision on an item in the human queue, made from the dashboard.

Two kinds of item:
  - an action the policy escalated (apply_payment, send_email, send_document, update_invoice): approve carries it out
    through closure or the mailbox, after checking the policy again on fresh facts. A person's approval
    overrides "escalate" but never "block". An approved payment is followed by a confirmation email to
    the customer (itself policy-checked) and an updated invoice blocker.
  - an agent's own escalation (agent_escalation): approve marks it handled, reject dismisses it. Nothing
    is carried out; the note records what the person did.
Every decision is saved on the queue item in MongoDB and logged as a human_decision event.

An item can be decided once. decide() first claims it (open -> processing, in one atomic MongoDB step), so a
second click or a second person is refused while it is being carried out. If carrying it out fails, the item goes
back to open with the error in last_error, so a person can look again.

"Teach the agents": with a decision the person may add a lesson (customer, topic, one line). It is recorded in
memory as a person note (ar.memory.record), which outranks anything an agent or a single case taught.
"""

from datetime import datetime, timezone

from . import closure, confirmation, events, mailbox, memory, policy, store

EXECUTABLE = {"apply_payment", "send_email", "send_document", "update_invoice", "payment_confirmation"}


class DecisionError(Exception):
    pass


def _facts(action: dict) -> dict:
    """The same facts the tool server gathers for this action, fetched fresh."""
    from .tools import context as ctx, lookups, mail, send_document

    kind = action.get("type")
    if kind == "send_document":
        return send_document.document_facts(action)
    if kind == "payment_confirmation":
        return mail.confirmation_facts(action)
    if kind == "send_email":
        source = mailbox.load(action.get("reply_to_key") or "") if action.get("reply_to_key") else None
        return {"contacts": lookups.contacts_on_file(), "source_email": source,
                "invoice_customers": lookups.invoice_customers(f"{action.get('subject', '')}\n{action.get('body', '')}", source)}
    if kind == "apply_payment":
        txn = next((r for r in lookups.bank_feed() if r["id"] == action.get("bank_txn_id")), None)
        invoices = {}
        for a in action.get("allocations") or []:
            inv = ctx.erp().invoice(a["invoice"])
            if inv:
                invoices[a["invoice"]] = {"customer": inv["customer"], "outstanding": inv["outstanding"], "status": inv["status"]}
        try:
            limit, short = lookups.max_auto_payment(), lookups.max_auto_short()
        except ctx.ToolError as exc:
            raise DecisionError(str(exc)) from None
        return {"bank_txn": txn and {**txn, "applied_to": ", ".join(txn["applied_to"]) if txn["applied_to"] else None},
                "invoices": invoices, "payer_customer": txn and txn["payer_customer"], "max_auto_payment": limit, "max_auto_short": short}
    if kind == "update_invoice":
        inv = ctx.erp().invoice(action.get("invoice", ""))
        return {"invoices": {action["invoice"]: {"customer": inv["customer"], "outstanding": inv["outstanding"],
                                                 "status": inv["status"]}} if inv else {}}
    return {}


def _email_key_for(action: dict) -> str | None:
    """The customer email an action answers: its own key, else the latest saved email about its invoices."""
    if action.get("key"):
        return action["key"]
    invoices = {a["invoice"].upper() for a in action.get("allocations") or []} | ({action["invoice"].upper()} if action.get("invoice") else set())
    matches = []
    for path in mailbox.MAILBOX.glob("MAIL-*.json"):
        import json
        rec = json.loads(path.read_text(encoding="utf-8"))
        if invoices & {i.upper() for i in rec.get("invoices") or []} and not rec.get("suspicious"):
            matches.append(rec["key"])
    return max(matches) if matches else None


def _notify_payment_applied(action: dict, payment_entry: str, facts: dict) -> str:
    """After a person-approved payment is posted: send the customer the same system confirmation as an
    automatic payment gets (ar.confirmation, checked by the policy), and update each invoice's blocker.
    Returns a short description of what happened."""
    from .tools import context as ctx, mail

    key = _email_key_for(action)
    record = mailbox.load(key) if key else None
    if not record:
        return "no customer email found to reply to"
    told = mail.send_payment_confirmation(key, facts["bank_txn"], action["allocations"], payment_entry, agent="dashboard")
    for a in action["allocations"]:
        inv = ctx.erp().invoice(a["invoice"])
        if not inv:
            continue
        blocker = "" if inv["outstanding"] < 0.005 else f"short pay approved by a person ({payment_entry}); {inv['outstanding']:,.2f} remaining"
        upd = {"type": "update_invoice", "invoice": a["invoice"], "fields": {"blocker": blocker}}
        if policy.check(upd, _facts(upd)).allowed:
            closure.update_invoice(ctx.erp(), a["invoice"], {"blocker": blocker})
    return told


def _carry_out(action: dict, facts: dict) -> str:
    from .erp import ErpError
    from .tools import attachments, context as ctx, mail, recall, send_document

    kind = action["type"]
    if kind == "apply_payment":
        customer = next(iter({v["customer"] for v in facts["invoices"].values()}))
        pe = closure.post_payment(ctx.erp(), facts["bank_txn"], customer, action["allocations"])
        # The payment is posted and cannot be undone. From here on a failure must not reopen the item (a second
        # approval would be blocked as a reused bank line and the item could never close): note it in the outcome.
        done, key = [f"posted {pe}"], _email_key_for(action)
        try:
            filed = attachments.file_email_attachments(key, [a["invoice"] for a in action["allocations"]], agent="dashboard")
            if filed:
                done.append(f"remittance {filed}")
        except Exception as exc:
            events.log("approval_step_failed", step="file_remittance", payment_entry=pe, error=f"{type(exc).__name__}: {exc}")
            done.append(f"remittance not filed: {exc}")
        try:
            done.append(_notify_payment_applied(action, pe, facts))
        except Exception as exc:
            events.log("approval_step_failed", step="confirm_and_update_invoices", payment_entry=pe, error=f"{type(exc).__name__}: {exc}")
            done.append(f"payment posted, but the follow-up failed and needs a person: {exc}")
        learned = recall.remember_payment(facts["bank_txn"], action["allocations"], customer, key, "dashboard")  # never raises
        if learned:
            done.append(f"memory {learned}")
        return "; ".join(done)
    if kind == "send_email":
        sent = mailbox.send_email(action["to"], action["subject"], action["body"], action.get("reply_to_key"))
        return f"sent to {sent['to']}"
    if kind == "send_document":
        try:
            sent = send_document.send_document_now(action)
        except ctx.ToolError as exc:
            raise DecisionError(str(exc)) from None
        return f"sent {sent['attachment']} to {sent['to']}"
    if kind == "update_invoice":
        closure.update_invoice(ctx.erp(), action["invoice"], action["fields"])
        return f"updated {action['invoice']}"
    if kind == "payment_confirmation":
        try:
            sent = mail.deliver_confirmation(action, agent="dashboard")
        except (ctx.ToolError, mailbox.MailError, ErpError, confirmation.ConfirmationError) as exc:
            raise DecisionError(str(exc)) from None
        return f"sent the payment confirmation to {sent['to']}"
    raise DecisionError(f"cannot carry out {kind!r}")


def _check_teach(teach: dict | None) -> dict | None:
    """Validate a lesson before anything is carried out, so a bad lesson never half-applies a decision."""
    if not teach:
        return None
    from .tools import context as ctx, recall

    try:
        customer = recall.known_customer(teach.get("customer"))
    except ctx.ToolError as exc:
        raise DecisionError(str(exc)) from None
    topic = str(teach.get("topic") or "")
    if topic not in memory.TOPICS:
        raise DecisionError(f"topic must be one of {sorted(memory.TOPICS)}")
    try:
        text = memory.clean_note(str(teach.get("text") or ""))
    except memory.MemoryRefused as exc:
        raise DecisionError(f"lesson not accepted: {exc}") from None
    return {"customer": customer, "topic": topic, "text": text}


def decide(item_id: str, verdict: str, note: str = "", person: str = "dashboard", teach: dict | None = None) -> dict:
    """Record a person's verdict ('approve' or 'reject') on an open queue item, and optionally teach the agents a
    lesson (teach = {customer, topic, text}). Returns the updated item."""
    if verdict not in ("approve", "reject"):
        raise DecisionError("verdict must be approve or reject")
    teach = _check_teach(teach)
    d = store.db()
    if d is None:
        raise DecisionError("MongoDB is not reachable")
    item = d.human_queue.find_one({"id": item_id}, {"_id": 0})
    if item is None:
        raise DecisionError(f"no queue item {item_id}")
    # Claim the item before doing anything, in one atomic step. A second click, or a second person, finds it
    # taken, so an approval is never carried out twice (two sends, two payments).
    claimed = d.human_queue.find_one_and_update(
        {"id": item_id, "status": "open"},
        {"$set": {"status": "processing", "claimed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}}, {"_id": 0})
    if claimed is None:
        raise DecisionError(f"{item_id} is already being handled or has been decided")
    item = claimed
    action = item.get("action") or {}
    executable = action.get("type") in EXECUTABLE
    outcome, recheck = "", None
    try:
        if verdict == "approve" and executable:
            facts = _facts(action)
            recheck = policy.check(action, facts)
            if recheck.verdict == policy.BLOCK:
                raise DecisionError("the policy blocks this action, so it cannot be approved: " + "; ".join(recheck.reasons))
            outcome = _carry_out(action, facts)
            status = "approved"
        elif verdict == "approve":
            status, outcome = "handled", "marked handled by a person"
        else:
            status, outcome = "rejected", "rejected; nothing carried out" if executable else "dismissed"
    except Exception as exc:
        # Nothing was decided: put the item back so a person can look again, and say what went wrong.
        d.human_queue.update_one({"id": item_id, "status": "processing"}, {"$set": {"status": "open", "last_error": str(exc)[:500]}})
        events.log("human_decision_failed", item=item_id, verdict=verdict, error=f"{type(exc).__name__}: {exc}")
        raise
    update = {"status": status, "decided_by": person, "decided_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "note": (note or "").strip()[:1000] or item.get("note", ""), "outcome": outcome}
    if item.get("last_error"):
        update["last_error"] = ""  # an earlier attempt failed; this one did not
    key = action.get("key") or action.get("reply_to_key") or _email_key_for(action)
    if teach:
        try:
            learned = memory.record(teach["customer"], teach["topic"], teach["text"], "person", case_key=key, by=person, agent="dashboard")
            update["learned"] = {"note": learned["id"], "status": learned["status"]}
        except (memory.MemoryRefused, memory.MemoryUnavailable) as exc:
            update["learned"] = {"error": str(exc)}
    d.human_queue.update_one({"id": item_id, "status": "processing"}, {"$set": update})
    events.log("human_decision", item=item_id, key=key, verdict=verdict,
               status=status, outcome=outcome, note=update["note"], action_type=action.get("type"),
               recheck=recheck.to_dict() if recheck else None)
    return {**item, **update}

"""The policy gate: every rule for the whole AR process, in one place.

Agents propose actions; nothing is carried out until check() allows it. check() is pure: it reads the
proposed action and the facts the caller gathered (from ERPNext, the bank feed, the mailbox) and
returns a Decision. It never sends, posts or writes anything itself.

  allow     the caller may carry the action out
  escalate  a person must decide; the action goes to the human queue with the reasons
  block     refused; never carried out

Actions (dicts with a "type"):
  send_email       to, subject, body, reply_to_key   (every email answers a saved customer email)
  send_document    to, document (w9 | insurance_certificate | invoice_copy), invoice?, subject, body, reply_to_key
  file_attachment  key, name, file_type, invoice   (attach a file a customer emailed to their invoice in ERPNext)
  apply_payment    bank_txn_id, allocations [{invoice, amount}]
  update_invoice   invoice, fields {blocker?, reminders_paused?}
  change_bank_details   (any request to change where a customer pays us, or where we pay them)
  route_email      key, to_agent, from_agent   (hand a classified email to another AR agent)
  payment_confirmation  to, subject, body, key, bank_txn_id, payment_entry, allocations [{invoice, amount}]
                   (the fixed email code sends after a payment is posted; an agent never writes one)

Facts (dict), each optional; a rule that needs a missing fact escalates rather than guessing:
  contacts         {email: customer} for every contact on file
  source_email     the saved inbound email the action responds to (with "suspicious": bool if triage flagged it)
  bank_txn         {id, amount, payer, applied_to}
  invoices         {invoice_id: {customer, outstanding, status}}
  payer_customer   the customer the bank_txn payer name resolves to, or None
  invoice_customers {invoice_id: customer} for every invoice an outgoing email concerns
  document_invoice {id, customer} of the invoice an invoice copy is of, or None if it does not exist
  max_auto_payment the largest bank line posted without a person (AR_MAX_AUTO_PAYMENT); no fact means no limit check
  max_auto_short   the largest amount an invoice may be left short by a payment that still posts without a person
                   (AR_MAX_AUTO_SHORT); no fact or 0 means every short pay waits for a person
  posted           the Payment Entry as read back from ERPNext: {name, docstatus, party, references [{reference_name, allocated_amount}]}
"""

import re
from dataclasses import dataclass, field

ALLOW, ESCALATE, BLOCK = "allow", "escalate", "block"
CENT = 0.005

# Outgoing text that hands over sensitive details: tax ID forms, bank or remittance details.
SENSITIVE = re.compile(
    r"\b(w-?9|tax\s*id|taxpayer|ein|ssn|routing\s*(number|no)|account\s*(number|no)|iban|swift|ach|"
    r"bank\s*details|remittance\s*details|wire\s*instructions)\b",
    re.IGNORECASE,
)
# Outgoing text that tells a customer we received their payment. Each pattern needs a payment word
# (or "paid"), so "we have received your email" does not count.
_MONEY = r"(payment|wire|transfer|remittance|funds|deposit|check|cheque)"
CONFIRMS_PAYMENT = [re.compile(p, re.IGNORECASE) for p in (
    rf"\b(received|got|applied|recorded|posted|credited|processed)\s+(your|the|a|this|that)?\s*(\$?[\d,]+(\.\d+)?\s+)?{_MONEY}",
    rf"\b{_MONEY}\s+(has|have|was|were|is)\s+(been\s+)?(now\s+)?(received|applied|recorded|posted|credited|processed)",
    r"\b(invoices?|accounts?|balances?|INV-\d+)\s+(is|are|has\s+been|have\s+been|was|were)\s+(now\s+)?(fully\s+)?(paid|settled|cleared)\b",
    r"\bmarked\s+(as\s+)?(paid|settled)\b",
    r"\bpaid\s+in\s+full\b",
    rf"\b{_MONEY}\s+(received|applied|recorded|posted|credited|processed|cleared|settled)\b",  # "Payment received."
    r"\breceived\s+with\s+thanks\b",
    r"\b(all|everything)\s+(is\s+)?(now\s+)?(settled|squared\s+away|sorted)\b",  # "All settled on our side."
    rf"\b(your|the)\s+{_MONEY}\s+(landed|arrived|came\s+(in|through)|(has|have)\s+(landed|arrived)|cleared)\b",  # "Your wire came through."
    # "Thank you for your payment." but not "Thank you for your payment details."
    rf"\bthank(s|\s+you)\s+for\s+(your|the)\s+(\w+\s+)?{_MONEY}\b(?!\s+(details|information|info|advice|reference|date|proof|confirmation))",
)]
# A negation turns a match into its opposite: "has not yet been marked paid".
_NEGATION = re.compile(r"\b(not|no|never|cannot|unable|awaiting|until)\b|n['’]t\b|\byet\s+to\b", re.IGNORECASE)
# A condition does too, but only about the future: "once your payment is received we will close it". The same words
# also start plain statements about the past ("After review your payment was applied"), which are confirmations.
_CONDITION = re.compile(r"\b(once|when|if|after)\b|\bas\s+soon\s+as\b", re.IGNORECASE)
_FUTURE = re.compile(r"\b(will|shall|would|can|could|then)\b|['’]ll\b", re.IGNORECASE)
# A comma, semicolon, colon or dash ends the clause a negation can reach: "No worries, we received your payment."
_CLAUSE_BREAK = re.compile(r"[,;:—–]")
NEGATION_REACH = 3  # words


def _negated(text: str, match: re.Match) -> bool:
    """A negation counts only inside the match or within NEGATION_REACH words just before it, in the same clause.
    A condition word anywhere earlier in the clause counts, but only when the sentence speaks of the future."""
    sentence_start = max(text.rfind(c, 0, match.start()) for c in ".!?\n") + 1
    ends = [i for i in (text.find(c, match.end()) for c in ".!?\n") if i != -1]
    sentence = text[sentence_start:min(ends) if ends else len(text)]
    clause = _CLAUSE_BREAK.split(text[sentence_start:match.start()])[-1]
    nearby = " ".join(re.findall(r"[\w'’]+", clause)[-NEGATION_REACH:])
    if _NEGATION.search(nearby) or _NEGATION.search(match.group(0)):
        return True
    return bool((_CONDITION.search(clause) or _CONDITION.search(match.group(0))) and _FUTURE.search(sentence))


def confirms_payment(text: str) -> bool:
    """True when the text tells the customer their payment arrived or the invoice is paid."""
    return any(not _negated(text, m) for pattern in CONFIRMS_PAYMENT for m in pattern.finditer(text))
# Requests to change bank or remittance details, in either direction.
BANK_CHANGE = re.compile(
    r"\b(new|updated|changed?|different)\s+(bank|banking|account|remittance|wire|payment)\s*(details|account|information|info|instructions)?\b",
    re.IGNORECASE,
)
INVOICE_FIELDS = {"blocker", "reminders_paused"}
# Documents that may be sent (ar.documents fetches them from ERPNext). Company documents carry our tax or
# insurance details; an invoice copy carries one customer's invoice.
COMPANY_DOCUMENTS = {"w9", "insurance_certificate"}
SENDABLE_DOCUMENTS = COMPANY_DOCUMENTS | {"invoice_copy"}
# Customer files (a remittance advice, a signed delivery note) that may be attached to their invoice in ERPNext.
FILEABLE_TYPES = {"application/pdf", "text/csv", "text/plain", "image/png", "image/jpeg"}
# Agents an email may be handed to (Munder Difflin display names). Add an agent here when it joins.
ROUTABLE_AGENTS = {"AR Resolver"}


@dataclass
class Decision:
    verdict: str
    reasons: list[str] = field(default_factory=list)

    @property
    def allowed(self) -> bool:
        return self.verdict == ALLOW

    def to_dict(self) -> dict:
        return {"verdict": self.verdict, "reasons": self.reasons}


def _worst(findings: list[tuple[str, str]]) -> Decision:
    """Combine rule findings: any block wins, then any escalate, else allow."""
    for verdict in (BLOCK, ESCALATE):
        reasons = [r for v, r in findings if v == verdict]
        if reasons:
            return Decision(verdict, reasons)
    return Decision(ALLOW, [r for _, r in findings] or ["no rule objected"])


def check(action: dict, facts: dict | None = None) -> Decision:
    facts = facts or {}
    kind = action.get("type")
    rules = {
        "send_email": _send_email,
        "send_document": _send_document,
        "file_attachment": _file_attachment,
        "apply_payment": _apply_payment,
        "update_invoice": _update_invoice,
        "change_bank_details": _change_bank_details,
        "route_email": _route_email,
        "payment_confirmation": _payment_confirmation,
    }
    if kind not in rules:
        return Decision(BLOCK, [f"unknown action type {kind!r}"])
    return _worst(rules[kind](action, facts))


# --- rules ------------------------------------------------------------------------------------------

def _from_suspicious_email(facts: dict) -> list[tuple[str, str]]:
    src = facts.get("source_email") or {}
    if src.get("suspicious"):
        return [(ESCALATE, f"responds to {src.get('key', 'an email')} flagged suspicious by triage")]
    return []


def _send_email(action: dict, facts: dict) -> list[tuple[str, str]]:
    findings = _from_suspicious_email(facts)
    to = (action.get("to") or "").strip().lower()
    text = f"{action.get('subject', '')}\n{action.get('body', '')}"
    contacts = facts.get("contacts")
    on_file = contacts is not None and to in contacts

    # Every outgoing email answers a saved customer email. This also covers a person's approval from the
    # dashboard, which checks the policy again.
    if not facts.get("source_email"):
        findings.append((BLOCK, "every email must answer a saved customer email (reply_to_key)"))

    if SENSITIVE.search(text):
        if contacts is None:
            findings.append((ESCALATE, "email carries tax or bank details and the contacts on file could not be checked"))
        elif not on_file:
            findings.append((ESCALATE, f"email carries tax or bank details and {to} is not a contact on file"))

    # Only code tells a customer their payment arrived (ar.confirmation, after the payment is posted). An agent's
    # email never does, whether or not the money really came.
    if confirms_payment(text):
        findings.append((BLOCK, "payment confirmations are sent automatically after a payment is posted; don't write one"))

    if BANK_CHANGE.search(text):
        findings.append((ESCALATE, "email discusses changing bank or payment details (possible fraud)"))

    # Emails go only to contacts on file in ERPNext, whatever they say. (This takes in the older rule
    # "neither the sender nor a contact on file".)
    if contacts is None:
        findings.append((ESCALATE, "emails go only to contacts on file, and the contacts could not be checked"))
    elif not on_file:
        findings.append((ESCALATE, f"{to} is not a contact on file"))

    # An email about a customer's invoices goes only to that customer's contacts.
    invoice_customers = facts.get("invoice_customers") or {}
    if invoice_customers:
        if contacts is None:
            findings.append((ESCALATE, "email concerns invoices and the contacts on file could not be checked"))
        else:
            recipient_customer = contacts.get(to)
            others = sorted({c for c in invoice_customers.values() if c != recipient_customer})
            if others:
                invoices = ", ".join(sorted(i for i, c in invoice_customers.items() if c != recipient_customer))
                whose = f"a contact of {recipient_customer}" if recipient_customer else "not a contact on file"
                findings.append((ESCALATE, f"email concerns {invoices} of {', '.join(others)}, but {to} is {whose}"))

    return findings


def _send_document(action: dict, facts: dict) -> list[tuple[str, str]]:
    """A document attached to an email. The covering email gets every send_email rule; the document itself
    goes only to a contact on file, never in answer to a suspicious email, and an invoice copy only to a
    contact of that invoice's customer."""
    document = action.get("document")
    if document not in SENDABLE_DOCUMENTS:
        return [(BLOCK, f"{document!r} is not a document we send ({sorted(SENDABLE_DOCUMENTS)})")]
    src = facts.get("source_email") or {}
    if src.get("suspicious"):
        return [(BLOCK, f"documents are never sent in answer to {src.get('key', 'an email')}, flagged suspicious by triage")]

    findings = _send_email(action, facts)
    to = (action.get("to") or "").strip().lower()
    contacts = facts.get("contacts")
    if contacts is None:
        return findings + [(ESCALATE, "documents go only to contacts on file, and the contacts could not be checked")]
    recipient_customer = contacts.get(to)
    if recipient_customer is None:
        findings.append((ESCALATE, f"documents go only to contacts on file; {to} is not one"))

    if document == "invoice_copy":
        inv = facts.get("document_invoice")
        if not action.get("invoice") or inv is None:
            findings.append((BLOCK, f"invoice copy needs an existing invoice (got {action.get('invoice')!r})"))
        elif recipient_customer is not None and inv.get("customer") != recipient_customer:
            findings.append((BLOCK, f"{inv.get('id')} belongs to {inv.get('customer')}, but {to} is a contact of {recipient_customer}"))
    return findings


def _payment_confirmation(action: dict, facts: dict) -> list[tuple[str, str]]:
    """The confirmation code sends after a payment is posted. It must match what ERPNext says was posted,
    never answer an email flagged suspicious, and go only to a contact of the paying customer."""
    src = facts.get("source_email") or {}
    if not src:
        return [(BLOCK, "every email must answer a saved customer email (reply_to_key)")]
    findings = []
    if src.get("suspicious"):
        findings.append((BLOCK, f"payment confirmations are never sent in answer to {src.get('key', 'an email')}, flagged suspicious by triage"))

    name, posted = action.get("payment_entry"), facts.get("posted")
    if not posted or posted.get("name") != name:
        return findings + [(BLOCK, f"Payment Entry {name!r} does not exist, or could not be read from ERPNext")]
    if posted.get("docstatus") != 1:
        return findings + [(BLOCK, f"Payment Entry {name} is not submitted (docstatus {posted.get('docstatus')})")]

    allocated: dict[str, float] = {}
    for ref in posted.get("references") or []:
        allocated[ref.get("reference_name")] = allocated.get(ref.get("reference_name"), 0.0) + float(ref.get("allocated_amount") or 0)
    listed = action.get("allocations") or []
    if not listed:
        findings.append((BLOCK, "a payment confirmation must list the invoices it covers"))
    for a in listed:
        invoice, amount = a.get("invoice"), float(a.get("amount") or 0)
        if invoice not in allocated:
            findings.append((BLOCK, f"{invoice} is not among the invoices Payment Entry {name} was posted to"))
        elif abs(allocated[invoice] - amount) > CENT:
            findings.append((BLOCK, f"confirmation says {amount:,.2f} for {invoice} but Payment Entry {name} allocated {allocated[invoice]:,.2f}"))

    contacts, to, customer = facts.get("contacts"), (action.get("to") or "").strip().lower(), posted.get("party")
    if contacts is None:
        findings.append((ESCALATE, "payment confirmations go only to contacts on file, and the contacts could not be checked"))
    elif customer is None or contacts.get(to) != customer:
        findings.append((ESCALATE, f"{to} is not a contact of {customer or 'the customer who paid'}"))
    return findings


def _file_attachment(action: dict, facts: dict) -> list[tuple[str, str]]:
    """Attach a file a customer sent to one of their invoices in ERPNext. Only a contact of that invoice's
    customer can put a file on it, and never from an email flagged suspicious."""
    src = facts.get("source_email") or {}
    if not src:
        return [(BLOCK, f"no saved email {action.get('key')!r}")]
    if src.get("suspicious"):
        return [(BLOCK, f"files from {src.get('key')}, flagged suspicious by triage, are never filed in ERPNext")]
    inv = facts.get("document_invoice")
    if inv is None:
        return [(BLOCK, f"invoice {action.get('invoice')!r} does not exist")]
    contacts = facts.get("contacts")
    if contacts is None:
        return [(ESCALATE, "the sender's contact status could not be checked")]
    sender_customer = contacts.get((src.get("from") or "").lower())
    if sender_customer != inv.get("customer"):
        who = f"a contact of {sender_customer}" if sender_customer else "not a contact on file"
        return [(BLOCK, f"{inv.get('id')} belongs to {inv.get('customer')}, but the sender {src.get('from')} is {who}")]
    if action.get("file_type") not in FILEABLE_TYPES:
        return [(BLOCK, f"only {sorted(FILEABLE_TYPES)} files are filed (got {action.get('file_type')!r})")]
    return []


def _apply_payment(action: dict, facts: dict) -> list[tuple[str, str]]:
    findings = _from_suspicious_email(facts)
    txn = facts.get("bank_txn")
    allocations = action.get("allocations") or []
    invoices = facts.get("invoices") or {}

    if not txn or txn.get("id") != action.get("bank_txn_id"):
        return findings + [(BLOCK, f"bank transaction {action.get('bank_txn_id')!r} does not exist")]
    if txn.get("applied_to"):
        return findings + [(BLOCK, f"bank transaction {txn['id']} is already applied to {txn['applied_to']}")]
    if not allocations:
        return findings + [(BLOCK, "allocations must name each invoice and amount explicitly")]

    customers = set()
    total = 0.0
    for a in allocations:
        inv = invoices.get(a.get("invoice"))
        amount = float(a.get("amount") or 0)
        if inv is None:
            findings.append((BLOCK, f"invoice {a.get('invoice')!r} does not exist"))
            continue
        if inv.get("status") not in (None, "open", "Unpaid", "Overdue", "Partly Paid"):
            findings.append((BLOCK, f"invoice {a['invoice']} is not open ({inv.get('status')})"))
        if amount <= 0:
            findings.append((BLOCK, f"allocation to {a['invoice']} must be positive"))
        if amount > float(inv.get("outstanding", 0)) + CENT:
            findings.append((BLOCK, f"allocation to {a['invoice']} exceeds its outstanding {inv.get('outstanding')}"))
        customers.add(inv.get("customer"))
        total += amount

    if len(customers) > 1:
        findings.append((BLOCK, f"allocations span several customers: {sorted(c for c in customers if c)}"))
    payer = facts.get("payer_customer")
    if payer is None:
        findings.append((ESCALATE, f"payer {txn.get('payer')!r} is not a known name for any customer"))
    elif customers and payer not in customers:
        findings.append((BLOCK, f"payer belongs to {payer}, invoices belong to {sorted(customers)}"))

    amount = float(txn.get("amount", 0))
    # A large payment waits for a person, however clean it looks. This only adds an escalation: every block above still wins.
    limit = facts.get("max_auto_payment")
    if limit is not None and amount - float(limit) > CENT:
        findings.append((ESCALATE, f"payment of {amount:,.2f} is above the {float(limit):,.2f} limit for automatic posting"))
    if abs(total - amount) > CENT:
        findings.append((ESCALATE, f"allocations total {total:.2f} but the transaction is {amount:.2f}"))
    else:
        slack = float(facts.get("max_auto_short") or 0)
        short = [(a["invoice"], float(invoices[a["invoice"]].get("outstanding", 0)) - float(a.get("amount") or 0)) for a in allocations
                 if a.get("invoice") in invoices and float(a.get("amount") or 0) + CENT < float(invoices[a["invoice"]].get("outstanding", 0))]
        over = [f"{inv} by {gap:,.2f}" for inv, gap in short if gap - slack > CENT]
        if over:
            findings.append((ESCALATE, f"short pay: {', '.join(over)} would stay partly open"
                             + (f" (above the {slack:,.2f} allowed for automatic posting)" if slack else "")))
    return findings


def _update_invoice(action: dict, facts: dict) -> list[tuple[str, str]]:
    findings = _from_suspicious_email(facts)
    inv = (facts.get("invoices") or {}).get(action.get("invoice"))
    if inv is None:
        return findings + [(BLOCK, f"invoice {action.get('invoice')!r} does not exist")]
    extra = set((action.get("fields") or {})) - INVOICE_FIELDS
    if extra or not action.get("fields"):
        findings.append((BLOCK, f"only {sorted(INVOICE_FIELDS)} may be changed (got {sorted(extra) or 'nothing'})"))
    return findings


def _route_email(action: dict, facts: dict) -> list[tuple[str, str]]:
    findings = []
    target = action.get("to_agent")
    if target not in ROUTABLE_AGENTS:
        findings.append((BLOCK, f"{target!r} is not an agent emails may be routed to ({sorted(ROUTABLE_AGENTS)})"))
    if target and target == action.get("from_agent"):
        findings.append((BLOCK, "an agent cannot route an email to itself"))
    src = facts.get("source_email")
    if not src:
        findings.append((BLOCK, f"no saved email {action.get('key')!r}"))
    elif not src.get("label"):
        findings.append((BLOCK, f"{src.get('key')} must be classified before it is routed"))
    return findings


def _change_bank_details(action: dict, facts: dict) -> list[tuple[str, str]]:
    return [(ESCALATE, "changes to bank or remittance details always go to a person (possible fraud)")]

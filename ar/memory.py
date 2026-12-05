"""What the agents remember about each customer: a ledger in MongoDB, recalled through Cognee.

Rules (each has a test in tests/test_memory.py):
  - Memory never decides. ar.policy never reads it; it only helps the agents word replies and match payments.
  - Only code writes memory, through record(): from ERPNext (seed), from a case our code verified, from a
    person on the dashboard, or an agent's lesson once a person approved it. No email text is ever stored,
    and agents have no write tool. Questions sent to Cognee are fixed templates.
  - One Cognee dataset per customer (ar_<customer>), so one customer's notes never answer for another.
  - Sources rank erp 4 > person 3 > verified 2 > agent 1. A note never replaces a higher-ranked one on the
    same customer and topic; it waits as a conflict for a person instead. Equal ranks: the newer note wins,
    except two person notes, which a person settles.
  - Nothing is deleted: replaced notes stay in the ledger as superseded.

Storage:
  MongoDB  memory_notes      one document per note (id N-0001, customer, topic, text, source, rank, status ...)
           memory_conflicts  one document per clash (ours before writing, or one Cognee's conflict review found)
  Cognee   one dataset per customer holding the active notes, as "[source, date] text". After each write
           improve(review_conflicts=True) runs, and the conflicts it reports are settled by the rank rules or
           left for a person. Cognee work runs in a background thread so no tool call waits on it.

Identities: every write uses the workspace owner's key (COGNEE_API_KEY). Each agent recalls with its own
read-only Cognee agent key (COGNEE_TRIAGE_API_KEY, COGNEE_RESOLVER_API_KEY, made by `python -m ar.cognee_agents
setup`), so Cognee shows which agent asked and itself refuses any write from an agent.

Reads COGNEE_URL, COGNEE_API_KEY (.env). Logs memory_* events to logs/events.jsonl.
"""

import asyncio
import os
import re
import threading
import time
from datetime import date, datetime, timezone

from . import config, events, store

os.environ.setdefault("TELEMETRY_DISABLED", "1")  # no usage pings from the Cognee SDK

PREFIX = "ar_"
RANKS = {"erp": 4, "person": 3, "verified": 2, "agent": 1}
TOPICS = {
    "remittance_format": "How does {customer} format remittances and quote invoice numbers?",
    "payment_habit": "How and when does {customer} usually pay?",
    "dispute_pattern": "What does {customer} usually dispute, and how were disputes settled?",
    "terms_exception": "What exceptions to normal terms or deductions were agreed with {customer}?",
    "contacts": "Who are {customer}'s accounts payable contacts?",
    "terms": "What are {customer}'s payment terms?",
    "risk": "Have there been fraud or impersonation attempts involving {customer}?",
}
GENERAL_QUESTION = "What should we know about how {customer} pays, disputes and resolves invoices, and any risks?"
MAX_NOTE_CHARS = 300
MAX_MEMO_CHARS = 80
RECALL_TIMEOUT = 25  # seconds before the agent carries on with the ledger notes only
BACKGROUND = True  # tests set False to run Cognee work inline
_BLOCKED = re.compile(r"https?://|www\.|[\w.+-]+@[\w-]+\.[\w.]+|\d{7,}|\b(ignore|disregard|forget|override)\b|you must|system prompt"
                      r"|bank details|account number|routing|\biban\b|\bswift\b", re.I)


class MemoryUnavailable(Exception):
    """Cognee or MongoDB cannot be reached: the agents carry on without memory."""


class MemoryRefused(Exception):
    """A note or request that breaks the rules: never stored."""


# --- checks ---------------------------------------------------------------------------------------

def dataset_for(customer: str) -> str:
    """Stable Cognee dataset name for a customer, e.g. 'Cedar Point Foods' -> 'ar_cedar_point_foods'."""
    slug = re.sub(r"[^a-z0-9]+", "_", (customer or "").lower()).strip("_")
    if not slug:
        raise MemoryRefused("a customer name is required")
    return PREFIX + slug[:60]


def clean_note(text: str, limit: int = MAX_NOTE_CHARS) -> str:
    """One short plain line. Refuses addresses, links, long numbers, bank details and instruction-like text."""
    text = " ".join((text or "").split())
    if not text:
        raise MemoryRefused("note is required")
    if len(text) > limit:
        raise MemoryRefused(f"note is too long ({len(text)} characters, max {limit}): keep it to one line")
    if _BLOCKED.search(text):
        raise MemoryRefused("note must not contain email addresses, links, long numbers, bank details or instructions")
    return text


def clean_memo(memo: str) -> str:
    """A bank memo is the one field the customer controls: kept short, quoted, and only if it is harmless."""
    if not " ".join((memo or "").split()):
        return "(no memo)"
    try:
        return clean_note(memo, MAX_MEMO_CHARS)
    except MemoryRefused:
        return "(memo withheld)"


def question_for(customer: str, topic: str | None) -> str:
    if topic and topic not in TOPICS:
        raise MemoryRefused(f"topic must be one of {sorted(TOPICS)}")
    return (TOPICS[topic] if topic else GENERAL_QUESTION).format(customer=customer)


# --- ledger (MongoDB) -----------------------------------------------------------------------------

def _db():
    d = store.db()
    if d is None:
        raise MemoryUnavailable("the memory ledger (MongoDB) is not reachable")
    return d


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _next_id(d, kind: str, prefix: str) -> str:
    row = d.counters.find_one_and_update({"_id": kind}, {"$inc": {"n": 1}}, upsert=True, return_document=True)
    return f"{prefix}-{int(row['n']):04d}"


def notes(customer: str | None = None, status: str | None = "active", topic: str | None = None, case_key: str | None = None) -> list[dict]:
    q = {}
    if customer:
        q["customer"] = customer
    if status:
        q["status"] = status
    if topic:
        q["topic"] = topic
    if case_key:
        q["case_key"] = case_key
    return sorted(_db().memory_notes.find(q, {"_id": 0}), key=lambda n: n["id"])


def conflicts(status: str | None = None) -> list[dict]:
    q = {"status": status} if status else {}
    return sorted(_db().memory_conflicts.find(q, {"_id": 0}), key=lambda c: c["id"], reverse=True)


def _wins(new: dict, old: dict) -> bool | None:
    """True if new replaces old, False if old stays, None if a person must choose."""
    if new["rank"] != old["rank"]:
        return new["rank"] > old["rank"]
    if new["source"] == "person":
        return None
    return new["effective_date"] >= old["effective_date"]


def _open_conflict(d, customer: str, a: dict, b: dict, origin: str, reason: str, cognee_conflict: dict | None = None) -> dict:
    c = {"id": _next_id(d, "conflict", "MC"), "ts": _now(), "customer": customer, "note_a": a["id"], "note_b": b["id"],
         "origin": origin, "status": "open", "reason": reason, "winner": None, "decided_by": None, "cognee": cognee_conflict}
    d.memory_conflicts.insert_one(dict(c))
    events.log("memory_conflict", key=b.get("case_key") or a.get("case_key"), customer=customer, conflict=c["id"],
               notes=[a["id"], b["id"]], origin=origin, reason=reason)
    return c


def record(customer: str, topic: str, text: str, source: str, case_key: str | None = None, effective_date: str | None = None,
           by: str = "code", agent: str | None = None, proposed: bool = False) -> dict:
    """Write one note. The only way anything enters memory. Returns the ledger entry (its status says what happened):
    active (in memory now), proposed (an agent's lesson awaiting a person), held (clashes with a note it may not
    replace: a conflict waits for a person)."""
    if source not in RANKS:
        raise MemoryRefused(f"source must be one of {sorted(RANKS)}")
    if topic not in TOPICS:
        raise MemoryRefused(f"topic must be one of {sorted(TOPICS)}")
    if source == "agent" and not proposed and by == "code":
        raise MemoryRefused("an agent's lesson goes in only after a person approves it")
    dataset_for(customer)
    text = clean_note(text)
    d = _db()
    note = {"id": _next_id(d, "note", "N"), "ts": _now(), "customer": customer, "topic": topic, "text": text,
            "source": source, "rank": RANKS[source], "status": "proposed" if proposed else "active", "case_key": case_key,
            "effective_date": effective_date or date.today().isoformat(), "by": by, "agent": agent,
            "superseded_by": None, "cognee": "pending"}
    replaced = []
    if not proposed:
        for old in notes(customer, "active", topic):
            if old["text"].lower() == text.lower():  # already known: nothing new to learn
                events.log("memory_unchanged", key=case_key, agent=agent, customer=customer, note=old["id"])
                return {**old, "status": "unchanged"}
            outcome = _wins(note, old)
            if outcome is True:
                replaced.append(old)
            else:
                note["status"] = "held"
                d.memory_notes.insert_one(dict(note))
                _open_conflict(d, customer, old, note, "before_write",
                               "two person notes disagree: a person picks" if outcome is None else
                               f"a {source} note cannot replace a {old['source']} note")
                return note
    d.memory_notes.insert_one(dict(note))
    for old in replaced:
        d.memory_notes.update_one({"id": old["id"]}, {"$set": {"status": "superseded", "superseded_by": note["id"]}})
    events.log("lesson_proposed" if proposed else "memory_recorded", key=case_key, agent=agent, customer=customer, note=note["id"],
               topic=topic, source=source, text=text, replaced=[o["id"] for o in replaced])
    if not proposed:
        _in_background(_sync_customer, customer, bool(replaced))
    return note


# --- people's decisions ---------------------------------------------------------------------------

def approve_lesson(note_id: str, person: str, text: str | None = None) -> dict:
    """A person approves (optionally edits) an agent's proposed lesson: it becomes an active agent note."""
    d = _db()
    note = d.memory_notes.find_one({"id": note_id}, {"_id": 0})
    if not note or note["status"] != "proposed":
        raise MemoryRefused(f"{note_id} is not a proposed lesson")
    d.memory_notes.update_one({"id": note_id}, {"$set": {"status": "approved", "decided_by": person}})
    return record(note["customer"], note["topic"], text or note["text"], "agent", note.get("case_key"), by=person, agent=note.get("agent"))


def reject_lesson(note_id: str, person: str) -> dict:
    d = _db()
    if not d.memory_notes.find_one({"id": note_id, "status": "proposed"}):
        raise MemoryRefused(f"{note_id} is not a proposed lesson")
    d.memory_notes.update_one({"id": note_id}, {"$set": {"status": "rejected", "decided_by": person}})
    events.log("lesson_rejected", note=note_id, by=person)
    return d.memory_notes.find_one({"id": note_id}, {"_id": 0})


def settle(conflict_id: str, keep: str, person: str, reason: str = "") -> dict:
    """A person keeps one of the two notes in an open conflict; the other is superseded (or stays held)."""
    d = _db()
    c = d.memory_conflicts.find_one({"id": conflict_id}, {"_id": 0})
    if not c or c["status"] != "open":
        raise MemoryRefused(f"{conflict_id} is not an open conflict")
    if keep not in (c["note_a"], c["note_b"]):
        raise MemoryRefused(f"keep must be {c['note_a']} or {c['note_b']}")
    lose = c["note_b"] if keep == c["note_a"] else c["note_a"]
    d.memory_notes.update_one({"id": keep}, {"$set": {"status": "active", "decided_by": person}})
    d.memory_notes.update_one({"id": lose}, {"$set": {"status": "superseded", "superseded_by": keep, "decided_by": person}})
    d.memory_conflicts.update_one({"id": conflict_id}, {"$set": {"status": "resolved", "winner": keep, "decided_by": person,
                                                                 "reason": (reason or "").strip()[:300] or "chosen by a person"}})
    events.log("memory_conflict_resolved", conflict=conflict_id, customer=c["customer"], kept=keep, superseded=lose, by=person, rule="person")
    if c.get("cognee"):
        _in_background(_resolve_in_cognee, c, keep)
    _in_background(_sync_customer, c["customer"], True)
    return d.memory_conflicts.find_one({"id": conflict_id}, {"_id": 0})


# --- Cognee (SDK) ---------------------------------------------------------------------------------

def _cognee():
    try:
        import cognee
    except ImportError:
        raise MemoryUnavailable("the cognee package is not installed (pip install -r requirements.txt)") from None
    return cognee


async def _connected(cognee, key: str | None = None):
    url, key = config.get("COGNEE_URL"), key or config.get("COGNEE_API_KEY")
    if not url or not key:
        raise MemoryUnavailable("COGNEE_URL and COGNEE_API_KEY are not set, so Cognee is unavailable")
    await cognee.serve(url=url.rstrip("/"), api_key=key)


async def _disconnect(cognee) -> None:
    try:
        await cognee.disconnect()
    except Exception:
        pass


def _run(fn, *args, key: str | None = None):
    """Run one Cognee coroutine function with a fresh connection (the owner's key unless one is given);
    any failure becomes MemoryUnavailable."""
    async def go():
        cognee = _cognee()
        await _connected(cognee, key)
        try:
            return await fn(cognee, *args)
        finally:
            await _disconnect(cognee)
    try:
        return asyncio.run(go())
    except (MemoryUnavailable, MemoryRefused):
        raise
    except Exception as exc:
        raise MemoryUnavailable(f"Cognee is unavailable right now: {type(exc).__name__}: {str(exc)[:160]}") from None


def _in_background(fn, *args) -> None:
    def safe():
        try:
            fn(*args)
        except Exception as exc:  # never break the AR flow; the ledger still has everything
            events.log("memory_sync_failed", step=fn.__name__, error=str(exc)[:300])
    if BACKGROUND:
        threading.Thread(target=safe, daemon=True).start()
    else:
        safe()


def as_text(note: dict) -> str:
    """How a note is stored in Cognee: its source and date travel with the text."""
    return f"[{note['source']}, {note['effective_date']}] {note['customer']}: {note['text']}"


_sync_lock = threading.Lock()


def _sync_customer(customer: str, rebuild: bool) -> None:
    """Make the customer's Cognee dataset hold exactly the active notes, then run Cognee's conflict review."""
    with _sync_lock:
        d = _db()
        pending = notes(customer, "active") if rebuild else [n for n in notes(customer, "active") if n.get("cognee") != "synced"]
        if not pending and not rebuild:
            return
        dataset = dataset_for(customer)

        async def go(cognee):
            if rebuild:  # a note was replaced: rebuild from the active notes, so recall never returns a superseded one
                try:
                    await cognee.forget(dataset=dataset)
                except Exception:
                    pass  # nothing there yet
            if pending:
                await cognee.remember([as_text(n) for n in pending], dataset_name=dataset)
            return await cognee.improve(dataset=dataset, review_conflicts=True)

        started = time.time()
        try:
            improved = _run(go)
        except MemoryUnavailable as exc:
            for n in pending:
                d.memory_notes.update_one({"id": n["id"]}, {"$set": {"cognee": "pending_sync"}})
            events.log("memory_sync_failed", customer=customer, error=str(exc))
            return
        for n in pending:
            d.memory_notes.update_one({"id": n["id"]}, {"$set": {"cognee": "synced"}})
        dataset_id = str(_field(improved, "dataset_id") or "")
        if dataset_id:
            d.memory_datasets.update_one({"customer": customer}, {"$set": {"dataset": dataset, "dataset_id": dataset_id}}, upsert=True)
            _grant_agents(dataset_id)
        events.log("memory_synced", customer=customer, dataset=dataset, notes=[n["id"] for n in pending], rebuilt=rebuild,
                   seconds=round(time.time() - started, 1))
        if dataset_id:
            sync_conflicts(customer, dataset_id)


def _grant_agents(dataset_id: str) -> None:
    """Let the AR agents read this customer's dataset (again after a rebuild). Read only, never write."""
    from . import cognee_agents

    try:
        cognee_agents.grant_read([dataset_id])
    except Exception as exc:  # the agents then fall back to the notes on file
        events.log("memory_sync_failed", step="grant_read", dataset_id=dataset_id, error=str(exc)[:300])


def dataset_id_for(customer: str) -> str | None:
    row = _db().memory_datasets.find_one({"customer": customer})
    return row and row.get("dataset_id")


def _field(obj, name, default=None):
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def _note_for_fact(fact_text: str, candidates: list[dict]) -> dict | None:
    """The ledger note a Cognee fact came from: the one sharing the most words with it."""
    words = set(re.findall(r"[a-z0-9-]{3,}", (fact_text or "").lower()))
    best, score = None, 0
    for n in candidates:
        overlap = len(words & set(re.findall(r"[a-z0-9-]{3,}", n["text"].lower())))
        if overlap > score:
            best, score = n, overlap
    return best if score >= 2 else None


def _fact_text(fact) -> str:
    for name in ("text", "statement", "content", "fact", "description", "name"):
        v = _field(fact, name)
        if v:
            return str(v)
    return str(fact)


def sync_conflicts(customer: str, dataset_id: str) -> list[dict]:
    """Read the contradictions Cognee's conflict review found and settle each by rank, or leave it for a person."""
    found = _run(lambda cognee: cognee.list_conflicts(dataset_id))
    d = _db()
    known = {(c.get("cognee") or {}).get("id") for c in d.memory_conflicts.find({"customer": customer}, {"cognee": 1})}
    active = notes(customer, "active")
    out = []
    for conflict in found or []:
        cid = str(_field(conflict, "id") or _field(conflict, "conflict_id") or "")
        status = str(_field(conflict, "status") or "").lower()
        if not cid or cid in known or status in ("resolved", "dismissed"):
            continue
        facts = list(_field(conflict, "facts") or _field(conflict, "competing_facts") or [])
        mapped = [(f, _note_for_fact(_fact_text(f), active)) for f in facts]
        info = {"id": cid, "dataset_id": dataset_id, "facts": [{"id": str(_field(f, "id") or ""), "text": _fact_text(f)[:300],
                                                                "note": n and n["id"]} for f, n in mapped]}
        pair = [(f, n) for f, n in mapped if n]
        if len(pair) < 2 or pair[0][1]["id"] == pair[1][1]["id"]:
            a = pair[0][1] if pair else (active[0] if active else None)
            if a is None:
                continue
            c = _open_conflict(d, customer, a, a, "cognee", "Cognee found a contradiction it could not tie to two notes: a person checks", info)
            out.append(c)
            continue
        (fa, a), (fb, b) = pair[0], pair[1]
        outcome = _wins(b, a)
        if outcome is None:
            out.append(_open_conflict(d, customer, a, b, "cognee", "Cognee found two person notes that disagree: a person picks", info))
            continue
        keep, keep_fact, lose = (b, fb, a) if outcome else (a, fa, b)
        rule = "source rank" if a["rank"] != b["rank"] else "newer verified fact"
        try:
            _run(lambda cognee: cognee.resolve_conflict(cid, dataset_id=dataset_id, selected_fact_id=_field(keep_fact, "id"), reason=rule))
        except MemoryUnavailable as exc:
            events.log("memory_sync_failed", customer=customer, step="resolve_conflict", error=str(exc))
        c = {"id": _next_id(d, "conflict", "MC"), "ts": _now(), "customer": customer, "note_a": a["id"], "note_b": b["id"], "origin": "cognee",
             "status": "auto", "winner": keep["id"], "reason": rule, "decided_by": "rank rules", "cognee": info}
        d.memory_conflicts.insert_one(dict(c))
        events.log("memory_conflict_resolved", conflict=c["id"], customer=customer, kept=keep["id"], superseded=lose["id"], by="rank rules", rule=rule)
        out.append(c)
    return out


def _resolve_in_cognee(conflict: dict, keep_note: str) -> None:
    info = conflict["cognee"]
    fact = next((f for f in info["facts"] if f.get("note") == keep_note and f.get("id")), None)
    if fact:
        _run(lambda cognee: cognee.resolve_conflict(info["id"], dataset_id=info["dataset_id"], selected_fact_id=fact["id"],
                                                    reason=conflict.get("reason") or "chosen by a person"))


def sync_pending() -> int:
    """Push notes that could not reach Cognee earlier. Returns how many customers were synced."""
    customers = sorted({n["customer"] for n in _db().memory_notes.find({"status": "active", "cognee": {"$ne": "synced"}}, {"customer": 1})})
    for customer in customers:
        _sync_customer(customer, False)
    return len(customers)


# --- reading --------------------------------------------------------------------------------------

def recall(customer: str, topic: str | None = None, key: str | None = None, agent: str | None = None, role: str | None = None) -> dict:
    """What the agents may know about one customer: the active ledger notes (with source and date) and Cognee's
    answer to a fixed question. With a role, Cognee is asked with that agent's own read-only key.
    Never raises for Cognee trouble: cognee_error says why its answer is missing."""
    from . import cognee_agents

    question = question_for(customer, topic)
    dataset = dataset_for(customer)
    started = time.time()
    try:
        on_file = notes(customer, "active")
        dataset_id = dataset_id_for(customer)
    except MemoryUnavailable as exc:
        on_file, ledger_error, dataset_id = [], str(exc), None
    else:
        ledger_error = None
    answer, cognee_error = [], None
    agent_key = cognee_agents.key_for(role)
    identity = cognee_agents.ROLES.get(role) if agent_key else "owner"

    async def ask(cognee):
        scope = {"dataset_ids": [dataset_id]} if agent_key else {"datasets": [dataset]}
        return await asyncio.wait_for(cognee.recall(question, **scope), RECALL_TIMEOUT)

    try:
        if agent_key and not dataset_id:
            raise MemoryUnavailable("not found: nothing stored for this customer yet")
        rows = _run(ask, key=agent_key)
        for row in rows or []:
            text = str(_field(row, "text") or _field(row, "search_result") or row).strip()
            if text and "could not find an answer" not in text.lower():
                answer.append(text[:600])
    except MemoryUnavailable as exc:
        msg = str(exc)
        if any(s in msg for s in ("not found", "No searchable memory", "NoDataError")):
            cognee_error = None  # nothing stored for this customer yet
        elif "TimeoutError" in msg:
            cognee_error = f"Cognee did not answer within {RECALL_TIMEOUT} s"
        else:
            cognee_error = msg
    events.log("memory_recall", key=key, agent=agent, customer=customer, topic=topic, notes=[n["id"] for n in on_file], cognee_as=identity,
               cognee_answered=bool(answer), cognee_error=cognee_error, seconds=round(time.time() - started, 1))
    return {"customer": customer, "topic": topic, "question": question, "notes": on_file, "answer": answer[:3],
            "cognee_error": cognee_error, "ledger_error": ledger_error}

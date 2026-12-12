"""Shared state for every tool: who this server works for, the ERPNext client, the human queue, and the policy-decision helper.

Tools read these through this module (ctx.erp(), ctx.AGENT_ID, ...) so that a test, or Munder Difflin, can change them in one place."""

import json
import os
import uuid
from datetime import datetime, timezone

from .. import events, policy, store
from ..erp import Erp


HIVE_ROOT = os.environ.get("HIVE_ROOT")
AGENT_DIR = os.environ.get("AGENT_DIR")
AGENT_ID = os.environ.get("AGENT_ID", "unknown-agent")
ROLE: str | None = None  # set by serve(): which agent this server works for (its Cognee identity)
HUMAN_QUEUE = events.LOG_DIR / "human_queue.jsonl"
_erp: Erp | None = None


class ToolError(Exception):
    pass


def erp() -> Erp:
    global _erp
    if _erp is None:
        _erp = Erp()
    return _erp


def queue_for_human(action: dict, decision: policy.Decision, note: str = "", agent: str | None = None) -> str:
    item_id = f"HQ-{uuid.uuid4().hex[:6]}"
    events.LOG_DIR.mkdir(exist_ok=True)
    item = {"id": item_id, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "agent": agent or AGENT_ID,
            "action": action, "reasons": decision.reasons, "note": note}
    with HUMAN_QUEUE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")
    store.put_escalation(item)
    return item_id


def decide(action: dict, facts: dict, note: str = "") -> policy.Decision:
    decision = policy.check(action, facts)
    events.log("policy_decision", agent=AGENT_ID, action=action, decision=decision.to_dict())
    if decision.verdict == policy.BLOCK:
        raise ToolError("Blocked by policy: " + "; ".join(decision.reasons))
    if decision.verdict == policy.ESCALATE:
        item = queue_for_human(action, decision, note)
        raise Escalated(f"Not done. Escalated to a person as {item}: " + "; ".join(decision.reasons))
    return decision


class Escalated(Exception):
    pass

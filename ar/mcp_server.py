"""The AR tool server: the only way agents touch the mailbox, the task board or anything else.

  python -m ar.mcp_server --role triage      tools for the triage agent
  python -m ar.mcp_server --role resolver    tools for the resolver agent

A dependency-free MCP server over stdio (newline-delimited JSON-RPC 2.0). Every tool that acts on the
outside world builds an action, runs it through ar.policy.check(), and only carries it out on "allow".
"escalate" puts it in the human queue; "block" refuses it. Every call and decision is logged to
logs/events.jsonl.

Munder Difflin sets HIVE_ROOT and AGENT_DIR for each agent; this server inherits them to close task
cards and report back.
"""

import argparse
import json
import sys

from . import events, mailbox, store
from .erp import ErpError
from .tools import context as ctx, registry
from .tools.context import ToolError


def _send(obj: dict) -> None:
    sys.stdout.buffer.write((json.dumps(obj) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def _register_with_cognee(role: str) -> None:
    """Tell Cognee this agent is connected (its Brain view lists it). Never blocks or breaks the server."""
    from . import cognee_agents

    def go():
        try:
            d = store.db()
            ids = [x["dataset_id"] for x in d.memory_datasets.find({}, {"dataset_id": 1})] if d is not None else []
            if cognee_agents.register(role, ids):
                events.log("cognee_agent_registered", agent=ctx.AGENT_ID, role=role, datasets=len(ids))
        except Exception as exc:
            events.log("memory_sync_failed", agent=ctx.AGENT_ID, step="register_agent", error=str(exc)[:300])
    import threading
    threading.Thread(target=go, daemon=True).start()


def serve(role: str) -> None:
    ctx.ROLE = role
    names = registry.ROLES[role]
    _register_with_cognee(role)
    events.log("tool_server_started", agent=ctx.AGENT_ID, role=role, tools=names)
    for raw in sys.stdin.buffer:
        line = raw.decode("utf-8").strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            _send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})
            continue
        if "id" not in msg:
            continue
        method, params = msg.get("method"), msg.get("params") or {}
        if method == "initialize":
            result = {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                      "serverInfo": {"name": f"ar-tools-{role}", "version": "0.1.0"}}
        elif method == "tools/list":
            result = {"tools": [{"name": n, "description": registry.TOOLS[n][1], "inputSchema": registry.TOOLS[n][2]} for n in names]}
        elif method == "tools/call":
            name, args = params.get("name", ""), params.get("arguments") or {}
            if name not in names:
                result = {"content": [{"type": "text", "text": f"unknown tool {name}"}], "isError": True}
            else:
                try:
                    result = {"content": [{"type": "text", "text": registry.TOOLS[name][0](args)}], "isError": False}
                except (ToolError, mailbox.MailError, ErpError) as exc:
                    events.log("tool_error", agent=ctx.AGENT_ID, tool=name, error=str(exc))
                    result = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
        elif method == "ping":
            result = {}
        else:
            _send({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": f"method not found: {method}"}})
            continue
        _send({"jsonrpc": "2.0", "id": msg["id"], "result": result})


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m ar.mcp_server")
    p.add_argument("--role", choices=sorted(registry.ROLES), required=True)
    serve(p.parse_args().role)


if __name__ == "__main__":
    main()

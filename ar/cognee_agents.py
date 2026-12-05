"""Give each AR agent its own read-only identity in Cognee.

  python -m ar.cognee_agents setup     create the agents, save their keys in .env, grant read on every customer dataset
  python -m ar.cognee_agents status    show the agents Cognee knows and which datasets they can read

Each agent (ar-triage, ar-resolver) is a Cognee agent sub-user of the workspace owner, with its own API key.
The tool server recalls with the key of the agent it serves, so Cognee shows who asked. The agents are only
ever granted "read": every write (seed, verified payments, people's lessons, rebuilds) uses the owner's key,
so Cognee itself refuses any attempt by an agent to write memory, on top of our own code.

Agent creation and permissions are REST calls: the cognee SDK's agents and permissions functions only work
against a local database, not a hosted workspace. Reads COGNEE_URL, COGNEE_API_KEY; writes
COGNEE_<ROLE>_AGENT_ID and COGNEE_<ROLE>_API_KEY to .env (never commit .env).
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

from . import config

ROLES = {"triage": "ar-triage", "resolver": "ar-resolver"}


class CogneeAdminError(Exception):
    pass


def _call(method: str, path: str, params: dict | None = None, body=None, key: str | None = None):
    base = config.get("COGNEE_URL", required=True).rstrip("/")
    url = base + path + ("?" + urllib.parse.urlencode(params) if params else "")
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"X-Api-Key": key or config.get("COGNEE_API_KEY", required=True), "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=headers), timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        raise CogneeAdminError(f"{method} {path} -> HTTP {exc.code}: {exc.read()[:300].decode('utf-8', 'replace')}") from None
    except OSError as exc:
        raise CogneeAdminError(f"{method} {path} failed: {exc}") from None


def _get(d: dict, *names):
    for n in names:
        if d.get(n):
            return d[n]
    return None


def key_for(role: str | None) -> str | None:
    """The API key the tool server uses to read memory for this role (None: not set up, use the owner's)."""
    return config.get(f"COGNEE_{role.upper()}_API_KEY") or None if role in ROLES else None


def agent_ids() -> list[str]:
    return [i for i in (config.get(f"COGNEE_{r.upper()}_AGENT_ID") for r in ROLES) if i]


def grant_read(dataset_ids: list[str]) -> None:
    """Let every AR agent read these datasets (granting twice is harmless). Read only: never write or delete."""
    ids = [str(i) for i in dataset_ids if i]
    if not ids:
        return
    for agent in agent_ids():
        _call("POST", f"/api/v1/permissions/datasets/{agent}", {"permission_name": "read"}, ids)


NAMES = {"triage": "AR Triage", "resolver": "AR Resolver"}


def register(role: str, dataset_ids: list[str]) -> dict | None:
    """Mark this agent as connected in Cognee (the Brain view's Agents), with its own key. None if not set up."""
    key = key_for(role)
    if not key:
        return None
    return _call("POST", "/api/v1/agents/register", body={
        "agent_session_name": NAMES[role], "dataset_ids": [str(i) for i in dataset_ids], "memory_mode": "cognee",
        "source": "mcp", "type": "claude-code", "origin_function": "ar.mcp_server",
        "metadata": {"role": role, "access": "read-only"}}, key=key)


def _list_agents() -> list[dict]:
    return _call("GET", "/api/v1/agents/list") or []


def setup() -> None:
    from . import store

    existing = {(_get(a, "agentEmail", "agent_email") or "").split("@")[0]: a for a in _list_agents()}
    for role, name in ROLES.items():
        have_key = config.get(f"COGNEE_{role.upper()}_API_KEY")
        if name in existing and have_key:
            config.set_in_dotenv(f"COGNEE_{role.upper()}_AGENT_ID", str(_get(existing[name], "agentId", "agent_id")))
            print(f"{name}: already exists, key in .env")
            continue
        if name in existing:  # created before but its key was not kept: replace it
            _call("DELETE", f"/api/v1/agents/{_get(existing[name], 'agentId', 'agent_id')}")
        made = _call("POST", "/api/v1/agents/create", {"name": name})
        config.set_in_dotenv(f"COGNEE_{role.upper()}_AGENT_ID", str(_get(made, "agentId", "agent_id")))
        config.set_in_dotenv(f"COGNEE_{role.upper()}_API_KEY", str(_get(made, "agentApiKey", "agent_api_key")))
        print(f"{name}: created, key saved in .env")
    d = store.db()
    ids = [x["dataset_id"] for x in d.memory_datasets.find({}, {"dataset_id": 1})] if d is not None else []
    grant_read(ids)
    print(f"granted read on {len(ids)} customer datasets to {', '.join(ROLES.values())}")


def status() -> None:
    for a in _list_agents():
        print(f"agent {_get(a, 'agentEmail', 'agent_email')}  id {_get(a, 'agentId', 'agent_id')}  key {_get(a, 'apiKeyLabel', 'api_key_label')}")
    for role in ROLES:
        key = key_for(role)
        if not key:
            print(f"{role}: no key in .env")
            continue
        names = sorted(x.get("name", "?") for x in (_call("GET", "/api/v1/datasets", key=key) or []))
        print(f"{role}: can read {', '.join(names) or 'nothing'}")


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m ar.cognee_agents")
    p.add_argument("cmd", choices=["setup", "status"])
    try:
        {"setup": setup, "status": status}[p.parse_args().cmd]()
    except CogneeAdminError as exc:
        raise SystemExit(str(exc))


if __name__ == "__main__":
    sys.exit(main())

"""Check which Cognee features work on our hosted workspace, before the memory build relies on them.

Run:  python -m ar.memory_check
Uses a throwaway dataset (ar_selftest), deleted at the end. Prints works / fails for each feature.
Reads: COGNEE_URL, COGNEE_API_KEY from .env. Sends only the made-up test sentences below.
"""

import asyncio
import inspect
import os
import time
import traceback

from . import config

DATASET = "ar_selftest"
SESSION = "selftest-session"
NOTE_A = "2026-12-01: Test Customer quotes invoice numbers without the INV- prefix."
NOTE_B = "2026-12-03: Test Customer quotes invoice numbers in full, with the INV- prefix."

results: list[tuple[str, str, str]] = []


def report(feature: str, ok: bool, detail: str = "") -> None:
    results.append((feature, "works" if ok else "FAILS", detail[:300]))
    print(f"[{'works' if ok else 'FAILS'}] {feature}: {detail[:300]}", flush=True)


async def attempt(feature: str, coro_fn):
    started = time.time()
    try:
        out = await coro_fn()
        report(feature, True, f"{time.time() - started:.1f}s; {str(out)[:240]}")
        return out
    except Exception as exc:  # each feature is independent; record and go on
        report(feature, False, f"{type(exc).__name__}: {exc}")
        return None


def _signature(obj) -> str:
    try:
        return str(inspect.signature(obj))
    except (TypeError, ValueError):
        return "?"


async def main() -> None:
    os.environ.setdefault("TELEMETRY_DISABLED", "1")  # no usage pings to Cognee's telemetry endpoint
    import cognee

    url, key = config.get("COGNEE_URL"), config.get("COGNEE_API_KEY")
    if not url or not key:
        raise SystemExit("COGNEE_URL and COGNEE_API_KEY must be set in .env")

    for name in ("remember", "recall", "improve", "forget", "list_conflicts", "resolve_conflict"):
        print(f"signature {name}{_signature(getattr(cognee, name, None))}" if hasattr(cognee, name) else f"missing   cognee.{name}")

    await attempt("serve (connect)", lambda: cognee.serve(url=url.rstrip("/"), api_key=key))

    try:
        from cognee.tasks.ingestion.data_item import DataItem
    except Exception as exc:
        DataItem = None
        report("DataItem import", False, f"{type(exc).__name__}: {exc}")

    async def remember_meta():
        item = DataItem(NOTE_A, label="N-TEST-A", external_metadata={"source": "person", "rank": 3, "topic": "remittance_format",
                                                                     "effective_date": "2026-12-01", "note_id": "N-TEST-A"})
        return await cognee.remember([item], dataset_name=DATASET, node_set=["person", "remittance_format"])

    if DataItem:
        await attempt("remember with DataItem metadata + node_set", remember_meta)
    await attempt("remember plain text", lambda: cognee.remember(NOTE_A, dataset_name=DATASET))
    await attempt("remember plain text + node_set", lambda: cognee.remember("[person] " + NOTE_A, dataset_name=DATASET, node_set=["person"]))

    await attempt("recall (dataset scoped)", lambda: cognee.recall("How does Test Customer format remittances?", datasets=[DATASET]))
    await attempt("recall with session_id", lambda: cognee.recall("How does Test Customer format remittances?", datasets=[DATASET], session_id=SESSION))
    await attempt("recall with node_name filter", lambda: cognee.recall("How does Test Customer format remittances?", datasets=[DATASET], node_name=["person"]))
    await attempt("recall with feedback_influence", lambda: cognee.recall("How does Test Customer format remittances?", datasets=[DATASET], feedback_influence=0.3))

    session_api = getattr(cognee, "session", None)
    entries = None
    if session_api and hasattr(session_api, "get_session"):
        entries = await attempt("session.get_session", lambda: session_api.get_session(SESSION, last_n=5))
    else:
        report("session.get_session", False, "cognee.session.get_session not present")

    qa_id = None
    for e in entries or []:
        qa_id = (e.get("qa_id") or e.get("id")) if isinstance(e, dict) else getattr(e, "qa_id", None) or getattr(e, "id", None)
        if qa_id:
            break
    if session_api and hasattr(session_api, "add_feedback") and qa_id:
        await attempt("session.add_feedback", lambda: session_api.add_feedback(SESSION, qa_id, feedback_score=5))
    else:
        report("session.add_feedback", False, "no session entry id to score" if session_api else "cognee.session not present")

    await attempt("improve(session_ids, review_conflicts)", lambda: cognee.improve(dataset=DATASET, session_ids=[SESSION], review_conflicts=True))

    await attempt("remember a contradicting note", lambda: cognee.remember(NOTE_B, dataset_name=DATASET))
    improved = await attempt("improve(review_conflicts) after contradiction", lambda: cognee.improve(dataset=DATASET, review_conflicts=True))
    if improved is not None:
        for stage in getattr(improved, "stages", []) or []:
            print(f"    stage {stage.stage}: {stage.status} {stage.reason or ''} {stage.counts or ''}")
    dataset_id = getattr(improved, "dataset_id", None)
    await attempt("recall after contradiction", lambda: cognee.recall("How does Test Customer format remittances?", datasets=[DATASET]))

    if hasattr(cognee, "list_conflicts") and dataset_id:
        await attempt("list_conflicts", lambda: cognee.list_conflicts(dataset_id))
    else:
        report("list_conflicts", False, "cognee.list_conflicts missing" if not hasattr(cognee, "list_conflicts") else "no dataset id")

    await attempt("forget (delete test dataset)", lambda: cognee.forget(dataset=DATASET))
    try:
        await cognee.disconnect()
    except Exception:
        pass

    print("\nSummary")
    for feature, verdict, _ in results:
        print(f"  {verdict:6} {feature}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()

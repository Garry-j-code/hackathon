import type { Action, EmailDetail, MemoryState, State } from "./types";

async function getJson<T>(url: string): Promise<T> {
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json() as Promise<T>;
}

interface PostResult {
  ok: boolean;
  error?: string;
}

// The server refuses a POST without this header, so a page on another site cannot press the buttons.
async function post(url: string, body: unknown): Promise<PostResult> {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-AR-Dashboard": "1" },
    body: JSON.stringify(body),
  });
  const out = (await r.json().catch(() => ({}))) as PostResult;
  if (!r.ok || !out.ok) throw new Error(out.error || `HTTP ${r.status}`);
  return out;
}

export interface Teach {
  customer: string;
  topic: string;
  text: string;
}

export const api = {
  state: () => getJson<State>("/api/state"),
  memory: () => getJson<MemoryState>("/api/memory"),
  email: (key: string) => getJson<EmailDetail>(`/api/email/${encodeURIComponent(key)}`),
  decide: (id: string, verdict: "approve" | "reject", note: string, teach: Teach | null) =>
    post("/api/decide", { id, verdict, note, teach }),
  decideLesson: (id: string, verdict: "approve" | "reject", text?: string) =>
    post("/api/memory/decide", { kind: "lesson", id, verdict, text }),
  settleConflict: (id: string, keep: string, reason: string) => post("/api/memory/decide", { kind: "conflict", id, keep, reason }),
};

export type { Action };

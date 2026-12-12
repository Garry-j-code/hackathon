// Shapes returned by the Python dashboard (ar/dashboard.py). Keep in step with it.

export type Tone = "info" | "good" | "warn" | "bad" | "memory";
export type Verdict = "allow" | "escalate" | "block";

export interface Step {
  ts: string;
  who: string;
  kind: string;
  tone: Tone;
  text: string;
  detail: string;
  verdict?: Verdict;
  body?: string;
}

export type TimelineStatus = "in progress" | "resolved" | "escalated" | "handled by a person" | "blocked";

export interface Timeline {
  key: string;
  from: string | null;
  from_name: string | null;
  subject: string | null;
  label: string | null;
  suspicious: boolean;
  status: TimelineStatus;
  start: string;
  seconds: number;
  steps: Step[];
}

export interface EmailDetail extends Timeline {
  body: string;
  date: string | null;
  invoices: string[];
}

export interface Scorecard {
  emails: number;
  noise: number;
  requests: number;
  resolved: number;
  escalated: number;
  handled_by_person: number;
  blocked: number;
  replies: number;
  payments: number;
  money: number;
  policy: { allow: number; escalate: number; block: number };
  median_seconds: number | null;
}

// An action an agent proposed. Its fields depend on `type` (apply_payment, send_email, ...).
export type Action = { type?: string; [field: string]: unknown };

export interface QueueItem {
  id: string;
  ts: string;
  agent: string | null;
  action: Action;
  reasons: string[];
  note: string;
  status: "open" | "processing" | "approved" | "rejected" | "handled" | "dismissed";
  outcome?: string;
  learned?: { note?: string; status?: string; error?: string };
  last_error?: string;
}

export interface Invoice {
  id: string;
  customer: string;
  amount: number;
  outstanding: number;
  status: string;
  due_date: string;
  po: string;
  blocker: string;
}

export interface State {
  now?: string;
  timelines?: Timeline[];
  scorecard?: Scorecard;
  queue?: QueueItem[];
  invoices?: Invoice[];
  erp_error?: string | null;
  error?: string; // MongoDB unreachable: nothing else is present
}

export type NoteSource = "erp" | "person" | "verified" | "agent";

export interface MemoryNote {
  id: string;
  ts: string;
  customer: string;
  topic: string;
  text: string;
  source: NoteSource;
  rank: number;
  status: "active" | "superseded" | "held" | "proposed" | "rejected";
  by?: string;
  agent?: string | null;
}

export interface MemoryConflict {
  id: string;
  customer: string;
  note_a: string;
  note_b: string;
  status: "open" | "auto" | "resolved";
  reason: string;
  winner?: string | null;
  a?: MemoryNote | null;
  b?: MemoryNote | null;
}

export interface MemoryState {
  customers?: { name: string; notes: MemoryNote[] }[];
  lessons?: MemoryNote[];
  conflicts?: MemoryConflict[];
  topics?: string[];
  tiles?: { active: number; learned_today: number; lessons_waiting: number; conflicts_open: number; conflicts_settled: number };
  error?: string;
}

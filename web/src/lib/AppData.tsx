import { createContext, useContext, type ReactNode } from "react";
import { api } from "../api/client";
import type { MemoryState, State } from "../api/types";
import { usePoll } from "./usePoll";

interface AppData {
  state: State | null;
  memory: MemoryState | null;
  /** The server could not be reached at all (not the same as MongoDB or ERPNext being down). */
  offline: boolean;
  refresh: () => Promise<void>;
}

const Ctx = createContext<AppData | null>(null);

/** One shared poll of the dashboard API for every app page, so the sidebar badge and the pages agree. */
export function AppDataProvider({ children }: { children: ReactNode }) {
  const s = usePoll(api.state, 3000);
  const m = usePoll(api.memory, 6000);
  const refresh = async () => {
    await Promise.all([s.refresh(), m.refresh()]);
  };
  return <Ctx.Provider value={{ state: s.data, memory: m.data, offline: s.error !== null && s.data === null, refresh }}>{children}</Ctx.Provider>;
}

export function useAppData(): AppData {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAppData outside AppDataProvider");
  return v;
}

export const openQueue = (s: State | null) => (s?.queue ?? []).filter((q) => q.status === "open");

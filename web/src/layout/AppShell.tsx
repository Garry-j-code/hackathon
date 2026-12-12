import { Outlet } from "react-router-dom";
import { Banner } from "../components/ui";
import { AppDataProvider, useAppData } from "../lib/AppData";
import { Sidebar } from "./Sidebar";

function Body() {
  const { state, offline } = useAppData();
  return (
    <div className="app">
      <Sidebar />
      <main className="main">
        {offline && <Banner>Can’t reach the dashboard server. Start it with <code>python -m ar.dashboard</code>.</Banner>}
        {state?.error && <Banner>{state.error}</Banner>}
        {state?.erp_error && <Banner>ERPNext: {state.erp_error}</Banner>}
        <Outlet />
      </main>
    </div>
  );
}

export function AppShell() {
  return (
    <AppDataProvider>
      <Body />
    </AppDataProvider>
  );
}

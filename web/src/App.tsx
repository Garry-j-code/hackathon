import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./layout/AppShell";
import { EmailDetail } from "./pages/app/EmailDetail";
import { Emails } from "./pages/app/Emails";
import { Invoices } from "./pages/app/Invoices";
import { Memory } from "./pages/app/Memory";
import { Overview } from "./pages/app/Overview";
import { Queue } from "./pages/app/Queue";
import { Landing } from "./pages/landing/Landing";

export function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/app" element={<AppShell />}>
        <Route index element={<Overview />} />
        <Route path="emails" element={<Emails />} />
        <Route path="emails/:key" element={<EmailDetail />} />
        <Route path="queue" element={<Queue />} />
        <Route path="memory" element={<Memory />} />
        <Route path="invoices" element={<Invoices />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

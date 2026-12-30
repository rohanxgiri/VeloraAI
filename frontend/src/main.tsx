import "@fontsource-variable/inter";
import "./styles.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes, useParams } from "react-router";
import { CaseDocuments, CaseEvidence, CaseLayout, CaseOverview, CaseReports, CaseStage } from "./cases";
import { ClientDetail, ClientDirectory } from "./clients";
import { Dashboard } from "./dashboard";
import { ActivityPage, CaseAssistant, CaseIndex, NotFound, SettingsPage } from "./pages";
import { SessionGate } from "./session";
import { Shell } from "./shell";

function CaseRoute() {
  const { caseId } = useParams();
  return <CaseLayout key={caseId} />;
}

function ClientRoute() {
  const { clientId } = useParams();
  return <ClientDetail key={clientId} />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <SessionGate>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Dashboard />} />
            <Route path="clients" element={<ClientDirectory />} />
            <Route path="clients/:clientId" element={<ClientRoute />} />
            <Route path="tax" element={<CaseIndex key="tax" kind="tax" />} />
            <Route path="documents" element={<CaseIndex key="documents" kind="documents" />} />
            <Route path="reports" element={<CaseIndex key="reports" kind="reports" />} />
            <Route path="assistant" element={<CaseIndex key="assistant" kind="assistant" />} />
            <Route path="activity" element={<ActivityPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="cases/:caseId" element={<CaseRoute />}>
              <Route index element={<CaseOverview />} />
              <Route path="documents" element={<CaseDocuments />} />
              <Route path="evidence" element={<CaseEvidence />} />
              <Route path="reconciliation" element={<CaseStage kind="reconciliation" />} />
              <Route path="computation" element={<CaseStage kind="computation" />} />
              <Route path="return" element={<CaseStage kind="return" />} />
              <Route path="reports" element={<CaseReports />} />
              <Route path="assistant" element={<CaseAssistant />} />
            </Route>
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </SessionGate>
    </BrowserRouter>
  </StrictMode>,
);

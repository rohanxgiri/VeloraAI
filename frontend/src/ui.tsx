import { AlertCircle, ArrowLeft, ArrowRight, ChevronLeft, ChevronRight, Inbox, LoaderCircle } from "lucide-react";
import { useEffect, useId, useRef } from "react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";
import { Link } from "react-router";
import { ApiError } from "./api/client";
import type { Case } from "./api/client";

export type Tone = "neutral" | "green" | "amber" | "red" | "blue" | "violet";

export const stages: Record<Case["stage"], { label: string; action: string; tone: Tone; tab: string; priority: number }> = {
  STALE: { label: "Superseded inputs", action: "Review changed inputs", tone: "red", tab: "", priority: 0 },
  RECONCILE_CONFLICTS: { label: "Financial conflicts", action: "Inspect conflicts", tone: "red", tab: "reconciliation", priority: 1 },
  REVIEW_RETURN: { label: "Return review", action: "View return draft", tone: "violet", tab: "return", priority: 2 },
  REVIEW_COMPUTATION: { label: "Computation review", action: "View computation", tone: "blue", tab: "computation", priority: 3 },
  VERIFY_EVIDENCE: { label: "Evidence review", action: "Review evidence", tone: "blue", tab: "evidence", priority: 4 },
  COLLECT_DOCUMENTS: { label: "Missing documents", action: "View checklist", tone: "amber", tab: "evidence", priority: 5 },
  NEEDS_INFORMATION: { label: "Information needed", action: "View case profile", tone: "amber", tab: "", priority: 6 },
  READY_FOR_CA: { label: "Ready for CA", action: "Open case", tone: "neutral", tab: "", priority: 7 },
  INTERNAL_FINALIZED: { label: "Finalized internally", action: "View report", tone: "green", tab: "reports", priority: 8 },
};

const labels: Record<string, string> = {
  EVIDENCE_READY_FOR_CA: "Evidence ready",
  CA_VERIFIED: "CA verified",
  NEEDS_REVIEW: "Needs review",
  APPLICABILITY_UNKNOWN: "Applicability unknown",
  NOT_APPLICABLE: "Not applicable",
  ACCEPTED_ALTERNATIVE: "Accepted alternative",
  AWAITING_CA_REVIEW: "Awaiting CA review",
  NOT_RUN: "Not run",
  NOT_GENERATED: "Not generated",
  FINALIZED: "Finalized internally",
  FORM_16: "Form 16",
  FORM_16A: "Form 16A",
  FORM_26AS: "Form 26AS",
  AIS: "AIS",
  OCR_REQUIRED: "OCR required",
  OCR_PENDING: "OCR pending",
  RECONCILIATION_REVIEW: "Reconciliation needs review",
  CASE_CREATED: "Case created",
  PROFILE_UPDATED: "Case profile updated",
  DOCUMENT_PROCESSED: "Document processed",
  RECONCILIATION_REBUILT: "Financial profile refreshed",
  RETURN_CA_DECISION: "Return CA decision",
  TAX_CA_ACTION: "Tax review required",
  CA_REVIEW_REQUIRED: "CA review required",
};

export function label(value?: string | null) {
  if (!value) return "Not started";
  return labels[value] ?? value[0]?.toUpperCase() + value.slice(1).toLowerCase().replaceAll("_", " ");
}

export function formatAmount(value: string | null) {
  const match = value?.match(/^(-?)(\d+)(?:\.(\d{1,2}))?$/);
  if (!match?.[2]) return "—";
  const grouped = new Intl.NumberFormat("en-IN").format(BigInt(match[2]));
  return `${match[1]}₹${grouped}.${(match[3] ?? "").padEnd(2, "0")}`;
}
export const formatDate = (value: string) =>
  new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" }).format(new Date(value));
export const formatTime = (value: string) =>
  new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }).format(new Date(value));
export const casePath = (id: string, tab = "") => `/cases/${id}${tab ? `/${tab}` : ""}`;
export const clientPath = (id: string) => `/clients/${encodeURIComponent(id)}`;

export function Button({ children, variant = "secondary", className = "", type = "button", ...props }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" }) {
  return <button type={type} className={`button button-${variant} ${className}`} {...props}>{children}</button>;
}

export function TextInput(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`field ${props.className ?? ""}`} />;
}

export function Status({ children, tone = "neutral" }: { children: ReactNode; tone?: Tone }) {
  return <span className={`status status-${tone}`}><span aria-hidden="true" />{children}</span>;
}

export function CaseStatus({ stage }: { stage: Case["stage"] }) {
  return <Status tone={stages[stage].tone}>{stages[stage].label}</Status>;
}

export function Avatar({ name }: { name: string }) {
  const initials = name.trim().split(/[\s_-]+/).slice(0, 2).map((word) => word[0]).join("").toUpperCase();
  return <span className="avatar" aria-hidden="true">{initials || "CA"}</span>;
}

export function PageHeading({ title, description, action, children }: {
  title: string; description?: string; action?: ReactNode; children?: ReactNode;
}) {
  return <header className="page-heading">
    <div>{children}<h1>{title}</h1>{description && <p>{description}</p>}</div>
    {action && <div className="heading-actions">{action}</div>}
  </header>;
}

export function Section({ title, subtitle, action, children, className = "" }: {
  title: string; subtitle?: string; action?: ReactNode; children: ReactNode; className?: string;
}) {
  return <section className={`section ${className}`}>
    <div className="section-heading"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</div>
    {children}
  </section>;
}

export function Empty({ title, description, action }: { title: string; description?: string; action?: ReactNode }) {
  return <div className="empty"><span className="state-icon"><Inbox size={19} /></span><h3>{title}</h3>
    {description && <p>{description}</p>}{action}</div>;
}

export function Skeleton({ rows = 4 }: { rows?: number }) {
  return <div className="skeleton" role="status" aria-label="Loading workspace data">
    <span className="sr-only">Loading workspace data</span>
    {Array.from({ length: rows }, (_, index) => <span className="skeleton-line" key={index} />)}
  </div>;
}

export function ErrorState({ error, retry, compact = false }: { error: Error; retry?: () => void; compact?: boolean }) {
  const permission = error instanceof ApiError && (error.status === 403 || error.status === 404);
  const message = error instanceof ApiError ? error.message : "Something interrupted the workspace. Try again.";
  return <div className={compact ? "inline-error" : "error-state"} role="alert">
    <AlertCircle size={19} aria-hidden="true" />
    <div><strong>{permission ? "Access unavailable" : "Request interrupted"}</strong><p>{message}</p></div>
    {permission ? !compact && <Link to="/" className="button button-secondary"><ArrowLeft size={16} /> Overview</Link>
      : retry && <Button onClick={retry}>Retry</Button>}
  </div>;
}

export function FormError({ error, conflict }: { error: Error | null; conflict?: string }) {
  if (!error) return null;
  const message = error instanceof ApiError ? error.message : "This action could not be completed.";
  return <p className="form-error" role="alert"><AlertCircle size={16} aria-hidden="true" />
    {conflict && error instanceof ApiError && error.status === 409 ? conflict : message}</p>;
}

export function Dialog({ title, close, children, drawer = false }: {
  title: string; close: () => void; children: ReactNode; drawer?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    const previous = document.activeElement;
    element.showModal();
    element.querySelector<HTMLElement>("input, select, textarea")?.focus();
    return () => {
      element.close();
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus();
    };
  }, []);
  return <dialog ref={dialog} className={drawer ? "drawer" : "dialog"} aria-labelledby={titleId}
    onCancel={(event) => { event.preventDefault(); close(); }}>
    <div className="dialog-heading"><h2 id={titleId}>{title}</h2><Button onClick={close} variant="ghost">Close</Button></div>
    <div className="dialog-body">{children}</div>
  </dialog>;
}

export function DataTable({ name, headers, children, className = "" }: {
  name: string; headers: string[]; children: ReactNode; className?: string;
}) {
  return <div className={`table-scroll ${className}`} tabIndex={0} role="region" aria-label={name}>
    <table><caption className="sr-only">{name}</caption>
      <thead><tr>{headers.map((header) => <th scope="col" key={header}>{header}</th>)}</tr></thead>
      <tbody>{children}</tbody>
    </table>
  </div>;
}

export function Pagination({ offset, next, setOffset, step = 30 }: {
  offset: number; next: number | null; setOffset: (offset: number) => void; step?: number;
}) {
  if (offset === 0 && next === null) return null;
  return <nav className="pagination" aria-label="Results pages">
    <Button disabled={!offset} onClick={() => setOffset(Math.max(0, offset - step))}><ChevronLeft size={16} /> Previous</Button>
    <span>Page {Math.floor(offset / step) + 1}</span>
    <Button disabled={next === null} onClick={() => { if (next !== null) setOffset(next); }}>Next <ChevronRight size={16} /></Button>
  </nav>;
}

export function CaseTable({ cases, queue = false, tab = "" }: { cases: Case[]; queue?: boolean; tab?: string }) {
  return <><DataTable className="desktop-case-table" name={queue ? "Prioritized work queue" : "Tax cases"}
    headers={["Client", "Assessment year", "Status", queue ? "Next action" : "Case"]}>
    {cases.map((row) => <tr key={row.id}>
      <th scope="row"><Link className="client-link" to={casePath(row.id)}><Avatar name={row.client_name} />
        <span><strong>{row.client_name}</strong><small>{row.target_form}</small></span></Link></th>
      <td className="numeric">AY {row.assessment_year}</td><td><CaseStatus stage={row.stage} /></td>
      <td><Link className="table-action" to={casePath(row.id, queue ? stages[row.stage].tab : tab)}>
        {queue ? stages[row.stage].action : "Open case"}<ArrowRight size={15} aria-hidden="true" /></Link></td>
    </tr>)}
  </DataTable>
  <ul className="mobile-case-list" aria-label={queue ? "Prioritized work queue" : "Tax cases"}>
    {cases.map((row) => <li key={row.id}>
      <Link className="client-link" to={casePath(row.id)}><Avatar name={row.client_name} />
        <span><strong>{row.client_name}</strong><small>{row.target_form} · AY {row.assessment_year}</small></span></Link>
      <CaseStatus stage={row.stage} />
      <Link className="table-action" to={casePath(row.id, queue ? stages[row.stage].tab : tab)}>
        {queue ? stages[row.stage].action : "Open case"} <ArrowRight size={15} aria-hidden="true" /></Link>
    </li>)}
  </ul></>;
}

export function Pending({ children }: { children: ReactNode }) {
  return <><LoaderCircle className="spinning" size={16} aria-hidden="true" />{children}</>;
}

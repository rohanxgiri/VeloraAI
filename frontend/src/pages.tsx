import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, LogOut, Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link, useOutletContext, useSearchParams } from "react-router";
import { ActivityList } from "./activity";
import type { CaseDetail } from "./api/client";
import { useWorkspace } from "./session";
import {
  Avatar, Button, CaseTable, Empty, ErrorState, FormError, PageHeading, Pagination,
  Pending, Section, Skeleton, Status, label,
} from "./ui";

const caseViews = {
  tax: ["Tax workspace", "Track readiness across assessment years and open the next case to review.", ""],
  documents: ["Documents", "Open an assigned case to see its files and processing status.", "documents"],
  reports: ["Reports", "Open a case to inspect its available internal return PDFs.", "reports"],
  assistant: ["AI assistant", "Choose the case you want to ask about.", "assistant"],
} as const;

export function CaseIndex({ kind }: { kind: keyof typeof caseViews }) {
  const { api } = useWorkspace();
  const [offset, setOffset] = useState(0);
  const [filter, setFilter] = useState("all");
  const query = useQuery({ queryKey: ["cases", undefined, offset, 25], queryFn: ({ signal }) => api.cases(undefined, offset, 25, signal) });
  const [title, description, tab] = caseViews[kind];
  const cases = query.data?.items.filter((row) => {
    if (filter === "attention") return row.stage !== "INTERNAL_FINALIZED" && row.stage !== "READY_FOR_CA";
    if (filter === "finalized") return row.stage === "INTERNAL_FINALIZED";
    return true;
  }) ?? [];

  return <>
    <PageHeading title={title} description={description} action={kind === "tax" &&
      <Link to="/clients" className="button button-primary">Open clients <ArrowRight size={16} /></Link>} />
    <Section title="Assigned cases" action={kind === "tax" && <select className="field" aria-label="Filter this page by case status"
      value={filter} onChange={(event) => setFilter(event.target.value)}>
      <option value="all">All statuses</option><option value="attention">Needs attention</option><option value="finalized">Finalized internally</option>
    </select>}>
      {query.isPending ? <Skeleton /> : query.isError ? <ErrorState error={query.error} retry={query.refetch} />
        : cases.length ? <CaseTable cases={cases} tab={tab} /> :
          <Empty title={filter === "all" ? "No assigned cases yet" : "No matching cases on this page"}
            description={filter === "all" ? "Create an assessment year case from a client record." : "Switch the status filter or change pages."} />}
      {query.data && <Pagination offset={offset} next={query.data.next_offset} setOffset={setOffset} step={25} />}
    </Section>
  </>;
}

function citationLabel(citation: Record<string, unknown>, index: number) {
  const source = typeof citation.heading === "string" ? citation.heading :
    typeof citation.kind === "string" ? label(citation.kind) :
      typeof citation.space === "string" ? label(citation.space) : "Case source";
  const page = typeof citation.page === "number" ? `, page ${citation.page}` : "";
  return `[${index + 1}] ${source}${page}`;
}

export function CaseAssistant() {
  const { id, assessment_year } = useOutletContext<CaseDetail>();
  const { api } = useWorkspace();
  const controller = useRef<AbortController | null>(null);
  const [question, setQuestion] = useState("");
  const [space, setSpace] = useState<"CASE" | "OFFICIAL">("CASE");
  useEffect(() => () => controller.current?.abort(), [id]);
  const userQuery = useMutation({
    mutationFn: (input: { question: string; space: "CASE" | "OFFICIAL"; signal: AbortSignal }) =>
      api.ask(id, input.question, input.space, input.signal),
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = question.trim();
    if (text.length < 3 || userQuery.isPending) return;
    controller.current?.abort();
    controller.current = new AbortController();
    userQuery.mutate({ question: text, space, signal: controller.current.signal });
  }
  return <Section title="Case assistant" subtitle={`Read only answers using the sources available for AY ${assessment_year}.`}>
    <form className="form-stack assistant-form" onSubmit={submit}>
      <label>Sources<select className="field" value={space} onChange={(event) => setSpace(event.target.value === "OFFICIAL" ? "OFFICIAL" : "CASE")}>
        <option value="CASE">Case evidence</option><option value="OFFICIAL">Official guidance</option>
      </select></label>
      <label>Question<textarea className="field" value={question} required minLength={3} maxLength={700}
        placeholder="What evidence is missing in this case?" onChange={(event) => setQuestion(event.target.value)} /></label>
      <Button variant="primary" type="submit" disabled={userQuery.isPending || question.trim().length < 3}>
        {userQuery.isPending ? <Pending>Checking sources</Pending> : <><Sparkles size={16} /> Ask assistant</>}
      </Button>
      <FormError error={userQuery.error} />
      {userQuery.data && <article className="assistant-answer" aria-live="polite">
        <Status tone={userQuery.data.status === "ANSWERED" ? "green" : "amber"}>{label(userQuery.data.status)}</Status>
        <p>{userQuery.data.answer}</p>
        {userQuery.data.citations.length > 0 && <><h3>Sources</h3>
          <ul>{userQuery.data.citations.map((citation, index) => <li key={index}>{citationLabel(citation, index)}</li>)}</ul></>}
      </article>}
    </form>
  </Section>;
}

export function ActivityPage() {
  const [params, setParams] = useSearchParams();
  const kind = params.get("view") === "notifications" ? "NOTIFICATIONS" : "AUDIT";
  return <>
    <PageHeading title="Activity" description="Review case events and outstanding notifications." />
    <Section title={kind === "AUDIT" ? "Audit activity" : "Open notifications"}
      action={<div className="filter-tabs activity-tabs" role="group" aria-label="Activity type">
        <Button aria-pressed={kind === "AUDIT"} onClick={() => setParams({})}>Audit</Button>
        <Button aria-pressed={kind === "NOTIFICATIONS"} onClick={() => setParams({ view: "notifications" })}>Notifications</Button>
      </div>}>
      <ActivityList key={kind} kind={kind} />
    </Section>
  </>;
}

export function SettingsPage() {
  const { principal, logout } = useWorkspace();
  return <>
    <PageHeading title="Settings" description="Manage access to this local workspace." />
    <Section title="Account" action={<Button onClick={logout}><LogOut size={16} /> Sign out</Button>}>
      <div className="account-summary settings-account"><Avatar name={principal.id} />
        <div><strong>{principal.id}</strong><p>Chartered Accountant</p></div></div>
      <dl className="facts"><div><dt>Environment</dt><dd>Local development</dd></div>
        <div><dt>Data</dt><dd>Synthetic only</dd></div></dl>
    </Section>
  </>;
}

export function NotFound() {
  return <><PageHeading title="Page unavailable" /><Empty title="This route could not be found"
    action={<Link className="button button-primary" to="/">Back to overview</Link>} /></>;
}

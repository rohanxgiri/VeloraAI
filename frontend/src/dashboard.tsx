import { useQuery } from "@tanstack/react-query";
import { ArrowRight, CircleAlert, ClipboardCheck, FolderOpen, Users } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { ActivityList } from "./activity";
import type { Case } from "./api/client";
import { NewClientButton } from "./clients";
import { useWorkspace } from "./session";
import { CaseTable, Empty, ErrorState, PageHeading, Section, Skeleton, stages } from "./ui";

const filters = [
  ["All", (_row: Case) => true],
  ["Collection", (row: Case) => ["COLLECT_DOCUMENTS", "NEEDS_INFORMATION"].includes(row.stage)],
  ["CA review", (row: Case) => ["VERIFY_EVIDENCE", "RECONCILE_CONFLICTS", "REVIEW_COMPUTATION", "REVIEW_RETURN", "STALE"].includes(row.stage)],
] as const;

export function Dashboard() {
  const { api } = useWorkspace();
  const [filter, setFilter] = useState<(typeof filters)[number][0]>("All");
  const counts = useQuery({ queryKey: ["counts"], queryFn: ({ signal }) => api.counts(signal) });
  const cases = useQuery({ queryKey: ["cases", undefined, 0, 50], queryFn: ({ signal }) => api.cases(undefined, 0, 50, signal) });
  const recent = cases.data?.items ?? [];
  const queue = recent.filter((row) => row.stage !== "INTERNAL_FINALIZED" && row.stage !== "READY_FOR_CA")
    .sort((left, right) => stages[left.stage].priority - stages[right.stage].priority);
  const finalized = recent.filter((row) => row.stage === "INTERNAL_FINALIZED").length;
  const filtered = queue.filter(filters.find(([key]) => key === filter)![1]);
  const overview = [
    { label: "Clients", value: counts.data?.clients, icon: Users, tone: "green", to: "/clients" },
    { label: "Tax cases", value: counts.data?.cases, icon: FolderOpen, tone: "blue", to: "/tax" },
    { label: "Needs attention", value: cases.data ? queue.length : undefined, icon: CircleAlert, tone: "amber", to: "#work-queue" },
    { label: "Finalized internally", value: cases.data ? finalized : undefined, icon: ClipboardCheck, tone: "green", to: "/reports" },
  ];

  return <>
    <PageHeading title="Practice overview" description="Track case readiness and pick up the work that needs your attention."
      action={<NewClientButton />} />
    <div className="metrics" aria-label="Workspace summary">
      {overview.map(({ label, value, icon: Icon, tone, to }) => <div className="metric" key={label}>
        <span className={`metric-icon status-${tone}`}><Icon size={19} strokeWidth={1.8} /></span>
        <div><span className="metric-value">{value ?? "—"}</span><span className="metric-label">{label}</span></div>
        {to.startsWith("#") ? <a href={to} className="metric-link" aria-label="Go to work queue"><ArrowRight size={15} /></a> :
          <Link to={to} className="metric-link" aria-label={`View ${label.toLowerCase()}`}><ArrowRight size={15} /></Link>}
      </div>)}
    </div>
    {counts.isError && <ErrorState error={counts.error} retry={counts.refetch} compact />}
    {cases.data?.next_offset !== null && cases.data && <p className="coverage-note">Attention and finalized totals cover the 50 most recent cases.</p>}
    <div className="dashboard-grid">
      <div className="dashboard-main">
        <div id="work-queue">
          <Section title="Work queue" subtitle="Prioritized by the next case action.">
            <div className="filter-tabs" role="group" aria-label="Filter work queue">
              {filters.map(([name, match]) => <button type="button" className={filter === name ? "active" : ""}
                key={name} onClick={() => setFilter(name)} aria-pressed={filter === name}>{name}
                {cases.data && <span>{queue.filter(match).length}</span>}</button>)}
            </div>
            {cases.isPending ? <Skeleton /> : cases.isError ? <ErrorState error={cases.error} retry={cases.refetch} />
              : filtered.length ? <CaseTable cases={filtered.slice(0, 6)} queue />
                : <Empty title="No cases in this queue" description={recent.length ? "Switch filters or open the tax workspace to view other cases." : "Case actions will appear after you create a tax case."} />}
            {filtered.length > 6 && <div className="section-footer"><Link className="text-link" to="/tax">View all tax cases <ArrowRight size={15} /></Link></div>}
          </Section>
        </div>
        <Section title="Recent cases" action={<Link className="text-link" to="/tax">View all <ArrowRight size={15} /></Link>}>
          {cases.isPending ? <Skeleton rows={3} /> : cases.isError ? <ErrorState error={cases.error} retry={cases.refetch} />
            : recent.length ? <CaseTable cases={recent.slice(0, 4)} />
              : <Empty title="No tax cases yet" action={<Link className="text-link" to="/clients">Open clients <ArrowRight size={15} /></Link>} />}
        </Section>
      </div>
      <aside className="dashboard-side" aria-label="Notifications and activity">
        <Section title="Notifications" action={<Link className="text-link" to="/activity?view=notifications">View all <ArrowRight size={14} /></Link>}>
          <ActivityList kind="NOTIFICATIONS" compact />
        </Section>
        <Section title="Recent activity" action={<Link className="text-link" to="/activity">View all <ArrowRight size={14} /></Link>}>
          <ActivityList kind="AUDIT" compact />
        </Section>
      </aside>
    </div>
  </>;
}

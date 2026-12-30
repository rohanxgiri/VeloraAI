import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Download, Pencil, Sparkles } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";
import { Link, NavLink, Outlet, useOutletContext, useParams } from "react-router";
import { ActivityList } from "./activity";
import { ApiError } from "./api/client";
import type { CaseDetail, Profile, ProfileUpdate } from "./api/client";
import { useWorkspace } from "./session";
import {
  Button, CaseStatus, DataTable, Dialog, Empty, ErrorState, FormError, PageHeading, Pagination,
  Pending, Section, Skeleton, Status, casePath, clientPath, formatDate, label,
} from "./ui";

const tabs = [
  ["", "Overview"], ["documents", "Documents"], ["evidence", "Evidence verification"],
  ["reconciliation", "Financial reconciliation"], ["computation", "Tax computation"],
  ["return", "Return draft"], ["reports", "Reports and activity"],
] as const;

const profileFields: Array<[keyof Profile, string]> = [
  ["resident_individual", "Resident individual"], ["salary", "Salary income"],
  ["interest", "Bank interest"], ["tax_credits", "Tax credits"], ["business", "Business or professional income"],
  ["presumptive_eligible", "Presumptive eligibility confirmed"], ["unsupported_income", "Income outside the supported scope"],
];

function Workflow({ data }: { data: CaseDetail }) {
  const items = [
    ["Evidence", label(data.evidence_status), "evidence", data.evidence_status === "EVIDENCE_READY_FOR_CA"],
    ["Reconciliation", label(data.reconciliation_status), "reconciliation", data.reconciliation_status === "RECONCILED"],
    ["Computation", label(data.computation_status), "computation", data.computation_status === "APPROVED"],
    ["Internal return", label(data.return_status), "return", data.return_status === "FINALIZED" && !data.stale],
  ] as const;
  return <ol className="workflow" aria-label="Case workflow">
    {items.map(([title, value, tab, complete]) => <li key={tab}>
      <Link to={casePath(data.id, tab)}><span className={complete ? "workflow-dot complete" : "workflow-dot"} />
        <span><strong>{title}</strong><small>{value}</small></span></Link>
    </li>)}
  </ol>;
}

export function CaseLayout() {
  const { caseId = "" } = useParams();
  const { api } = useWorkspace();
  const query = useQuery({ queryKey: ["case", caseId], queryFn: ({ signal }) => api.case(caseId, signal) });
  if (query.isPending) return <Skeleton />;
  if (query.isError) return <ErrorState error={query.error} retry={query.refetch} />;
  const data = query.data;
  return <>
    <PageHeading title={data.client_name} action={
      <Link className="button button-secondary" to={casePath(data.id, "assistant")}><Sparkles size={17} /> Ask about case</Link>
    }>
      <Link className="text-link back-link" to={clientPath(data.client_id)}>Client details <ArrowUpRight size={14} /></Link>
    </PageHeading>
    <div className="case-context"><strong>AY {data.assessment_year}</strong><span>{data.target_form}</span>
      <CaseStatus stage={data.stage} /><span>{data.finding_count} {data.finding_count === 1 ? "finding" : "findings"}</span></div>
    {data.stale && <div className="notice" role="status">Upstream inputs changed. Previous reviews remain in history. Review the current inputs before generating a new version.</div>}
    <Workflow data={data} />
    <nav className="case-tabs" aria-label="Case navigation">
      {tabs.map(([tab, text]) => <NavLink end to={casePath(data.id, tab)} key={tab}>{text}</NavLink>)}
    </nav>
    <Outlet context={data} />
  </>;
}

function ProfileForm({ data, close }: { data: CaseDetail; close: () => void }) {
  const { api } = useWorkspace();
  const cache = useQueryClient();
  const [original, setOriginal] = useState(data);
  const [facts, setFacts] = useState(data.profile);
  const [reloading, setReloading] = useState(false);
  const [reloadError, setReloadError] = useState<Error | null>(null);
  const mutation = useMutation({
    mutationFn: (body: ProfileUpdate) => api.profile(data.id, body),
    onSuccess: (result) => {
      cache.setQueryData(["case", result.id], result);
      void cache.invalidateQueries({ queryKey: ["cases"] });
      void cache.invalidateQueries({ queryKey: ["activity"] });
      void cache.invalidateQueries({ queryKey: ["drafts", result.id] });
      close();
    },
  });
  const conflict = mutation.error instanceof ApiError && mutation.error.status === 409;
  const changes = Object.fromEntries(profileFields.filter(([key]) => facts[key] !== original.profile[key])
    .map(([key]) => [key, facts[key]])) as Profile;

  async function reload() {
    setReloading(true);
    setReloadError(null);
    try {
      const latest = await cache.fetchQuery({ queryKey: ["case", data.id],
        queryFn: ({ signal }) => api.case(data.id, signal), staleTime: 0 });
      setOriginal(latest);
      setFacts(latest.profile);
      mutation.reset();
    } catch (error) {
      setReloadError(error instanceof Error ? error : new Error());
    } finally {
      setReloading(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (Object.keys(changes).length && !conflict) mutation.mutate({ ...changes, expected_revision: original.profile_revision });
  }
  return <Dialog title="Edit case facts" close={close}>
    <form className="form-stack" onSubmit={submit}>
      <p className="muted">Revision {original.profile_revision}. Leave unknown facts undecided until confirmed.</p>
      <div className="profile-fields">{profileFields.map(([key, name]) => <label key={key}>{name}
        <select className="field" value={facts[key] == null ? "unknown" : facts[key] ? "yes" : "no"}
          onChange={(event) => setFacts({ ...facts, [key]: event.target.value === "unknown" ? null : event.target.value === "yes" })}>
          <option value="unknown">Unknown</option><option value="yes">Yes</option><option value="no">No</option>
        </select></label>)}</div>
      <FormError error={mutation.error} conflict="Another session updated this profile. Reload the latest revision and reapply your changes." />
      <FormError error={reloadError} />
      <div className="dialog-actions"><Button onClick={close}>Cancel</Button>
        {conflict ? <Button onClick={() => void reload()} disabled={reloading}>{reloading ? <Pending>Reloading</Pending> : "Reload profile"}</Button>
          : <Button variant="primary" type="submit" disabled={mutation.isPending || !Object.keys(changes).length}>
            {mutation.isPending ? <Pending>Saving changes</Pending> : "Save changes"}</Button>}
      </div>
    </form>
  </Dialog>;
}

export function CaseOverview() {
  const data = useOutletContext<CaseDetail>();
  const [edit, setEdit] = useState(false);
  return <>
    <div className="case-grid">
      <Section title="Readiness findings" subtitle="Current evidence and eligibility checks from the API." action={
        <Status tone={data.findings.length ? "amber" : "green"}>{data.findings.length ? `${data.findings.length} open` : "No open findings"}</Status>
      }>
        {data.findings.length ? <ul className="finding-list">
          {data.findings.map(({ code, message }, index) => <li key={`${code}-${index}`}><strong>{label(code)}</strong><p>{message}</p></li>)}
        </ul> : <Empty title="No open readiness findings" />}
      </Section>
      <Section title="Case facts" action={<Button variant="ghost" onClick={() => setEdit(true)}><Pencil size={15} /> Edit facts</Button>}>
        <dl className="facts">{profileFields.map(([key, name]) => <div key={key}><dt>{name}</dt>
          <dd>{data.profile[key] == null ? "Unknown" : data.profile[key] ? "Yes" : "No"}</dd></div>)}</dl>
      </Section>
      <Section title="Document summary" action={<Link className="text-link" to={casePath(data.id, "documents")}>View documents <ArrowUpRight size={14} /></Link>}>
        <dl className="facts"><div><dt>Documents received</dt><dd>{data.document_count}</dd></div>
          <div><dt>Require CA attention</dt><dd>{data.pending_documents}</dd></div></dl>
      </Section>
      <Section title="Case activity" action={<Link className="text-link" to={casePath(data.id, "reports")}>View activity <ArrowUpRight size={14} /></Link>}>
        <ActivityList kind="AUDIT" caseId={data.id} compact />
      </Section>
    </div>
    {edit && <ProfileForm data={data} close={() => setEdit(false)} />}
  </>;
}

export function CaseDocuments() {
  const { id } = useOutletContext<CaseDetail>();
  const { api } = useWorkspace();
  const [offset, setOffset] = useState(0);
  const query = useQuery({ queryKey: ["documents", id, offset], queryFn: ({ signal }) => api.documents(id, offset, signal) });
  return <Section title="Case documents" subtitle="Processing and review status for the PDFs in this case.">
    {query.isPending ? <Skeleton /> : query.isError ? <ErrorState error={query.error} retry={query.refetch} />
      : query.data.items.length ? <DataTable name="Case documents" headers={["Document", "Classification", "Assessment year", "Review status", "Received"]}>
        {query.data.items.map((doc) => <tr key={doc.id}>
          <th scope="row" className="wrap-cell">{doc.original_name}</th><td>{label(doc.kind)}</td>
          <td>{doc.assessment_year ?? "Unknown"}</td><td><Status tone={doc.status === "CA_VERIFIED" ? "green" : doc.status === "FAILED" ? "red" : "amber"}>
            {label(doc.status)}</Status></td><td>{formatDate(doc.created_at)}</td>
        </tr>)}
      </DataTable> : <Empty title="No documents received" description="Processed PDFs will appear here when added to this case." />}
    {query.data && <Pagination offset={offset} next={query.data.next_offset} setOffset={setOffset} step={50} />}
  </Section>;
}

export function CaseEvidence() {
  const data = useOutletContext<CaseDetail>();
  return <Section title="Evidence checklist" subtitle="The applicable requirements and verification states for this case.">
    {data.checklist.length ? <DataTable name="Evidence checklist" headers={["Evidence", "Status"]}>
      {data.checklist.map((item) => <tr key={item.key}><th scope="row">{item.label}</th>
        <td><Status tone={["VERIFIED", "ACCEPTED_ALTERNATIVE"].includes(item.status) ? "green" : item.status === "NOT_APPLICABLE" ? "neutral" : "amber"}>
          {label(item.status)}</Status></td></tr>)}
    </DataTable> : <Empty title="No checklist entries" />}
  </Section>;
}

export function CaseStage({ kind }: { kind: "reconciliation" | "computation" | "return" }) {
  const data = useOutletContext<CaseDetail>();
  const items = {
    reconciliation: ["Financial reconciliation", data.reconciliation_status, `${data.conflict_count} unresolved findings`],
    computation: ["Eligibility and tax computation", data.computation_status, `Assessment year ${data.assessment_year}`],
    return: ["Internal return draft", data.return_status, data.draft_id ? "A draft exists for this case." : "No draft has been generated."],
  } as const;
  const [title, status, detail] = items[kind];
  return <>
    <Section title={title} subtitle="Current state from the case workflow.">
      <dl className="facts"><div><dt>Status</dt><dd>{label(status)}</dd></div>
        <div><dt>Summary</dt><dd>{detail}</dd></div></dl>
      <div className="section-footer"><Link to={casePath(data.id, kind === "return" ? "reports" : "")} className="text-link">
        {kind === "return" ? "View reports and activity" : "View case findings"} <ArrowUpRight size={15} /></Link></div>
    </Section>
    <p className="coverage-note">Detailed review controls are planned for the next milestone.</p>
  </>;
}

export function CaseReports() {
  const { id } = useOutletContext<CaseDetail>();
  const { api } = useWorkspace();
  const [offset, setOffset] = useState(0);
  const query = useQuery({ queryKey: ["drafts", id, offset], queryFn: ({ signal }) => api.drafts(id, offset, signal) });
  const download = useMutation({
    mutationFn: async ({ draftId, version }: { draftId: string; version: number }) => {
      const blob = await api.report(id, draftId, false);
      if (blob.type !== "application/pdf") throw new ApiError(0);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `velora-internal-return-v${version}.pdf`;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
  });
  return <div className="stack">
    <Section title="Internal return reports" subtitle="Download an internal PDF for an available draft version.">
      {query.isPending ? <Skeleton /> : query.isError ? <ErrorState error={query.error} retry={query.refetch} />
        : query.data.items.length ? <DataTable name="Internal return reports" headers={["Version", "Status", "Created", "Report"]}>
          {query.data.items.map((draft) => <tr key={draft.id}>
            <th scope="row">Version {draft.version}</th>
            <td><Status tone={draft.stale ? "amber" : draft.status === "FINALIZED" ? "green" : "neutral"}>{label(draft.status)}</Status>
              {draft.stale && <small className="block muted">Superseded</small>}</td>
            <td>{formatDate(draft.created_at)}</td>
            <td><Button disabled={download.isPending} onClick={() => download.mutate({ draftId: draft.id, version: draft.version })}>
              <Download size={16} /> Download PDF</Button></td>
          </tr>)}
        </DataTable> : <Empty title="No return reports yet" description="Reports become available when a return draft exists." />}
      <FormError error={download.error} />
      {query.data && <Pagination offset={offset} next={query.data.next_offset} setOffset={setOffset} step={25} />}
    </Section>
    <Section title="Case activity"><ActivityList kind="AUDIT" caseId={id} /></Section>
  </div>;
}

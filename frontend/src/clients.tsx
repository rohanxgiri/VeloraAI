import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Plus, Search } from "lucide-react";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { ActivityList } from "./activity";
import { ApiError } from "./api/client";
import type { Client } from "./api/client";
import { useWorkspace } from "./session";
import {
  Avatar, Button, CaseTable, DataTable, Dialog, Empty, ErrorState, FormError, PageHeading,
  Pagination, Pending, Section, Skeleton, Status, TextInput, casePath, clientPath, formatDate,
} from "./ui";

export function NewClientButton() {
  const [open, setOpen] = useState(false);
  return <><Button variant="primary" onClick={() => setOpen(true)}><Plus size={17} /> New client</Button>
    {open && <ClientForm close={() => setOpen(false)} />}</>;
}

function ClientForm({ close }: { close: () => void }) {
  const { api } = useWorkspace();
  const cache = useQueryClient();
  const navigate = useNavigate();
  const mutation = useMutation({
    mutationFn: api.createClient,
    onSuccess: (client) => {
      void cache.invalidateQueries({ queryKey: ["clients"] });
      void cache.invalidateQueries({ queryKey: ["counts"] });
      cache.setQueryData(["client", client.id], client);
      close();
      navigate(clientPath(client.id));
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const principal = String(data.get("principal") ?? "").trim();
    mutation.mutate({ display_name: String(data.get("name") ?? "").trim(), principal_id: principal || null });
  }
  const fieldError = mutation.error instanceof ApiError ? mutation.error.fields : [];
  return <Dialog title="New client" close={close}>
    <form className="form-stack" onSubmit={submit}>
      <label>Display name<TextInput autoFocus name="name" maxLength={100} required
        aria-invalid={fieldError.includes("display_name")} placeholder="e.g. Asha Sharma" /></label>
      <label>Configured client ID <span className="muted">(optional)</span>
        <TextInput name="principal" maxLength={48} autoComplete="off" spellCheck={false}
          pattern="[a-zA-Z][a-zA-Z0-9_\\-]{0,47}" aria-invalid={fieldError.includes("principal_id")} />
        <small>Leave blank for CA only access. Enter an existing local client ID to share cases with that account.</small>
      </label>
      <FormError error={mutation.error} conflict="This local client already has a directory entry. Open it from the client directory." />
      <div className="dialog-actions"><Button onClick={close}>Cancel</Button><Button variant="primary" type="submit" disabled={mutation.isPending}>
        {mutation.isPending ? <Pending>Creating client</Pending> : "Create client"}</Button></div>
    </form>
  </Dialog>;
}

export function ClientDirectory() {
  const { api } = useWorkspace();
  const [search, setSearch] = useState("");
  const [q, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [offset, setOffset] = useState(0);
  useEffect(() => {
    const timer = window.setTimeout(() => { setQuery(search.trim()); setOffset(0); }, 180);
    return () => window.clearTimeout(timer);
  }, [search]);
  const query = useQuery({
    queryKey: ["clients", q, filter, offset],
    queryFn: ({ signal }) => api.clients(q, filter === "all" ? undefined : filter === "active", offset, signal),
  });
  return <>
    <PageHeading title="Clients" description="Manage client records and assessment year cases." action={<NewClientButton />} />
    <Section title="Client directory">
      <div className="filter-bar">
        <label className="search-field"><Search size={17} /><TextInput aria-label="Filter clients by name or reference"
          placeholder="Search by name or reference" value={search} maxLength={100} onChange={(event) => setSearch(event.target.value)} /></label>
        <select aria-label="Filter clients by case status" className="field" value={filter}
          onChange={(event) => { setFilter(event.target.value); setOffset(0); }}>
          <option value="all">All clients</option><option value="active">With cases</option><option value="inactive">Without cases</option>
        </select>
      </div>
      {query.isPending ? <Skeleton /> : query.isError ? <ErrorState error={query.error} retry={query.refetch} /> :
        query.data.items.length ? <DataTable name="Client directory" headers={["Client", "Access", "Cases", "Documents", "Created"]}>
          {query.data.items.map((client) => <tr key={client.id}>
            <th scope="row"><Link className="client-link" to={clientPath(client.id)}><Avatar name={client.display_name} />
              <strong>{client.display_name}</strong></Link></th>
            <td><Status tone={client.access === "LOCAL_CLIENT" ? "green" : "neutral"}>{client.access === "CA_ONLY" ? "CA only" : "Local client"}</Status></td>
            <td className="numeric">{client.case_count}</td><td className="numeric">{client.document_count}</td><td>{formatDate(client.created_at)}</td>
          </tr>)}
        </DataTable> : <Empty title={q || filter !== "all" ? "No matching clients" : "No clients yet"}
          description={q || filter !== "all" ? "Change your search or filter." : "Create a client before opening their first tax case."} />}
      {query.data && <Pagination offset={offset} next={query.data.next_offset} setOffset={setOffset} />}
    </Section>
  </>;
}

function NewCaseForm({ client, close }: { client: Client; close: () => void }) {
  const { api } = useWorkspace();
  const cache = useQueryClient();
  const navigate = useNavigate();
  const mutation = useMutation({
    mutationFn: api.createCase,
    onSuccess: (result) => {
      void cache.invalidateQueries({ queryKey: ["cases"] });
      void cache.invalidateQueries({ queryKey: ["clients"] });
      void cache.invalidateQueries({ queryKey: ["client", client.id] });
      void cache.invalidateQueries({ queryKey: ["counts"] });
      void cache.invalidateQueries({ queryKey: ["activity"] });
      close();
      navigate(casePath(result.id));
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    mutation.mutate({
      client_id: client.id,
      assessment_year: String(data.get("year") ?? "").trim(),
      target_form: data.get("form") === "ITR-4" ? "ITR-4" : "ITR-1",
    });
  }
  const errors = mutation.error instanceof ApiError ? mutation.error.fields : [];
  return <Dialog title="New tax case" close={close}>
    <form className="form-stack" onSubmit={submit}>
      <p className="muted">Create a case for <strong>{client.display_name}</strong>.</p>
      <label>Assessment year<TextInput autoFocus name="year" defaultValue="2026-27" required maxLength={7}
        pattern="20[0-9]{2}-[0-9]{2}" aria-invalid={errors.includes("assessment_year")} />
        <small>Use two consecutive years, for example 2026-27.</small></label>
      <label>Target form<select className="field" name="form"><option>ITR-1</option><option>ITR-4</option></select></label>
      {errors.includes("assessment_year") && <p className="form-error">Enter two consecutive assessment years.</p>}
      <FormError error={mutation.error} conflict="This client already has a case for that year and form." />
      <div className="dialog-actions"><Button onClick={close}>Cancel</Button><Button type="submit" variant="primary" disabled={mutation.isPending}>
        {mutation.isPending ? <Pending>Creating case</Pending> : "Create case"}</Button></div>
    </form>
  </Dialog>;
}

export function ClientDetail() {
  const { clientId = "" } = useParams();
  const { api } = useWorkspace();
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState(false);
  const client = useQuery({ queryKey: ["client", clientId], queryFn: ({ signal }) => api.client(clientId, signal) });
  const cases = useQuery({ queryKey: ["cases", clientId, offset, 25], enabled: client.isSuccess,
    queryFn: ({ signal }) => api.cases(clientId, offset, 25, signal) });
  if (client.isPending) return <Skeleton />;
  if (client.isError) return <ErrorState error={client.error} retry={client.refetch} />;
  const result = client.data;
  return <>
    <PageHeading title={result.display_name} action={<Button variant="primary" onClick={() => setOpen(true)}><Plus size={17} /> New case</Button>}>
      <Link className="text-link back-link" to="/clients">Clients <ArrowRight size={14} /></Link>
    </PageHeading>
    <dl className="summary-strip"><div><dt>Access</dt><dd>{result.access === "CA_ONLY" ? "CA only" : "Local client"}</dd></div>
      <div><dt>Tax cases</dt><dd>{result.case_count}</dd></div>
      <div><dt>Documents</dt><dd>{result.document_count}</dd></div>
      <div><dt>Record created</dt><dd>{formatDate(result.created_at)}</dd></div></dl>
    <div className="stack"><Section title="Assessment year cases" subtitle="Open a case to review its documents, findings and activity.">
      {cases.isPending ? <Skeleton /> : cases.isError ? <ErrorState error={cases.error} retry={cases.refetch} />
        : cases.data.items.length ? <CaseTable cases={cases.data.items} />
          : <Empty title="No cases for this client" description="Create a case for a specific assessment year and form." />}
      {cases.data && <Pagination offset={offset} next={cases.data.next_offset} setOffset={setOffset} step={25} />}
    </Section>
    <Section title="Recent client activity"><ActivityList kind="AUDIT" clientId={result.id} compact /></Section></div>
    {open && <NewCaseForm client={result} close={() => setOpen(false)} />}
  </>;
}

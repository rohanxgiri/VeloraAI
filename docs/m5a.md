# M5A CA workspace foundation

## Implementation plan

1. Add narrow CA workspace reads for authorized clients, case summaries and recent activity. Preserve existing case identifiers, review policies and client access.
2. Build a same origin React application with generated API types, memory only local access, and a query cache scoped to the signed in principal.
3. Deliver the overview, client directory, case creation and case detail. Add document, evidence and report summaries linked to the real case. Keep detailed review interactions for M5B.
4. Verify with isolated synthetic data, permission and conflict tests, browser accessibility checks and four viewport sizes.

The M5A brief selects React, Vite, TypeScript, Tailwind CSS, TanStack Query and React Router for a repository with no frontend. The shell uses a dark ink navigation rail, light neutral work surfaces, Inter typography and a restrained green accent. Compact tables show assessment year, workflow state and next action together. Keyboard focus is visible and the sidebar becomes a modal navigation drawer on smaller screens.

## What you can use

- **Overview** shows assigned client and case counts, prioritized actions, recent cases, open notifications and recent audit events. Queue filters distinguish collection work from CA review. The attention and finalized counts cover the latest 50 cases, with the limit shown if more exist.
- **Clients** supports server side search, case status filters, registration and assessment year case creation. Existing cases appear in the directory without a data migration. Client details show document counts, cases and recent client activity. Each entry can use CA only access or an existing configured local client ID. Creating a directory entry does not provision credentials.
- **Cases** show the assessment year, target form, readiness, current blockers and staleness. The overview supports revision checked profile changes and reload after a conflict. Document metadata and evidence checklist statuses come from the API. Financial, computation and return tabs show current summaries and link to case findings or reports.
- **Reports and activity** serve authorized internal PDFs and show scoped audit summaries. Notifications have a persistent acknowledgement. The case assistant calls the existing read only backend and displays its sources. Case status and evidence questions work through the structured backend. Optional knowledge retrieval requires PostgreSQL, pgvector and local Ollama.

## API and storage

Migration `006_m5a_workspace` adds directory rows owned by the CA. Old client identifiers and case assignments remain valid. CA only records use the reserved `workspace-` prefix. The backend rejects that prefix for configured user principals and checks directory ownership before case creation. Linked clients retain the existing client access to their cases.

| API | Browser use |
| --- | --- |
| `GET /workspace/session`, `GET /workspace/counts` | CA role verification and exact assigned client and case counts |
| `GET /workspace/clients`, `POST /workspace/clients/search` | Scoped directory, pagination and search with terms in the body |
| `POST /workspace/clients`, `GET /workspace/clients/{id}` | Create and open directory records |
| `GET /workspace/cases`, `GET /workspace/cases/{id}` | Case summaries and current readiness |
| `POST /cases`, `PATCH /workspace/cases/{id}/profile` | Case creation and profile revision checks |
| `GET /workspace/activity` | Paginated, optionally case or client scoped, audit events and current notifications |
| Existing document, draft, report, acknowledgement and assistant routes | Authorized case features |

The React application uses OpenAPI generated path and component types through `openapi-fetch`. `pnpm api:check` regenerates in memory and compares to the checked in contract. TanStack Query passes abort signals to reads, invalidates dependent views after writes, and clears its per session cache at sign out or token expiry. The UI keeps access tokens in memory and avoids browser storage, URL parameters and logs for credentials. Authenticated responses use `Cache-Control: private, no-store`. The workspace profile projection excludes taxpayer PAN. The activity projection omits internal actor IDs and raw audit details.

The browser talks to same origin `/api`. Vite forwards that prefix to a numeric loopback FastAPI origin during development and preview. For a later deployment, serve the built assets and SPA fallback behind the same origin as an HTTPS API proxy. Production authentication, session revocation, permissions administration and operational monitoring are release dependencies. The current API remains in local synthetic mode.

## Design system

| Element | Convention |
| --- | --- |
| Typography | Self hosted Inter Variable with tabular numerals for amounts, versions and counts |
| Surfaces | Ink rail `#172724`, neutral canvas `#f5f7f5`, white panels and edge `#e0e6e1` |
| Actions | Green `#24644e` for primary actions. Use secondary buttons for alternate actions and text links for navigation. |
| Status | Use a text label with every tone. Amber means collection or information, blue means review, red means a conflict or stale inputs, green means verified or finalized. |
| Tables | Use headings, row labels and real links. On phones, the case table becomes a stacked list and secondary tables scroll within a named region. |
| Forms | Use labelled controls, inline errors, native dialogs with focus restoration, and version conflict feedback. |
| Workflow | Use the stage rail for evidence, reconciliation, computation and internal return. Keep superseded state visible beside the stored lifecycle state. |
| Formatting | `formatAmount` uses Indian grouping and displays supplied paise without floating point conversion. Missing values use an em dash. |

`frontend/src/ui.tsx` contains the shared components. `frontend/src/styles.css` holds the Tailwind theme and layout rules. `frontend/src/activity.tsx` supplies the shared timeline. The frameworks and API tooling use MIT licenses, Lucide uses ISC, Inter uses OFL 1.1, and Playwright uses Apache 2.0. The lockfile pins the evaluated versions. The component layout was designed for Velora from the brief.

## Local verification

Follow the [README commands](../README.md#run-the-ca-workspace) for installation and startup. With the existing synthetic backend running on port 8000 and the CA token in the setup shell, you can populate an empty dedicated development database through the API.

```powershell
$env:M5A_API_PORT = '8000'
$env:M5A_CA_TOKEN = $caToken
try {
  .\.venv\Scripts\python.exe frontend/tests/seed.py
} finally {
  Remove-Item Env:M5A_CA_TOKEN
}
```

The seed creates seven fictional client records and covers document collection, evidence review, financial conflicts, pending computations, draft review and internal finalization. The browser test suite creates its own fixture database and random tokens. To reproduce screenshots, set `VELORA_CAPTURE_DIR` to a local directory before running `pnpm test`.

| Screenshot | Viewport |
| --- | --- |
| [Desktop overview](screenshots/m5a/desktop.png) | 1440 × 1000 |
| [Laptop overview](screenshots/m5a/laptop.png) | 1280 × 800 |
| [Tablet overview](screenshots/m5a/tablet.png) | 768 × 1024 |
| [Mobile overview](screenshots/m5a/mobile.png) | 390 × 844 |
| [Case workspace](screenshots/m5a/case-overview.png) | 1440 × 1000 |

The browser suite exercises navigation, search, client and case creation, conflict recovery, role and case denial, loading and errors, empty results, storage privacy, notification acknowledgement, case evidence, assistant citations and a real PDF download. Axe scans the rendered dashboard at each viewport against WCAG 2.1 AA rules. The screenshots come from the live synthetic API.

| Verification | Passed | Failed | Skipped | Expected failures |
| --- | ---: | ---: | ---: | ---: |
| Frontend with live FastAPI, Chrome and isolated SQLite | 12 | 0 | 0 | 0 |
| Full backend suite on SQLite | 111 | 0 | 2 | 0 |
| Full backend suite on PostgreSQL 18.4 | 112 | 0 | 1 | 0 |

The SQLite run skipped PostgreSQL schema isolation and real local retrieval. The PostgreSQL run skipped real Ollama retrieval. The build, generated API contract check and demo baseline comparison passed.

## Remaining work

Detailed upload and review controls, conflict resolution, computation inputs and approvals, and return review decisions are M5B. The existing API remains available for these workflows. The browser currently downloads the ordinary PDF including its superseded indicators. Evidence provenance and as finalized archive controls belong with M5B review. Official ITR export remains gated. [Frontend roadmap](frontend_roadmap.md)

Implementation references. [Vite dev server proxy](https://vite.dev/config/server-options.html#server-proxy), [TanStack Query cancellation](https://tanstack.com/query/latest/docs/framework/react/guides/query-cancellation), [OpenAPI TypeScript CLI](https://openapi-ts.dev/cli), [Playwright screenshots](https://playwright.dev/docs/screenshots)

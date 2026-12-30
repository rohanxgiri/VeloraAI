# M6B agent handoff: production readiness review

**Branch.** `m6b-production-readiness`, started from `b7e78d9` (the M6A offline-verification commit, which descends from `main` at `15b2745`). It has not been merged.

**Nature of the branch.** The branch is an independent review. It adds documents, tests and measurement scripts only. **No production code changed**, so every finding below is still open in the code.

## What this branch adds

| Path | Purpose |
| --- | --- |
| `docs/production_readiness_audit.md` | Findings F-01 to F-17: severity, component, evidence, reproduction, correction and acceptance criteria. Also verified controls C1 to C12, and the local versus cloud verdict. |
| `docs/security_threat_model.md` | Assets, actors, trust boundaries and STRIDE threats per boundary. |
| `docs/deployment_readiness.md` | Local and hosted architectures, ordered change list, resource sizing, backup, migrations, and exit criteria for a hosted pilot. |
| `tests/test_m6b_readiness.py` | Independent regression tests: verified controls, plus one `expectedFailure` test for each confirmed finding. |
| `scripts/benchmark_m6b_resources.py` | Measures PDF ingestion time and memory with synthetic ReportLab PDFs. |
| `scripts/audit_frontend_lockfile.py` | Checks every package in `frontend/pnpm-lock.yaml` against OSV. Sends only names and versions. |
| `docs/benchmarks/m6b-resources.json` | Resource measurements from 2026-12-31. |
| `docs/benchmarks/m6b-dependency-audit.json` | Dependency audit results from 2026-12-31. |

## Commands

From the project root, with the project virtual environment:

```
python -m unittest tests.test_m6b_readiness -v
VELORA_TEST_POSTGRES_URL=postgresql+psycopg://<role>@127.0.0.1:<port>/<db> python -m unittest tests.test_m6b_readiness -v
python scripts/benchmark_m6b_resources.py docs/benchmarks/m6b-resources.json     # needs requirements-ocr.txt (psutil)
python -I scripts/audit_frontend_lockfile.py frontend/pnpm-lock.yaml <output.json>  # network: api.osv.dev
pip-audit                                                                         # install separately; not a project dependency
```

### Results on 2026-12-31

All runs set `VELORA_ITR_SCHEMA_DIR`.

| Suite | Result |
| --- | --- |
| Full suite, SQLite | 173 tests, OK (3 skipped, 10 expected failures) |
| Full suite, PostgreSQL 18 | 173 tests, OK (1 skipped, 11 expected failures) |
| `tests.test_m6b_readiness`, SQLite | 17 tests, OK (1 skipped, 10 expected failures) |
| `tests.test_m6b_readiness`, PostgreSQL | 17 tests, OK (11 expected failures) |

## The `expectedFailure` convention

Each test in `OpenFindings`, `OpenFindingsWithoutServer` and `PostgresPrivileges` asserts the **corrected** behaviour and is marked `@unittest.expectedFailure`. When you fix a finding:

1. Implement the correction described in the audit.
2. Run the test. unittest reports *unexpected success*, which makes the run fail.
3. Remove the marker. The test now guards the fix.
4. Update the finding's status in `docs/production_readiness_audit.md`.

Every marker was checked by removing it. Each test then fails on its assertion, not on an import or harness error. Keep it that way: a test that errors does not prove the finding.

The `VerifiedControls` tests (C1 to C5) and `test_f12_known_phrases_remain_flagged` must stay green. If a change breaks one, the change has removed an existing safeguard.

## Suggested order of work

1. **F-02 and F-05.** These are small additive changes: a migration adding the existing trigger to `audit_events`, and masked or digested PAN in audit details. They close the integrity and privacy gaps that matter even locally.
2. **F-07, F-08 and F-09.** These are middleware and configuration changes with low regression risk. Run the Playwright suite afterwards.
3. **F-10.** Move parsing to the job worker and add a deadline. This touches upload, readiness and the browser suite. Coordinate with whoever owns the M5 frontend upload flow.
4. **F-11.** Bind the registry to evidence digests. Run `test_m6a` with `VELORA_ITR_SCHEMA_DIR` set.
5. **F-03, F-04 and F-14.** Role split, encryption and backup. These change operations and need a decision on the deployment model.
6. **F-01, F-06, F-13, F-15, F-16 and F-17.** Identity, rate limits, maker-checker policy, logging, deployment artifacts and hash pins. These are product and platform decisions to make before any hosted work.

## Integration risks

- **Uncommitted M5C work in the primary checkout.** That work modifies `velora/api.py`, `velora/official_export.py`, `velora/pdf_ingest.py`, `velora/return_case.py`, `velora/tax_case.py` and `velora/schema_migrations/versions/007_m6a_official_export.py`. It also adds an untracked `006_m6a_official_export.py`. This branch does not touch those files, so it merges cleanly. However, fixes for F-02, F-05 and F-07 to F-10 will edit `velora/api.py` and `velora/pdf_ingest.py`, and should be made after M5C lands, or on top of it.
- **Migration numbering.** F-02 needs a new migration. Number it after whatever head M5C produces, and keep `007_m6a_official_export` as the merge of `006_m5a_workspace` and `006_m6a_official_export`, as AGENTS.md requires.
- **Route sweep coverage.** `test_every_case_route_denies_unrelated_principals` enumerates routes from the live OpenAPI document. New M5C routes are therefore covered automatically when merged. If one fails, the new route is missing `case_for`.
- **Base commit.** This branch includes `b7e78d9`, which is local and not yet pushed (origin's `m6a-official-export` is at `0526790`). Push or merge `m6a-official-export` before this branch, or the M6B pull request will also carry the M6A verification commit.

## Official utility round trip

M6B did **not** continue the round trip. The M6A verification brief requires an isolated Windows virtual machine before running the official macro workbooks. That condition is still unmet:
- the host is Windows 11 Home, with no Sandbox or Hyper-V;
- the existing VMware guests are Kali;
- WSL has only Ubuntu.

The registry stays at `NOT_PERFORMED`, and export stays `DISABLED` for every scenario. Follow `docs/m6a_utility_roundtrip.md` once an isolated Windows environment exists. Do not record a round trip as verified until F-11's digest binding is in place, so that the record is checkable.

## Boundaries kept

- **Data.** Only synthetic data was used (PAN `ZZZPZ9876Z`, ReportLab PDFs, temporary SQLite directories, one disposable PostgreSQL cluster on loopback). No real database was touched.
- **External contact.** No government service was contacted. No filing or submission code was added. External network use was limited to dependency advisory lookups (OSV and the PyPI advisory service), which sent package names and versions only.
- **Workspaces.** No changes were made in the primary checkout or in another agent's worktree.

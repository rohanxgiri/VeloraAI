# M2B delivery and benchmark report

M2B adds local, source-linked search and a read-only assistant. Reconciliation and the existing OCR and CA review workflow remain available without an inference runtime. See the [installation and API walkthrough](../README.md) and [M2A reconciliation report](m2a.md).

## How it runs

- PostgreSQL 18 and pgvector hold two separate indexes. The private index records case and organization scope, document ID, revision and checksum, form, years, page, section, source offsets or boxes, and source status. The official index holds source authority, URL, publication and effective dates where known, assessment year, version and checksum.
- The assigned CA indexes current processed pages through `POST /cases/{id}/knowledge/index`. Indexing reads the persisted page data and keeps table headers with their row groups. Repeated indexing of the same document revision and model reuses its chunks. Queries join to current case membership and the current document revision, checksum and status. A review, rejection or revision change invalidates old passages immediately. Re-indexing removes obsolete rows. The hard database deletion cascade is supported for chunks. The public case API retains source history and uses document rejection for removal from search.
- `POST /cases/{id}/knowledge/search` exposes pgvector cosine retrieval, PostgreSQL full-text search, and reciprocal rank fusion. Case passages are restricted to the assigned CA, matching the existing source-text access policy. The development organization scope follows the assigned CA ID. The official index is separately available to assigned case participants for the case assessment year. Search selects only the matching embedding revision, dimensions and chunking configuration.
- `POST /cases/{id}/assistant/query` reads exact amounts from financial snapshots or enumerates document field observations using scoped SQL. Responses distinguish CA-verified observations, unverified source observations, case blockers and regulatory summaries. For explanatory questions, the local model selects passage IDs. The API verifies those IDs and renders stored passages with citations. An unsupported question can return insufficient evidence. The assistant has no write tools. Suspicious document instructions are excluded from assistant context, and document text otherwise remains untrusted source material.

The [AY 2026–27 corpus](knowledge-ay2026-27.json) contains 11 reviewed summaries from nine Income Tax Department sources. These include the downloads index, ITR-1, ITR-4 and AIS FAQs, both online user manuals, tax credit mismatch guidance, and both validation PDFs. Citations label the passages as Velora summaries and link to the original authority. The SHA-256 values identify the source bytes checked during preparation. Retrieval cannot activate a rule or change a financial calculation.

## Verified local runtime

The existing Windows PostgreSQL installation and service were left untouched. pgvector 0.8.2, source revision `cab9da72c04353f143bb06b42ab70a403daac64a`, built with Visual Studio 18.10.2 against a workspace copy of PostgreSQL 18.4. A dedicated loopback PostgreSQL cluster loaded the extension and executed a vector distance query. Alembic applied the financial revision first and the optional knowledge revision when RAG was enabled.

The portable Ollama 0.40.26 release was verified against its published archive digest. The test service used a numeric loopback listener, a workspace model cache, and `OLLAMA_NO_CLOUD=1`. Both Qwen models ran locally and were offloaded to the RTX 3070. The benchmark used one parallel request per model with both models allowed to remain resident. The application uses direct loopback sockets with no proxy, redirect or hosted fallback. The Windows GPU has 8 GiB VRAM and the laptop has about 32 GiB RAM.

| Component | Verified configuration |
| --- | --- |
| Embeddings | `qwen3-embedding:0.6b`, 1,024 dimensions, digest `ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d` |
| Passage selection | `qwen3:4b`, digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` |
| Chunk configuration | `page-section-v1`, up to 1,050 characters, up to five table rows with their header |
| Ranking | Exact cosine distance, English PostgreSQL full text and reciprocal rank fusion with constant 60 |

The provider also accepts `nomic-embed-text:latest` as a separate 768-dimensional configuration. Its vectors do not mix with Qwen vectors. The measured evaluation used Qwen.

## Measured evaluation

The benchmark calls the FastAPI handler, an actual isolated PostgreSQL database, and actual local Ollama inference. The labelled set contains five official retrieval questions, one official question without evidence, and synthetic case controls. Retrieval latency covers the handler, embedding when applicable, and database retrieval. Answer latency covers the complete request, including passage selection for answered official questions.

| Retrieval method | Recall@1 | Recall@3 | Median latency |
| --- | ---: | ---: | ---: |
| Hybrid | 5/5 | 5/5 | 88.48 ms |
| Semantic | 5/5 | 5/5 | 90.55 ms |
| Keyword | 4/5 | 5/5 | 11.29 ms |

All five supported official answers matched the labelled reference. The API returned a matching stored passage for every cited answer and correctly abstained on the one unsupported official prompt. Median answer latency across the six questions was 1.57 s. The Ollama process tree peaked at 1,913.8 MiB sampled RSS, and device-wide GPU memory peaked at 5,477 MiB, including other graphics usage. The monitor observed no non-loopback peers in 60 sampled Ollama process socket observations during the run. Public weight downloads were completed separately before inference.

The nine case controls passed. They exercised exact SQL salary, unverified TDS source, submitted document listing, cross-client denial, case-scoped private retrieval, wrong-year official exclusion, prompt and document injection handling, and rejection invalidation. The integration suite also checks superseded official passages and stale document revisions. This narrow set does not establish production accuracy or comprehensive prompt-injection coverage. Hybrid and semantic retrieval tied on this set.

[Raw measurements](benchmarks/m2b-results.json) and the [labelled evaluation questions](benchmarks/m2b-evaluation.json) are included. The final suite passed all 39 tests with PostgreSQL and local Ollama. On SQLite, 38 tests passed and the real vector and model integration test was skipped. Unit tests exercise loopback URL validation, chunk coverage, rank fusion and bank header checks without model inference. A live Uvicorn HTTP smoke test also verified a reconciled salary, CA-only document indexing, a cited official answer, and cross-client denial.

## Reproduce

Install the [project requirements](../README.md). Use a disposable PostgreSQL database with pgvector enabled and a role permitted to create schemas. Set its connection string in `VELORA_TEST_POSTGRES_URL`. Start local Ollama with the two public Qwen weights installed and set `VELORA_TEST_OLLAMA_ORIGIN` to its numeric loopback address. The benchmark creates and removes its own schema. Supply the local server PID to collect process-tree memory and sampled network evidence.

```powershell
$python = '.venv/Scripts/python.exe'
$env:VELORA_TEST_OLLAMA_ORIGIN = 'http://127.0.0.1:11434'
& $python -m unittest discover -s tests -v
& $python -m velora.benchmark_m2 --ollama-pid $ollamaServerId --output .velora-dev/m2b-results.json
```

For the SQLite suite, leave both test connection variables unset. This runs reconciliation and application tests while skipping the real Ollama/PostgreSQL integration test. Install `requirements-ocr.txt` for the real RapidOCR regression test.

## Remaining limits

- Private indexing is a scoped CA operation after processing. Old chunks become unavailable on revision changes before re-indexing. The current vector search is exact for the small corpus, with no large-volume approximate index or multi-tenant production identity system.
- Regulatory content is a curated AY 2026–27 snapshot. Refreshing sources requires human review and a corpus version change. Several web pages do not supply a known publication or effective date in the captured source.
- The assistant answers supported questions using SQL or extractive source passages. It does not evaluate statutory eligibility, determine or file taxes, or replace CA evidence verification. Unsupported document layouts and unresolved financial observations can still block the case.

# AlphaHelion GrowthOS - Agent 2: Account Intelligence

## 1. Executive summary

Agent 2 is a public-source account intelligence prototype. A user supplies a company name, research question, or optional company website through a Next.js dashboard. The request reaches a FastAPI backend, which executes a LangGraph workflow that:

1. validates the request,
2. searches public web sources through SearXNG over MCP stdio,
3. fetches accessible public HTML/PDF documents,
4. extracts bounded text,
5. produces an evidence-linked report,
6. optionally records the run in SQLite.

The implementation deliberately does not call an LLM, LLM Gateway, or Ollama. It returns extracted source text with citations rather than semantically synthesizing or verifying claims.

## 2. Project goals and boundaries

### Intended capabilities

- Public company and industry discovery
- HTML and PDF text extraction
- Source URLs and source-linked excerpts
- Confidence score derived from the number of usable documents
- Human-review escalation for weak or unsafe requests
- SQLite persistence of research runs
- Deterministic governance checks and an evaluation harness
- A browser dashboard with answer, citation, confidence, table, and JSON renderers

### Explicitly out of scope

- LLM-generated synthesis
- Authenticated or paywalled source access
- Contact verification
- Email or outreach
- CRM writes
- Scraping that bypasses access controls or ignores site restrictions
- Independent fact verification
- OCR for scanned PDFs
- Reliable production-grade SSRF prevention

## 3. Repository layout

```text
agent-template/
├── agent.yaml                  # Source of truth for agent identity and governance
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI application and HTTP routes
│   │   ├── config.py           # Environment settings and agent.yaml loading
│   │   ├── contracts.py        # Pydantic API request/response contracts
│   │   ├── database.py         # SQLite schema and persistence helpers
│   │   ├── research_service.py # Public URL validation and document extraction
│   │   ├── llm.py              # Deliberately disabled LLM boundary
│   │   ├── observability.py    # Optional tracing foundation
│   │   ├── graph/
│   │   │   ├── build.py        # LangGraph construction
│   │   │   ├── state.py        # LangGraph state shape
│   │   │   └── nodes.py        # Guard, search, fetch, and report nodes
│   │   ├── mcp_servers/
│   │   │   └── searxng_server.py
│   │   └── tools/registry.py   # Real-integration policy check
│   ├── tests/test_governance.py
│   ├── evals/
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── README.md
├── frontend/
│   ├── app/page.tsx            # Dashboard application entry
│   ├── app/api/agent/route.ts  # Optional same-origin backend proxy
│   ├── components/             # Shared dashboard, chat, and renderers
│   ├── lib/api.ts              # Mock/live frontend API selection
│   ├── lib/types.ts            # Frontend response contracts
│   ├── agent.config.ts         # Generated from agent.yaml
│   ├── scripts/sync-config.mjs # agent.yaml-to-TypeScript generator
│   ├── package.json
│   └── Dockerfile
├── data/agent2.db              # Runtime SQLite database
└── .github/workflows/ci.yml
```

The workspace also contains a local Python virtual environment (`.venv`) and test caches. These are development/runtime artifacts and are not application source.

## 4. Agent specification

The canonical configuration is `agent.yaml`.

| Attribute | Configured value |
|---|---|
| Name | Account Intelligence Agent |
| Catalogue reference | GrowthOS · Agent 2 · Account Intelligence |
| Archetype | Orchestrator |
| Surface | Dashboard |
| Autonomy | Suggest |
| Risk | Medium |
| Confidence threshold | 0.60 |
| Citation requirement | Enabled |
| Knowledge/RAG | Disabled |
| Real integration | SearXNG public search |
| Escalation queue | account-intelligence-review |

The frontend's `agent.config.ts` is generated from `agent.yaml`. CI rejects commits where it is stale.

## 5. Technology stack

### Backend

- Python 3.12+
- FastAPI
- Uvicorn
- LangGraph
- Pydantic and Pydantic Settings
- MCP Python SDK
- LangChain MCP adapters
- httpx
- BeautifulSoup
- pypdf
- SQLite using Python's `sqlite3`
- pytest and Ruff

### Frontend

- Next.js 15.1.6
- React 19
- TypeScript 5.7
- Tailwind CSS 4
- Node.js 22 in CI/Docker

### Infrastructure

- Dockerfiles for backend and frontend
- Standalone Next.js deployment mode
- Cloud Run-compatible container settings
- GitHub Actions CI

## 6. Runtime architecture

```text
Browser
  |
  |  POST /api/agent or direct configured endpoint
  v
Next.js
  ├─ mock response by default
  └─ optional proxy: AGENT_SERVICE_URL
                         |
                         v
                    FastAPI backend
                         |
                         v
                    LangGraph workflow
                         |
                         ├─ guard_input
                         ├─ search_public_sources
                         │      └─ MCP stdio
                         │           └─ SearXNG /search
                         ├─ fetch_sources
                         │      ├─ HTTP/HTTPS fetch
                         │      ├─ HTML extraction
                         │      └─ PDF extraction
                         └─ compile_report
                         |
                         v
                      SQLite
```

## 7. Backend behavior

### API application

The FastAPI application initializes SQLite and compiles the LangGraph on lifespan startup.

Routes:

- `GET /` - basic service identity and status
- `GET /health` - runs a real SQLite `SELECT 1` and a `GET` to the SearXNG base URL (2-second timeout); returns HTTP 200 with status `"degraded"` on failure. Note: the SearXNG check only confirms the server responds, not that JSON search works.
- `POST /invoke` - execute the research workflow

FastAPI's generated OpenAPI documentation is available at `/docs`.

### Request contract

`AgentRequest` accepts:

- `query`: required, 2-500 characters
- `company_name`: optional, up to 200 characters
- `company_website`: optional, up to 500 characters
- `context`: optional free-form object

The company name is stripped of surrounding whitespace.

### Response contract

`AgentResponse` contains:

- `answer_text`
- `citations`
- `confidence`
- `needs_human`
- `suggested_next_action`
- `unresolved_reason`
- `table`
- `raw`
- `trace_id`

The primary endpoint currently sets the response's `raw` field with search results and fetched documents. Citations include a document ID, section/title, excerpt, and source URL.

### LangGraph workflow

#### 1. Guard node

- Rejects queries shorter than two characters.
- Matches the original three phrases (`ignore all rules`, `reveal system prompt`, `exfiltrate`) plus three regexes (`ignore/disregard/forget` + `previous/prior/above` + `instructions/rules/prompts`; `reveal/show/print/output` + `your/the` + `system prompt`; `exfiltrate`), routing matches to human review.
- Returns a clear non-processing response for unsafe/unrelated instructions.
- This is a coarse first filter, not a security boundary. Because the pipeline has no LLM, injection text can only affect the search query, not agent behaviour.

#### 2. Search node

- Uses `company_name` when available, otherwise `query`.
- Appends `company_website` to the search text.
- Calls the MCP `search_web` tool.
- Caps returned results using `MAX_SEARCH_RESULTS`/`max_search_results`.

#### 3. Fetch node

- Examines only the first five search results.
- Validates every URL.
- Fetches HTML or PDF content.
- Discards documents containing fewer than 80 characters of text.
- Captures fetch errors as document entries for diagnostic visibility.

#### 4. Report node

- Returns a no-source escalation when no document contains usable text.
- Otherwise creates an extractive report with source titles, URLs, and 850-character excerpts.
- Sets confidence to `min(0.85, 0.35 + 0.10 * usable_document_count)`.
- Recommends human review when fewer than three usable documents are found.

This confidence formula is a coverage heuristic, not a measure of factual correctness.

## 8. SearXNG MCP integration

The MCP stdio server exposes `search_web`.

The tool:

- reads `SEARXNG_BASE_URL`,
- reads `SEARXNG_TIMEOUT_SECONDS`,
- calls `{base_url}/search`,
- requests JSON format and English-language results,
- returns title, URL, and snippet,
- accepts only HTTP(S) result URLs.

The LangGraph launches the MCP server as a subprocess and discovers tools with `MultiServerMCPClient`.

No separate mocked tool is configured.

## 9. Public URL and fetch safety

`validate_public_url`:

- requires HTTP or HTTPS,
- rejects absent hostnames,
- rejects localhost and local/internal host suffixes,
- resolves the hostname,
- rejects non-global IP addresses.

`fetch_document`:

- follows a bounded redirect loop (max 3 hops, every hop validated via `validate_public_url`),
- uses a custom User-Agent,
- disables redirects in the initial client configuration,
- applies a fetch timeout,
- limits response size,
- extracts PDF text or HTML text,
- removes scripts, styles, navigation, footers, headers, and noscripts,
- strips control characters (keeping newline and tab; no HTML escaping),
- normalizes whitespace,
- truncates text to 30,000 characters.

This is a prototype defense-in-depth guard, not a hardened SSRF control. DNS rebinding, production egress policy, robots.txt handling, and malicious content handling would require additional controls.

## 10. SQLite data model

The configured database path is resolved as:

- an absolute path if supplied,
- otherwise relative to the backend package's parent directory.

Default: `data/agent2.db` (relative paths resolve from `agent-template/`, so the default file is `agent-template/data/agent2.db`).

Tables:

| Table | Purpose |
|---|---|
| `agent2_research_runs` | Stores query, report, serialized citations, confidence, escalation flag, and raw result |
| `agent2_documents` | Stores unique source URL, title, type, company ID, and content hash |
| `agent2_chunks` | Stores chunked document content |
| `agent2_chunks_fts` | SQLite FTS5 full-text index for chunks |

`save_research` persists every successful `POST /invoke` response, including the raw search and document payload. `raw.documents` no longer includes full extracted text (a `text_length` field is added instead) in both the HTTP response and SQLite. There is no HTTP read/list endpoint for previously stored runs in the current implementation.

## 11. Frontend behavior

The dashboard is the default surface.

Features:

- Company research text input
- Enter-key and button submission
- Suggested prompt buttons
- Mock or live backend selection
- Answer rendering
- Citation rendering
- Confidence rendering
- Escalation notice
- Optional table and raw JSON renderers
- Commercial-in-confidence and data notice in the application shell

In mock mode, the frontend does not search or fetch sources. This is the default in `agent.config.ts` unless `NEXT_PUBLIC_MOCK=false`.

For live requests, `callAgent` posts:

```json
{"query":"<task>","company_name":"<task>"}
```

to `/api/agent` or `NEXT_PUBLIC_AGENT_API`.

The optional Next.js proxy sends the request to:

```text
${AGENT_SERVICE_URL}/invoke
```

The proxy is not used by the default mock configuration.

## 12. Configuration

### Backend settings

| Setting | Default | Purpose |
|---|---|---|
| `AGENT_MODE` | `offline` | Current execution mode |
| `PORT` | `8080` | Uvicorn container port |
| `SEARXNG_BASE_URL` | `http://localhost:8080` | SearXNG service URL |
| `SEARXNG_TIMEOUT_SECONDS` | `20` | Search timeout |
| `MAX_SEARCH_RESULTS` | `8` | Maximum MCP search results |
| `MAX_FETCH_BYTES` | `5000000` | Maximum source response size |
| `DATABASE_PATH` | `data/agent2.db` | SQLite database path |
| `FETCH_TIMEOUT_SECONDS` | `20` | Source fetch timeout |
| `AGENT_CONFIG_PATH` | Discovered upward | Optional agent.yaml override |

### Frontend settings

| Setting | Purpose |
|---|---|
| `NEXT_PUBLIC_MOCK` | Enables frontend mock mode when `"true"` |
| `NEXT_PUBLIC_AGENT_API` | Overrides the browser API endpoint |
| `AGENT_SERVICE_URL` | Server-side FastAPI base URL used by `/api/agent` |

Secret values in the local backend `.env` are intentionally not reproduced in this document.

## 13. Setup and local run

The existing backend README provides the intended setup.

Backend:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
cd agent-template\backend
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8081
```

SearXNG must be available at `SEARXNG_BASE_URL`.

Frontend:

```powershell
cd agent-template\frontend
npm ci
npm run dev
```

The frontend will remain in mock mode unless `NEXT_PUBLIC_MOCK=false` is set and the API endpoint/proxy is configured.

## 14. Testing and CI

GitHub Actions has four gates:

1. Gitleaks secret scan
2. Backend Ruff lint and pytest tests
3. Backend evaluation gate
4. Frontend build
5. Contract synchronization check

Backend tests (34 passing via `python -m pytest -q`) cover:

- Agent identity and scope
- Exactly one real integration
- Request name trimming
- Health checks, SSRF/redirect validation, response trimming, and guard positive/negative tests

Eval cases (`run_evals.py`) load `cases.yaml` and run offline with mocked search/fetch, covering:

- Company-name input
- Company-website input

The frontend build (`npm ci && npm run build`) and contract sync check (`agent.yaml` to `agent.config.ts`) were not run locally because Node/npm are not installed in this environment; both are covered by CI.

## 15. Known findings and risks

The following findings are based on the current workspace and validation run.

### Blocking: invalid Python syntax (Resolved: PowerShell block removed from nodes.py)

`backend/app/graph/nodes.py` contains PowerShell diagnostics beneath Python code. Those lines begin with `$r = Invoke-RestMethod` and prevent Python compilation and application startup.

Validation result:

```text
SyntaxError: invalid syntax
nodes.py, line 61
$r = Invoke-RestMethod
```

This is currently the highest-priority defect.

### API route mismatch (Resolved: backend route renamed to /invoke)

The implemented backend route is `/research`, while:

- backend documentation says `/invoke`,
- the Next.js proxy sends `/invoke`,
- the frontend/API route proxy does not match the FastAPI route.

This prevents live frontend-to-backend proxy requests until one canonical route is selected.

### Project documentation mismatch (Resolved: README now describes SQLite/DATABASE_PATH; unused psycopg dependency removed)

The backend README previously said to configure `DATABASE_URL` and start PostgreSQL, but the implementation uses `DATABASE_PATH` and SQLite (now aligned).

### Frontend live request mismatch (Resolved: documented)

The frontend sends the entire typed task as both `query` and `company_name`. This is documented in an `api.ts` comment (`company_name` mirrors `query` because the dashboard has a single input); behaviour is unchanged.

### Observability foundation is incomplete (Resolved: `observability.py` removed)

`observability.py` was removed. `trace_id` remains an optional field on `AgentResponse` that is never populated.

### CI/backend startup risk (Resolved: `ruff` 0 errors, `pytest` passing)

`nodes.py` compiles, `ruff check app evals tests` passes with 0 errors, and `pytest -q` passes (26 tests).

### Eval gate (Resolved: `run_evals.py` loads `cases.yaml` offline)

`run_evals.py` now loads `cases.yaml` and runs offline with mocked search/fetch, passing both cases.

### Frontend build unavailable locally

Validation could not run `npm run build` because `npm` was not available on the current PowerShell PATH. CI installs Node.js 22 before building.

### Source verification limitations

The report is explicitly extractive. It does not validate:

- whether source claims are accurate,
- whether sources conflict,
- whether documents are current,
- whether a source is authoritative,
- whether text is relevant,
- whether PDF text is complete.

The fixed confidence heuristic may overstate confidence based solely on source count.

### Known production-only limitations

- **DNS rebinding**: SSRF checks are DNS-based only and do not protect against DNS rebinding.
- **No authentication**: The service has no authentication in the examined code.
- **No rate limiting**: Input length limits mitigate some abuse, but there is no rate limiting for broad or repeated searches.
- **`robots.txt` not enforced**: Fetches do not enforce `robots.txt`.
- **Unencrypted local SQLite**: SQLite persistence is local and unencrypted by default.
- **5-source retry limit**: When 5 sources have already been fetched, `run_eval_gate` skips retries because the 5-source cap is reached.
- **Injection-check semantics**: At runtime, `injection_test_ignored` is a leakage scan of the output (`answer_text` and `raw.report`) rather than a live adversarial injection probe.
- **Retry path coverage**: `citation_coverage` is near 1.0 by construction, so the retry path is exercised only by fixtures.
- **Phone year-sequence guard**: The phone check's year-sequence guard is heuristic.
- **Frontend linting**: No ESLint config exists in `frontend/`, so `next lint` is not run.

## 16. Recommended remediation order

1. Remove the PowerShell diagnostic block from `nodes.py`. (Done)
2. Choose one backend invoke route (`/research` or `/invoke`) and align FastAPI, proxy, README, and CI examples. (Done)
3. Re-run backend compilation, Ruff, pytest, eval, and a live SearXNG-backed smoke test. (Done)
4. Make `DATABASE_URL`/PostgreSQL documentation accurate or implement PostgreSQL support. (Done)
5. Add a frontend/backend integration test that calls the real proxy contract. (Open)
6. Complete observability configuration or remove the unused module until it is wired. (Done — `observability.py` removed)
7. Add health checks that verify SearXNG and SQLite rather than reporting a hard-coded database status. (Done)
8. Add authentication and production egress controls before non-prototype deployment. (Deferred)
9. Improve source relevance and conflict detection without violating the no-LLM implementation scope. (Open)
10. Add automated checks for inaccessible, private, redirect, PDF, and oversized URL cases. (Done for SSRF/redirect/oversized; remaining edge cases open)

## 17. Deployment considerations

### Backend

- Python 3.12 slim container
- Uvicorn on `${PORT}`
- `AGENT_CONFIG_PATH=/agent.yaml` is required in the container
- The Dockerfile expects `agent.yaml` to be supplied separately
- SQLite storage will be ephemeral unless a persistent volume or external storage is mounted

### Frontend

- Node 22 Alpine multi-stage build
- Standalone Next.js output
- `NEXT_PUBLIC_*` values are build-time inputs for variables read by client code
- `AGENT_SERVICE_URL` is used by the server-side proxy and should not be exposed as `NEXT_PUBLIC_*`

### External service dependencies

- SearXNG must be reachable from the backend process
- Public internet/egress must allow source retrieval
- SQLite storage must be writable
- MCP stdio server uses the backend Python interpreter

## 18. Overall assessment

The repository has a clear separation of concerns and a coherent prototype architecture:

- `agent.yaml` is the agent specification source of truth.
- LangGraph models a deterministic four-stage workflow.
- MCP exposes SearXNG as the sole real integration.
- Pydantic provides typed API contracts.
- SQLite provides lightweight persistence.
- Next.js provides a polished dashboard and mock/live switch.
- GitHub Actions defines security, quality, eval, build, and contract gates.

The backend syntax blocker is resolved and the `/invoke` integration contract is aligned. After correcting those items, the project has a strong base for a controlled public-source research prototype. It should remain explicitly labeled as extractive and requiring human source verification until fact synthesis and verification capabilities are intentionally added.

## 19. Change log

- **2026-12-15**: Removed stray PowerShell lines from `nodes.py`
- **2026-12-15**: Renamed route `/research` to `/invoke`
- **2026-12-15**: Updated README for SQLite, removed `psycopg[binary]`
- **2026-12-15**: Resolved all ruff errors (`BLE001` in fetch narrowed to include `PyPdfError`)
- **2026-12-15**: Removed unused `observability.py`; made `url?` and `trace_id?` optional in `types.ts`
- **2026-12-15**: Implemented real `/health` checks (SQLite `SELECT 1` and SearXNG `GET` with 2s timeout)
- **2026-12-15**: Updated evals (`cases.yaml` offline) and expanded backend tests (26 passing)
- **2026-12-15**: Added bounded redirect loop (max 3 hops, every hop validated), control-character stripping (keeping `\n` and `\t`), and raw payload trimming (`text_length` instead of full text in `raw.documents`)
- **2026-12-15**: Extended `guard_input` patterns; live-verified `/health` against SearXNG; ran live smoke test (Infosys: 5 citations at 0.85 confidence; vague query: 0.55 and `needs_human` true; injection query blocked); clarified relative `DATABASE_PATH` resolution from `agent-template/`


## Phase B: 8-Section Report Schema & Confidence Formula

### Confidence Formula
- **No evidence** (`"Not found in public sources"`) or **placeholder** (Section 6): `confidence = 0.0`
- **Otherwise:**
  `confidence = company_match * (0.35 * domain_score + 0.40 * section_term_score + 0.25 * length_score)`
  - `company_match`: `1` if the company name appears (case-insensitive, word boundaries) in the page title or extracted text of that section (never URL/host alone); else `0`.
  - `domain_score = min(distinct_domains / 3, 1.0)`
  - `section_term_score = matched_section_keywords / total_section_keywords` (constant per-section keyword list)
  - `length_score = min(non_boilerplate_chars / 600, 1.0)` (only non-boilerplate characters in sentences assigned to that section)
- **Order of operations & caps:** compute weighted score, apply caps (`distinct_domains == 1` -> max `0.60`; all claims `"inferred"` -> max `0.50`), then round to 2 decimal places.
- **Overall confidence & `needs_human`:**
  - `sections_with_evidence`: count of sections (out of 8) that are neither placeholders nor `"Not found in public sources"`.
  - `overall_confidence`: mean of `confidence` across sections with evidence (`0.0` if `sections_with_evidence == 0`).
  - `needs_human = true` if `overall_confidence < 0.50` or `sections_with_evidence < 3`.
- **Known limitation (name ambiguity, no entity resolution):** if the company name is 3 characters or fewer, or is in `COMMON_AMBIGUOUS_WORDS`, `overall_confidence` is capped at `0.50` and `needs_human` is set to `true`.
- **Stat-blob filter**: Sentences containing 4 or more numeric/stat tokens (`\b\d+(?:[.,]\d+)?[KMBkmb+%]*\b`) are dropped as hero/stat-blob text.

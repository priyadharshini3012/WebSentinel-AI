# WebSentinel AI – System Design Document

## 1. Problem Analysis

Traditional automated website checkers execute fixed scripts (such as checking HTTP status codes or validating HTML tags) and dump raw error lists. They rarely:
- Correlate a broken link back to its referring page and likely valid replacement route.
- Inspect JavaScript-rendered UI issues alongside static HTML checks.
- Explain *why* a defect likely occurred while clearly separating verified facts from guesses.

WebSentinel AI solves this by combining deterministic read-only inspection tools with a bounded LLM reasoning loop powered by Google Gemini.

---

## 2. System Architecture

WebSentinel AI follows a 6-layer modular architecture implemented in Python + Flask + SQLite + Vanilla JS:

```text
+-------------------------------------------------------------------+
| Presentation Layer (frontend/index.html, css/, js/)               |
|  - URL Validation | Live Polling | Evidence Cards | Report/History|
+---------------------------------+---------------------------------+
                                  | REST (JSON over HTTP)
+---------------------------------v---------------------------------+
| API Layer (backend/api/routes.py, backend/__init__.py)            |
|  - /api/health  | POST /api/investigations | GET /api/invest...   |
+---------------------------------+---------------------------------+
                                  |
+---------------------------------v---------------------------------+
| Agent Layer (backend/agent/)                                      |
|  - InvestigationOrchestrator (Plan -> Tool Loop -> Diagnose)      |
|  - AgentToolkit | GeminiClient (budgeted) | report_builder        |
+----------------+---------------------------------+----------------+
                 |                                 |
+----------------v----------------+   +------------v----------------+
| Security Layer (backend/security)|  | Inspection Layer (inspector/)|
|  - SSRF IP/DNS Guard            |   |  - HttpSiteInspector (BS4)  |
|  - Safe Redirects & RobotsPolicy|   |  - ReadOnlyBrowserInspector |
+---------------------------------+   +-----------------------------+
                                  |
+---------------------------------v---------------------------------+
| Persistence Layer (backend/storage/database.py)                   |
|  - SQLite (`investigations` table: metadata, findings, report)    |
+-------------------------------------------------------------------+
```

---

## 3. Agent Architecture

The agent is implemented without external orchestration frameworks (no LangChain) so every step is transparent, deterministic to debug, and capped against infinite loops or runaway API costs:

1. **`InvestigationOrchestrator` (`backend/agent/orchestrator.py`):** Coordinates the scan lifecycle and emits live progress updates (`0..5`) for the frontend progress bar.
2. **`AgentToolkit` (`backend/agent/tools.py`):** Exposes concrete, read-only Python tools to the agent and records an auditable `agent_trace`:
   - `crawl_and_inspect_site`
   - `investigate_broken_links`
   - `run_browser_inspection`
3. **`GeminiClient` (`backend/agent/gemini_client.py`):** Wraps `google-genai` using structured JSON responses (`response_mime_type="application/json"`).
4. **`report_builder` (`backend/agent/report_builder.py`):** Combines raw tool observations with Gemini's hypotheses (or rule-based fallback guidance).

---

## 4. Investigation Workflow

1. **URL & Policy Validation:** `validate_public_url()` validates syntax and DNS resolution before any crawl begins.
2. **Site Discovery & Static Checks:** `HttpSiteInspector` loads `/robots.txt`, performs breadth-first crawling up to `MAX_PAGES` and `MAX_CRAWL_DEPTH`, and runs HTTP, link, image, metadata, content, and accessibility checks.
3. **Autonomous Decision Loop (up to `MAX_AGENT_STEPS`):**
   - At each iteration, `AgentToolkit.get_available_actions()` lists permitted tools not yet executed.
   - `GeminiClient.plan_next_action()` selects the next tool (or `finalize_report`) based on `findings_summary`.
   - If Gemini is unconfigured or over quota, a deterministic fallback policy still triggers `investigate_broken_links` (when broken links exist) and `run_browser_inspection`.
4. **AI Evidence Analysis:** `GeminiClient.analyze_findings()` receives compact, factual JSON observations and produces `possible_explanation`, `recommended_fix`, `evidence_vs_uncertainty`, and an `executive_summary`.
5. **Report Assembly & Persistence:** `build_final_report()` merges facts and hypotheses and saves the complete report to SQLite.

---

## 5. Tool Selection and Decision-Making

- **Why a bounded action space?** Instead of giving an LLM unrestricted shell/code execution, the agent selects only from pre-registered, read-only Python tools (`investigate_broken_links`, `run_browser_inspection`, `finalize_report`).
- **Broken-link follow-up logic:** When HTTP inspection discovers a `404` or broken internal link, `investigate_broken_link()` inspects:
  1. The referring page's exact `<a href>` snippet.
  2. Syntax anomalies (duplicate `//`, whitespace, mixed case).
  3. Similar valid (`2xx`/`3xx`) routes discovered on the same site via `difflib.get_close_matches`.

---

## 6. Browser Automation Design

`ReadOnlyBrowserInspector` (`backend/inspector/browser_inspector.py`) uses Playwright's synchronous Python API with headless Chromium:
- **Strictly Read-Only:** Only calls `page.goto(..., wait_until="domcontentloaded")` and executes a read-only `page.evaluate(...)` DOM query. Never fills inputs, clicks submit buttons, or modifies cookies/storage.
- **Browser-Level SSRF Guard:** Attaches `context.route("**/*", ...)` to validate every sub-resource, script, image, and redirect request against `validate_public_url()` (allowing `data:`/`blob:` URIs only) and aborts private/loopback requests.
- **Bounded Cost:** Inspects up to 4 HTTP `2xx`/`3xx` pages per scan so local CPU/RAM usage stays predictable.

---

## 7. Evidence Collection Methodology

To prevent LLM hallucinations from masquerading as scan results:
- **Immutable Fact Fields:** `affected_url`, `observed_result`, `evidence`, and `followup_check` are populated exclusively by `HttpSiteInspector` and `ReadOnlyBrowserInspector`.
- **Separated Hypothesis Fields:** `possible_explanation` and `recommended_fix` are populated by Gemini (or deterministic `FALLBACK_GUIDANCE` when Gemini is unavailable) and rendered in a distinct **AI Analysis (Hypotheses & Fix)** panel in the UI.

---

## 8. Gemini Integration

- Uses the official `google-genai` Python SDK (`gemini-3.5-flash-lite` by default).
- **API Key Protection:** Loaded exclusively on the backend via `python-dotenv` (`Config.from_env()`); `/api/health` returns only `gemini_configured: boolean`, never the key.
- **Cost & Quota Control:**
  - `calls_used` is incremented before each SDK request and hard-capped at `MAX_AI_CALLS_PER_SCAN` (default `6`).
  - HTTP `429` / `RESOURCE_EXHAUSTED` errors set `status = "quota_exhausted"`, immediately stopping further AI calls for that scan with no paid fallback.

---

## 9. Database Schema

SQLite database (`websentinel.db` by default) managed by `InvestigationDatabase` (`backend/storage/database.py`):

```sql
CREATE TABLE IF NOT EXISTS investigations (
    id TEXT PRIMARY KEY,
    target_url TEXT NOT NULL,
    scan_date TEXT NOT NULL,
    status TEXT NOT NULL,
    issues_count INTEGER NOT NULL DEFAULT 0,
    findings_json TEXT NOT NULL DEFAULT '{}',
    report_json TEXT NOT NULL DEFAULT '{}',
    error_message TEXT
);
```

---

## 10. API Design

| Method | Endpoint | Purpose | Response Codes |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Serves `frontend/index.html` | `200` |
| `GET` | `/api/health` | Backend health, Gemini readiness, configured limits | `200` |
| `POST` | `/api/investigations` | Validates URL and launches async investigation thread | `202`, `400` |
| `GET` | `/api/investigations/<id>` | Returns live progress (in-memory) or stored report (SQLite) | `200`, `404` |
| `GET` | `/api/investigations` | Lists past investigations ordered by `scan_date DESC` | `200` |

---

## 11. Security Considerations

1. **SSRF Prevention:** `validate_public_url()` blocks `http`/`https` omissions, embedded credentials, `localhost`, `.local`/`.internal`, IPv4/IPv6 loopback/private/link-local/multicast/reserved literals, and any domain whose DNS A/AAAA records resolve to non-global IPs.
2. **Redirect & Size Safety:** `safe_fetch()` disables `allow_redirects`, manually validates every `Location` hop (max 5), streams responses, and aborts above `MAX_RESPONSE_BYTES` (2 MB default).
3. **Robots & Rate Limiting:** `RobotsPolicy` fetches and obeys `/robots.txt` and pauses `RATE_LIMIT_DELAY_SECONDS` between page fetches.
4. **XSS-Safe UI:** `frontend/js/renderer.js` builds DOM nodes strictly with `document.createElement` and `.textContent` so malicious HTML in inspected sites cannot execute in the WebSentinel dashboard.

---

## 12. Error Handling

- Invalid/unsafe URLs fail fast with `400 Bad Request` and clear diagnostic reasons.
- Network timeouts or `4xx`/`5xx` target errors are recorded as factual inspection findings rather than crashing the crawl.
- Missing Playwright binaries or browser navigation errors degrade gracefully with a descriptive `browser_note`.
- Unconfigured or quota-limited Gemini API states fall back to deterministic `FALLBACK_GUIDANCE` so scans always deliver usable, evidence-backed reports.

---

## 13. Technical Decisions and Trade-offs

- **Flask serving static Vanilla JS:** Eliminates Node.js/CORS complexity while keeping frontend and backend cleanly decoupled via REST JSON.
- **In-memory `scan_manager` + SQLite:** Keeps live step-by-step progress fast without heavy write amplification during polling, while persisting completed/failed records durably in SQLite.
- **Deterministic fallback planner & guidance:** Ensures the application remains demonstrable and useful even offline or after exhausting free-tier Gemini quotas.
- **Read-only DOM heuristics over live button clicking:** Prevents accidental state changes (e.g., triggering delete/checkout actions) on target websites while still surfacing placeholder links (`href="#"`) and unlabeled buttons.

---

## 14. Known Limitations

- **DNS Rebinding Window:** Although both initial URLs and redirect hops are resolved before requests, Python `requests` performs its own socket connection afterward; pinning resolved IPs with custom SNI adapters is left for future hardening.
- **JavaScript-Heavy SPAs Beyond Top 4 Routes:** Only up to 4 discovered pages are opened in Playwright per scan to bound execution time.
- **Single-Process Background Threads:** Suitable for local portfolio demonstrations; multi-worker production deployment would require an external task queue.

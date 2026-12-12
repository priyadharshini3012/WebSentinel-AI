# WebSentinel AI
### Evidence-Driven AI Website Investigation

[![Python](https://img.shields.io/badge/Python-Backend-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-API-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![SQLite](https://img.shields.io/badge/SQLite-Storage-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Google Gemini](https://img.shields.io/badge/Google_Gemini-AI_Analysis-8E75B2?logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![Playwright](https://img.shields.io/badge/Playwright-Browser_Inspection-2EAD33?logo=playwright&logoColor=white)](https://playwright.dev/)

> A read-only website investigation system that combines deterministic inspection tools with bounded AI reasoning to identify website issues, collect evidence, and produce actionable reports.

---

## Contents

- [1. Project Overview](#1-project-overview)
- [2. Problem Statement](#2-problem-statement)
- [3. Core Capabilities](#3-core-capabilities)
- [4. Technology Stack](#4-technology-stack)
- [5. System Architecture](#5-system-architecture)
- [6. AI Agent Architecture](#6-ai-agent-architecture)
- [7. Investigation Lifecycle](#7-investigation-lifecycle)
- [8. Tool Selection and Decision Logic](#8-tool-selection-and-decision-logic)
- [9. Browser Inspection](#9-browser-inspection)
- [10. Evidence and AI Analysis](#10-evidence-and-ai-analysis)
- [11. Gemini Integration and Usage Controls](#11-gemini-integration-and-usage-controls)
- [12. Data Model](#12-data-model)
- [13. API Reference](#13-api-reference)
- [14. Security Design](#14-security-design)
- [15. Error Handling and Fallback Behaviour](#15-error-handling-and-fallback-behaviour)
- [16. Engineering Decisions and Trade-offs](#16-engineering-decisions-and-trade-offs)
- [17. Current Limitations](#17-current-limitations)

---

## 1. Project Overview

**WebSentinel AI** investigates publicly accessible websites using a combination of conventional web inspection and AI-assisted reasoning.

Rather than returning only a list of technical errors, the system gathers observable evidence, performs targeted follow-up checks, and uses Google Gemini to help explain potential causes and recommend fixes.

The application is designed around three principles:

| Principle | Design approach |
|---|---|
| Evidence first | Inspection tools establish factual findings before AI analysis. |
| Bounded autonomy | The agent can choose only from registered, read-only tools and has a capped execution loop. |
| Safe inspection | URL validation, redirect checks, response-size limits, and read-only browser inspection reduce risk to the target website. |

## 2. Problem Statement

Traditional automated website checkers commonly rely on fixed scripts, such as HTTP status checks or HTML validation, and return raw error lists. This approach may not adequately:

- Connect a broken link to its referring page and a potentially valid replacement route.
- Inspect JavaScript-rendered UI issues alongside static HTML checks.
- Explain why a defect may have occurred while distinguishing verified observations from possible explanations.

WebSentinel AI addresses these gaps through deterministic, read-only inspection tools combined with a bounded LLM reasoning loop.

## 3. Core Capabilities

| Capability | What the system does |
|---|---|
| Website crawling | Discovers pages using breadth-first crawling within configured page and depth limits. |
| Static inspection | Checks HTTP responses, links, images, metadata, content, and accessibility-related signals. |
| Broken-link investigation | Examines the referring link and searches for similar valid routes on the same website. |
| Browser inspection | Uses headless Chromium to inspect selected rendered pages and DOM-level signals. |
| AI-assisted diagnosis | Uses Gemini to generate possible explanations and recommended fixes from collected observations. |
| Evidence-aware reporting | Separates observed facts from AI-generated hypotheses. |
| Investigation history | Stores investigation metadata and reports in SQLite. |
| Live progress | Makes investigation progress available to the frontend through API polling. |

## 4. Technology Stack

| Area | Technologies |
|---|---|
| Backend | Python, Flask |
| Frontend | HTML, CSS, Vanilla JavaScript |
| Database | SQLite |
| AI integration | Google Gemini, `google-genai` SDK |
| Static inspection | Requests, BeautifulSoup (BS4) |
| Browser inspection | Playwright, headless Chromium |
| Configuration | `python-dotenv` |
| Similar-route matching | Python `difflib` |

---

## 5. System Architecture

WebSentinel AI uses a modular, six-layer architecture. The security and inspection modules support the agent's investigation process, while the API and persistence layers connect the application to its frontend and stored results.

```mermaid
flowchart TB
    UI["Presentation Layer<br/>HTML · CSS · Vanilla JS"]
    API["API Layer<br/>Flask routes · JSON responses"]
    AGENT["Agent Layer<br/>InvestigationOrchestrator · AgentToolkit<br/>GeminiClient · Report Builder"]
    subgraph SUPPORT["Investigation Support"]
        SEC["Security Layer<br/>URL validation · Safe redirects<br/>Robots policy"]
        INS["Inspection Layer<br/>HTTP / HTML inspection<br/>Read-only browser inspection"]
    end
    DB["Persistence Layer<br/>SQLite · Investigation records"]

    UI <-->|"REST · JSON over HTTP"| API
    API --> AGENT
    AGENT --> SEC
    AGENT --> INS
    AGENT --> DB
    API <--> DB

    classDef presentation fill:#E8F1FF,stroke:#3974C6,color:#17345C,stroke-width:1.5px
    classDef api fill:#E7F7F2,stroke:#269477,color:#124B3C,stroke-width:1.5px
    classDef agent fill:#F1EAFE,stroke:#8960C7,color:#38205F,stroke-width:1.5px
    classDef security fill:#FFF2E2,stroke:#D78B35,color:#68400F,stroke-width:1.5px
    classDef inspection fill:#E8F7FA,stroke:#318DA0,color:#164C57,stroke-width:1.5px
    classDef persistence fill:#FCEBF0,stroke:#C75D7D,color:#63283B,stroke-width:1.5px

    class UI presentation
    class API api
    class AGENT agent
    class SEC security
    class INS inspection
    class DB persistence
```

### Layer responsibilities

| Layer | Main responsibility | Implementation location |
|---|---|---|
| Presentation | URL input, live polling, evidence cards, reports, and history | `frontend/index.html`, `css/`, `js/` |
| API | Exposes application endpoints and handles requests | `backend/api/routes.py`, `backend/__init__.py` |
| Agent | Coordinates investigation, tool selection, AI interaction, and report creation | `backend/agent/` |
| Security | Validates public URLs, redirects, and crawling policy | `backend/security/` |
| Inspection | Performs HTTP/HTML and rendered-browser checks | `backend/inspector/` |
| Persistence | Stores investigation metadata, findings, and reports | `backend/storage/database.py` |

---

## 6. AI Agent Architecture

The agent is implemented without an external orchestration framework such as LangChain. This keeps the execution flow explicit and makes tool usage, progress, and execution limits easier to inspect.

### Main components

| Component | Responsibility |
|---|---|
| `InvestigationOrchestrator` — `backend/agent/orchestrator.py` | Coordinates the scan lifecycle and emits progress updates (`0..5`) for the frontend progress bar. |
| `AgentToolkit` — `backend/agent/tools.py` | Exposes registered read-only tools and records an auditable `agent_trace`. |
| `GeminiClient` — `backend/agent/gemini_client.py` | Wraps the `google-genai` SDK and requests structured JSON responses. |
| `report_builder` — `backend/agent/report_builder.py` | Combines tool observations with AI hypotheses or deterministic fallback guidance. |

### Agent interaction model

```mermaid
flowchart TD
    START([Investigation starts])
    ORCH["InvestigationOrchestrator"]
    ACTIONS["AgentToolkit<br/>Available read-only actions"]
    PLAN["GeminiClient<br/>Select next permitted action"]
    TOOL["Execute selected inspection tool"]
    OBS["Update findings summary and agent trace"]
    DONE{"Finalize report<br/>or step limit reached?"}
    ANALYZE["Analyze findings"]
    BUILD["Report builder"]
    SAVE[("SQLite")]
    END([Report available])

    START --> ORCH --> ACTIONS --> PLAN --> TOOL --> OBS --> DONE
    DONE -->|No| ACTIONS
    DONE -->|Yes| ANALYZE --> BUILD --> SAVE --> END
```

The decision loop is bounded by `MAX_AGENT_STEPS`. The agent does not receive unrestricted shell or code execution; it selects from registered tools.

## 7. Investigation Lifecycle

The investigation follows a controlled sequence from URL validation to report persistence.

```mermaid
flowchart TD
    A([User submits website URL])
    B["1 · URL and policy validation<br/>validate_public_url()"]
    C["2 · Site discovery and static checks<br/>HTTP, links, images, metadata,<br/>content and accessibility signals"]
    D["3 · Bounded agent decision loop<br/>Select permitted follow-up tools"]
    E["4 · AI evidence analysis<br/>Possible explanations and fixes"]
    F["5 · Report assembly<br/>Facts and hypotheses kept distinct"]
    G[("Save investigation in SQLite")]
    H([Report and history available])

    A --> B --> C --> D --> E --> F --> G --> H
```

### Workflow details

1. **URL and policy validation:** `validate_public_url()` validates URL syntax and DNS resolution before crawling begins.
2. **Site discovery and static checks:** `HttpSiteInspector` loads `/robots.txt`, performs breadth-first crawling up to `MAX_PAGES` and `MAX_CRAWL_DEPTH`, and checks HTTP responses, links, images, metadata, content, and accessibility-related signals.
3. **Autonomous decision loop:** Up to `MAX_AGENT_STEPS`, the agent lists permitted actions, asks Gemini to select the next action based on the findings summary, and executes the selected registered tool. A deterministic fallback policy is used when Gemini is unavailable or over quota.
4. **AI evidence analysis:** Gemini receives compact factual JSON observations and produces possible explanations, recommended fixes, evidence-versus-uncertainty information, and an executive summary.
5. **Report assembly and persistence:** `build_final_report()` combines factual observations with hypotheses and saves the completed report to SQLite.

## 8. Tool Selection and Decision Logic

The agent uses a bounded action space instead of unrestricted execution.

### Registered investigation tools

- `crawl_and_inspect_site`
- `investigate_broken_links`
- `run_browser_inspection`

The toolkit also supports report finalization through the agent's `finalize_report` decision.

### Broken-link follow-up

When HTTP inspection identifies a `404` or broken internal link, `investigate_broken_link()` examines:

1. The referring page's exact `<a href>` snippet.
2. Potential URL syntax anomalies, including duplicate slashes, whitespace, and mixed case.
3. Similar valid (`2xx`/`3xx`) routes discovered on the same site, using `difflib.get_close_matches`.

This follow-up provides context around the broken link instead of reporting only its status code.

## 9. Browser Inspection

`ReadOnlyBrowserInspector` (`backend/inspector/browser_inspector.py`) uses Playwright's synchronous Python API with headless Chromium.

### Inspection boundaries

| Control | Implementation |
|---|---|
| Read-only navigation | Uses `page.goto(..., wait_until="domcontentloaded")` and read-only `page.evaluate(...)` DOM queries. |
| No interaction with target controls | Does not fill inputs, click submit buttons, or modify cookies or storage. |
| Sub-resource validation | Uses `context.route("**/*", ...)` to validate requests for scripts, images, redirects, and other resources. |
| Private-network blocking | Aborts requests that fail `validate_public_url()`; `data:` and `blob:` URIs are allowed. |
| Bounded browser workload | Inspects up to four HTTP `2xx`/`3xx` pages per scan. |

The browser inspection is intended to surface rendered-page signals while avoiding actions that could change the state of the target website.

## 10. Evidence and AI Analysis

A central design goal is to prevent AI-generated explanations from being presented as verified scan results.

### Separation of facts and hypotheses

| Report field | Source | Meaning |
|---|---|---|
| `affected_url` | Inspection tools | URL associated with the finding. |
| `observed_result` | Inspection tools | What the inspection actually observed. |
| `evidence` | Inspection tools | Supporting observation or evidence. |
| `followup_check` | Inspection tools | Follow-up check performed or recorded. |
| `possible_explanation` | Gemini or fallback guidance | A possible reason for the observed issue. |
| `recommended_fix` | Gemini or fallback guidance | Suggested remediation. |

The factual fields are populated exclusively by `HttpSiteInspector` and `ReadOnlyBrowserInspector`. AI-generated explanations and recommendations are kept separate and displayed in the UI's **AI Analysis (Hypotheses & Fix)** panel.

---

## 11. Gemini Integration and Usage Controls

WebSentinel AI uses the official `google-genai` Python SDK.

| Item | Current design |
|---|---|
| Default model | `gemini-3.5-flash-lite` |
| Response format | Structured JSON using `response_mime_type="application/json"` |
| API key handling | Loaded on the backend through `python-dotenv` and `Config.from_env()` |
| Health endpoint | Returns only a `gemini_configured` boolean, never the API key |
| Default AI-call cap | `MAX_AI_CALLS_PER_SCAN`, default `6` |
| Quota handling | HTTP `429` / `RESOURCE_EXHAUSTED` stops further AI calls for that scan |

### Cost and quota control

- `calls_used` is incremented before each SDK request.
- AI calls are hard-capped by `MAX_AI_CALLS_PER_SCAN`.
- When quota is exhausted, the scan records `status = "quota_exhausted"`.
- No paid fallback is triggered after quota exhaustion.
- Deterministic fallback guidance remains available so the investigation can still produce a useful report.

---

## 12. Data Model

Investigation records are stored in SQLite, managed by `InvestigationDatabase` in `backend/storage/database.py`.

### `investigations` table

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

| Column | Purpose |
|---|---|
| `id` | Unique investigation identifier. |
| `target_url` | Website submitted for investigation. |
| `scan_date` | Investigation date and time value. |
| `status` | Current or final investigation status. |
| `issues_count` | Number of issues recorded. |
| `findings_json` | Serialized findings data. |
| `report_json` | Serialized final report. |
| `error_message` | Error information when applicable. |

---

## 13. API Reference

The Flask backend exposes the following endpoints.

| Method | Endpoint | Purpose | Response codes |
|---|---|---|---|
| `GET` | `/` | Serves `frontend/index.html`. | `200` |
| `GET` | `/api/health` | Returns backend health, Gemini readiness, and configured limits. | `200` |
| `POST` | `/api/investigations` | Validates a URL and launches an asynchronous investigation thread. | `202`, `400` |
| `GET` | `/api/investigations/<id>` | Returns live progress (in-memory) or a stored report (SQLite). | `200`, `404` |
| `GET` | `/api/investigations` | Lists past investigations ordered by `scan_date DESC`. | `200` |

The frontend communicates with these endpoints through REST requests using JSON over HTTP.

## 14. Security Design

Security controls are applied to URL validation, fetching, browser sub-resources, crawling behaviour, and dashboard rendering.

| Area | Control |
|---|---|
| SSRF prevention | `validate_public_url()` blocks missing or unsupported HTTP/HTTPS schemes, embedded credentials, `localhost`, `.local` and `.internal` hosts, and non-global IPv4/IPv6 addresses. |
| DNS validation | Rejects domains whose DNS A/AAAA records resolve to non-global IP addresses. |
| Redirect safety | `safe_fetch()` disables automatic redirects and manually validates each `Location` hop, with a maximum of five hops. |
| Response-size safety | Responses are streamed and aborted above `MAX_RESPONSE_BYTES` (2 MB by default). |
| Robots policy | `RobotsPolicy` fetches and obeys `/robots.txt`. |
| Request pacing | `RATE_LIMIT_DELAY_SECONDS` pauses between page fetches. |
| Browser sub-resources | Playwright routing validates resource and redirect requests before allowing them. |
| Dashboard XSS safety | `frontend/js/renderer.js` creates DOM nodes with `document.createElement` and inserts inspected content through `.textContent`, rather than treating it as HTML. |

## 15. Error Handling and Fallback Behaviour

| Situation | Application behaviour |
|---|---|
| Invalid or unsafe URL | Fails fast with `400 Bad Request` and a diagnostic reason. |
| Network timeout or target `4xx`/`5xx` response | Records the result as an inspection finding instead of crashing the crawl. |
| Missing Playwright browser binaries | Degrades gracefully and records a descriptive `browser_note`. |
| Browser navigation error | Records a descriptive browser note. |
| Gemini not configured | Uses deterministic fallback guidance. |
| Gemini quota exhausted | Stops further AI calls for that scan and uses fallback guidance. |

The fallback path helps keep the inspection and reporting workflow usable when AI analysis is unavailable.

## 16. Engineering Decisions and Trade-offs

| Decision | Reasoning |
|---|---|
| Flask serves the Vanilla JS frontend | Keeps the frontend and backend together without introducing Node.js or separate CORS configuration for this application. REST JSON keeps the interface decoupled. |
| In-memory `scan_manager` with SQLite persistence | Supports fast live progress updates without repeatedly writing every polling update to the database, while retaining investigation records. |
| Deterministic fallback planner and guidance | Allows scans to remain demonstrable and useful when Gemini is unavailable or the free-tier quota is exhausted. |
| Read-only DOM heuristics instead of clicking live controls | Avoids triggering state-changing actions such as delete or checkout while still identifying signals such as placeholder links (`href="#"`) and unlabeled buttons. |
| Explicit agent tools instead of an orchestration framework | Keeps the tool loop visible, bounded, and straightforward to debug. |

## 17. Current Limitations

The following are known limitations of the current implementation, not claims of production-grade coverage.

1. **DNS rebinding window:** Initial URLs and redirect hops are resolved before requests, but Python `requests` makes its own socket connection afterward. Pinning resolved IPs with custom SNI adapters remains future hardening work.
2. **Limited browser coverage:** Only up to four discovered `2xx`/`3xx` pages are opened in Playwright per scan to keep execution time bounded. JavaScript-heavy single-page applications may require broader browser coverage.
3. **Single-process background execution:** The current in-memory scan manager and background threads suit local portfolio demonstrations. A multi-worker production deployment would require an external task queue.

---

<sub>WebSentinel AI · System Design Document · Technical implementation and architecture</sub>


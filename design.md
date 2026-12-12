# WebSentinel AI
### Autonomous Website Investigation & Intelligence Platform

> A bounded AI-agent system that investigates website issues, collects verifiable evidence, and generates actionable technical reports.

| Project | Details |
|---|---|
| **Project Name** | WebSentinel AI |
| **Category** | AI Agent Engineering / Web Intelligence |
| **Backend** | Python, Flask |
| **Frontend** | HTML, CSS, Vanilla JavaScript |
| **AI Engine** | Google Gemini |
| **Database** | SQLite |
| **Browser Automation** | Playwright |
| **Inspection** | BeautifulSoup |
| **Architecture** | Modular, tool-based agent system |

---

# 01. Engineering Overview

## The Problem

Traditional website monitoring tools primarily rely on predefined rules and static checks. They can identify errors but often fail to explain the underlying causes or provide useful investigation context.

Common limitations include:

- Broken-link detection without meaningful investigation of replacement routes.
- Limited inspection of JavaScript-rendered website elements.
- Raw error reports without contextual explanations.
- AI-generated conclusions that may mix assumptions with verified findings.

## The Solution

WebSentinel AI combines deterministic website inspection with a bounded AI reasoning loop.

It performs read-only website investigations, collects technical evidence, uses Gemini to analyse findings, and generates structured reports containing:

- Verified technical observations.
- Possible explanations for detected issues.
- Recommended corrective actions.
- Evidence and uncertainty separation.

**Core engineering principle:** AI assists with diagnosis; deterministic inspection remains the source of technical facts.

---

# 02. System Architecture

WebSentinel AI uses a modular six-layer architecture.

```mermaid
flowchart TB
    U["User"]
    F["Presentation Layer<br/>HTML · CSS · JavaScript"]
    A["API Layer<br/>Flask REST Endpoints"]
    G["Agent Layer<br/>Investigation Orchestrator"]
    S["Security Layer<br/>URL Validation · SSRF Guard"]
    I["Inspection Layer<br/>HTTP · BeautifulSoup · Playwright"]
    D["Persistence Layer<br/>SQLite Database"]
    AI["Gemini Client<br/>AI Reasoning & Analysis"]

    U --> F
    F <-->|"JSON / HTTP"| A
    A --> G
    G --> S
    S --> I
    G <-->|"Bounded AI calls"| AI
    G --> D
    D --> A
```

## Layer Responsibilities

| Layer | Responsibility |
|---|---|
| Presentation | User interaction, investigation progress, evidence cards and reports |
| API | Request validation, investigation creation and report retrieval |
| Agent | Investigation orchestration, tool selection and diagnosis |
| Security | URL validation, SSRF prevention, redirect checks and robots policy |
| Inspection | HTTP crawling, HTML analysis and browser-based inspection |
| Persistence | Investigation metadata, findings and reports stored in SQLite |

---

# 03. Agent Architecture

The core of WebSentinel AI is its `InvestigationOrchestrator`.

Rather than providing unrestricted execution access to an LLM, the system exposes a controlled collection of predefined Python tools.

## Core Components

| Component | Responsibility |
|---|---|
| `InvestigationOrchestrator` | Coordinates investigation lifecycle |
| `AgentToolkit` | Exposes permitted inspection tools |
| `GeminiClient` | Handles structured AI requests |
| `report_builder` | Combines observations and AI analysis |

## Agent Tools

The agent toolkit includes:

1. `crawl_and_inspect_site`
2. `investigate_broken_links`
3. `run_browser_inspection`
4. `finalize_report`

The available tool actions are restricted and designed for read-only investigation.

## Why a Bounded Agent?

- Prevents unrestricted shell or code execution.
- Limits repeated tool calls.
- Makes agent decisions easier to inspect and debug.
- Provides predictable API usage.
- Maintains an auditable investigation trace.

---

# 04. Investigation Workflow

The investigation follows a controlled sequence.

```mermaid
flowchart TD
    A["Submit Website URL"] --> B["Validate URL & DNS"]
    B --> C{"URL Safe?"}
    C -->|No| D["Reject Request"]
    C -->|Yes| E["HTTP Site Inspection"]
    E --> F["Collect Technical Findings"]
    F --> G["Agent Decision Loop"]
    G --> H{"Next Action"}
    H -->|Inspect Links| I["Broken Link Investigation"]
    H -->|Browser Check| J["Playwright Inspection"]
    H -->|Finish| K["Generate Report"]
    I --> G
    J --> G
    K --> L["Gemini Analysis / Fallback"]
    L --> M["Save to SQLite"]
    M --> N["Display Final Report"]
```

## Investigation Stages

**Stage 1 – URL Validation**

- Validates URL syntax.
- Resolves DNS records.
- Rejects unsafe destinations before inspection.

**Stage 2 – Website Discovery**

- Fetches website pages.
- Reads `robots.txt`.
- Performs bounded breadth-first crawling.
- Collects HTTP, link, image, metadata, content and accessibility findings.

**Stage 3 – Autonomous Investigation**

The agent evaluates collected findings and chooses from permitted tools.

Execution is restricted by `MAX_AGENT_STEPS`.

**Stage 4 – AI Analysis**

Gemini analyses factual observations and generates possible explanations and recommended fixes.

**Stage 5 – Report Generation**

The report builder combines inspection results and AI analysis, then stores the investigation in SQLite.

---

# 05. AI Decision-Making & Tool Selection

The AI agent does not directly control the browser or execute arbitrary commands.

Instead, it operates through predefined inspection functions.

## Decision Strategy

1. Receive the current findings summary.
2. Retrieve permitted actions.
3. Ask Gemini to select the next action.
4. Execute the selected inspection tool.
5. Record the result in the agent trace.
6. Continue until the investigation is complete or the step limit is reached.

## Broken-Link Investigation

When a broken internal link is detected, the system examines:

- The referring page.
- The original anchor element.
- URL formatting anomalies.
- Similar valid routes discovered on the same website.

`difflib.get_close_matches` helps identify potentially similar routes.

This allows the report to provide more context than a basic HTTP error list.

---

# 06. Browser Inspection Architecture

The browser inspection component uses Playwright with headless Chromium.

**Component:** `ReadOnlyBrowserInspector`

## Inspection Strategy

- Opens selected website pages.
- Waits for DOM content to load.
- Examines rendered DOM elements.
- Identifies placeholder links and unlabeled buttons.
- Records browser inspection observations.

## Read-Only Design

The browser inspector avoids interacting with website controls.

It does not submit forms, click buttons or intentionally modify website state.

## Resource Protection

- Inspects up to four eligible HTTP 2xx/3xx pages.
- Validates browser sub-resource requests.
- Blocks unsafe private and loopback destinations.
- Keeps browser execution bounded.

---

# 07. Evidence & AI Reasoning Separation

One of the central design decisions is separating verified observations from AI-generated hypotheses.

## Evidence Model

| Verified Observations | AI Analysis |
|---|---|
| Affected URL | Possible explanation |
| Observed HTTP result | Recommended fix |
| Inspection evidence | Diagnostic interpretation |
| Follow-up check | Executive summary |

### Evidence Collection

The HTTP inspector and browser inspector provide factual observations.

### AI Interpretation

Gemini analyses the collected observations and generates possible explanations.

### Why This Matters

LLM output can contain incorrect assumptions.

Separating facts from hypotheses makes the generated reports easier to evaluate and reduces the risk of presenting AI suggestions as confirmed technical defects.

---

# 08. Gemini Integration

WebSentinel AI integrates Google's Gemini through the official `google-genai` Python SDK.

## Integration Design

- Structured JSON responses.
- Backend-only API key configuration.
- Environment-based secret management.
- Bounded AI request execution.
- Deterministic fallback guidance.

## API Key Protection

The API key is loaded through `python-dotenv` and backend configuration.

The health endpoint exposes only whether Gemini is configured, not the actual key.

## Cost & Quota Management

| Control | Purpose |
|---|---|
| `MAX_AI_CALLS_PER_SCAN` | Limits AI calls per investigation |
| `calls_used` | Tracks request usage |
| HTTP 429 handling | Detects quota exhaustion |
| Fallback guidance | Allows reports without further AI requests |

If Gemini is unavailable or the quota is exhausted, the system can use deterministic fallback guidance.

---

# 09. Database Architecture

WebSentinel AI uses SQLite for investigation persistence.

**Database component:** `InvestigationDatabase`

## Investigation Schema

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

## Data Management

The database stores:

- Investigation identifiers.
- Target website URLs.
- Investigation timestamps.
- Execution status.
- Issue counts.
- Findings and final reports.
- Error information.

Live investigation progress is maintained through the in-memory scan manager, while completed investigation records are persisted in SQLite.

---

# 10. REST API Design

The Flask backend exposes REST endpoints for frontend communication.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Serves the frontend |
| GET | `/api/health` | Checks backend and Gemini readiness |
| POST | `/api/investigations` | Creates an investigation |
| GET | `/api/investigations/<id>` | Retrieves investigation progress or report |
| GET | `/api/investigations` | Lists previous investigations |

## Request Lifecycle

1. Frontend submits the target URL.
2. Flask validates the request.
3. Investigation starts asynchronously.
4. Frontend polls the investigation endpoint.
5. Backend returns progress or the final report.

---

# 11. Security Architecture

Security is incorporated into the inspection pipeline rather than treated as an additional feature.

## SSRF Protection

`validate_public_url()` checks:

- URL scheme and syntax.
- Embedded credentials.
- Localhost and restricted hostnames.
- Private and loopback IP addresses.
- IPv4 and IPv6 DNS resolution.
- Non-global destination addresses.

## Redirect Protection

`safe_fetch()`:

- Disables automatic redirects.
- Validates each redirect destination.
- Limits redirect hops to five.
- Streams responses.
- Enforces a maximum response size.

## Robots Policy & Rate Limiting

The crawler retrieves and respects `robots.txt` and applies a delay between page requests.

## Frontend XSS Protection

The report renderer uses safe DOM creation methods such as:

- `document.createElement()`
- `.textContent`

This prevents inspected website content from being interpreted as executable HTML in the dashboard.

---

# 12. Error Handling & Resilience

The system is designed to handle inspection failures without unnecessarily terminating the entire investigation.

| Scenario | Handling |
|---|---|
| Invalid URL | Rejects request with HTTP 400 |
| Unsafe destination | Blocks inspection |
| Network timeout | Records inspection finding |
| HTTP 4xx / 5xx | Preserves technical observation |
| Playwright unavailable | Provides browser diagnostic note |
| Gemini unavailable | Uses deterministic fallback |
| Gemini quota exhausted | Stops additional AI calls |

This approach allows the application to generate useful reports even when some components are unavailable.

---

# 13. Engineering Decisions & Trade-offs

| Decision | Engineering Reason |
|---|---|
| Flask + Vanilla JS | Lightweight frontend/backend separation |
| SQLite | Simple persistent storage for a local application |
| Bounded agent tools | Controlled execution and predictable behaviour |
| Gemini structured output | Consistent machine-readable AI responses |
| In-memory scan manager | Fast live progress updates |
| Read-only browser inspection | Avoids accidental interaction with target websites |
| Deterministic fallback | Maintains report generation when AI is unavailable |

The system prioritises controlled execution, evidence quality and resource management over unrestricted automation.

---

# 14. Limitations & Future Improvements

## Current Limitations

**DNS Rebinding Window**

DNS validation occurs before requests, but the HTTP client performs its own connection afterwards. Stronger IP pinning and connection-level validation would further improve protection.

**JavaScript-Heavy Applications**

Browser inspection is limited to four eligible routes per investigation.

**Single-Process Execution**

The current in-memory scan manager and background-thread approach is intended for local demonstration and is not designed for multi-worker production deployment.

## Future Improvements

- Distributed background task processing.
- Stronger connection-level SSRF protection.
- Configurable browser inspection limits.
- More advanced evidence correlation.
- Expanded investigation and reporting capabilities.
- Improved monitoring and observability.

---

# 15. Final Engineering Summary

WebSentinel AI demonstrates an approach to combining traditional website inspection with controlled AI-agent reasoning.

Its architecture emphasises:

- Modular software design.
- Tool-based agent orchestration.
- Evidence-driven AI analysis.
- Secure read-only inspection.
- Bounded API usage.
- Persistent investigation reporting.

**Design Philosophy**

> Deterministic tools establish what happened. AI helps investigate why it may have happened. The final report keeps those two responsibilities separate.

---

*WebSentinel AI — Investigate. Understand. Improve.*

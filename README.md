# WebSentinel AI – Autonomous Website Investigator

WebSentinel AI is an autonomous, read-only website investigation application built with **Python (Flask)**, **Playwright**, **Requests + BeautifulSoup**, **SQLite**, the **Google Gemini API**, and a framework-free **HTML5 / CSS3 / Vanilla JavaScript** dashboard.

---

## Project Overview

Website owners and developers often miss subtle defects across pages—such as broken internal navigation links, missing image assets, empty metadata, JavaScript console failures, and basic accessibility omissions. Traditional link checkers output flat error lists without explaining why an issue occurred or investigating related context.

WebSentinel AI replaces fixed checklists with a bounded **autonomous investigation agent** that:
1. Validates the target URL against strict security and SSRF rules.
2. Discovers internal pages while respecting `robots.txt`, crawl depth, page limits, and rate limits.
3. Collects structured technical evidence using static HTTP/HTML inspection and read-only headless Chromium automation.
4. Runs targeted follow-up checks when issues appear (for example, checking the referring page, malformed URL indicators, and valid alternative routes when a `404` link is found).
5. Uses the Google Gemini API (`google-genai`) to generate hypotheses and recommended fixes while strictly separating **observed facts** from **AI-generated explanations**.
6. Persists scan history and structured reports in SQLite.

---

## Problem Statement

Manual website QA across multiple routes is repetitive and error-prone, while simple static scanners miss JavaScript-rendered failures and do not explain root causes. WebSentinel AI demonstrates practical AI agent engineering: tool selection, evidence-grounded diagnosis, browser automation, security guardrails, and cost control using only free, open-source dependencies.

---

## Proposed Solution & Features

- **Website Input & Policy Gate:** URL validation, authorization checkbox, and immediate rejection of `localhost`, private IPv4/IPv6 ranges, link-local metadata endpoints, and embedded credentials.
- **Website Discovery (`HttpSiteInspector`):** Breadth-first internal page crawl capped by `MAX_PAGES` and `MAX_CRAWL_DEPTH`, duplicate-URL deduplication, `robots.txt` enforcement, and `RATE_LIMIT_DELAY_SECONDS` throttling.
- **Technical Inspection:** Detects HTTP `4xx/5xx` errors, broken internal links, missing or broken `<img>` assets, missing `<title>` and `<meta name="description">`, thin/empty page content, missing `<html lang>`, and `<img>` elements missing `alt` attributes.
- **Read-Only Browser Automation (`ReadOnlyBrowserInspector`):** Launches headless Chromium via Playwright with route-level SSRF guards to capture JavaScript console/runtime errors, failed sub-resource requests, unrendered images (`naturalWidth === 0`), and potentially non-functional or unlabeled buttons/links—without ever filling or submitting forms.
- **Autonomous Agent Workflow (`InvestigationOrchestrator`):** Plans and executes backend tools (`crawl_and_inspect_site`, `investigate_broken_links`, `run_browser_inspection`), follows up on broken links, tracks a full agent tool trace, and operates cleanly within `MAX_AI_CALLS_PER_SCAN` and `MAX_AGENT_STEPS`.
- **Evidence-Based Diagnosis:** Every issue displays **Observed Facts** (affected URL, observed status/result, raw HTML/DOM evidence, follow-up findings) separately from **AI Hypotheses** (possible cause and recommended fix). If `GEMINI_API_KEY` is omitted or free-tier quota is exhausted, deterministic rule-based guidance ensures reports still complete cleanly.
- **SQLite Investigation History:** Saves scan metadata, findings, and full JSON reports in SQLite so users can reload previous investigations at any time.
- **Modern Responsive Dashboard:** Live 6-step progress indicator, KPI cards, severity filtering (`Critical`, `High`, `Medium`, `Low`), printable Full Report view, Markdown export, and History browser.

---

## Technology Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | HTML5, CSS3, Vanilla JavaScript |
| **Backend & REST API** | Python 3.11+, Flask |
| **AI Reasoning** | Google Gemini API (`google-genai`, free-tier compatible) |
| **Browser Automation** | Playwright (Python, headless Chromium, read-only) |
| **HTTP & HTML Inspection** | Requests, BeautifulSoup4 |
| **Database** | SQLite (`sqlite3`) |
| **Testing** | Pytest |

---

## Project Architecture Overview

```text
Websentinel AI/
├── .env.example                 # Environment variable template
├── .gitignore                   # Ignores .env, venv/, *.db, __pycache__/
├── requirements.txt             # Free, open-source Python dependencies
├── run.py                       # Local Flask server entry point
├── README.md                    # Project documentation
├── design.md                    # System & agent architecture document
├── backend/
│   ├── __init__.py              # Flask app factory & static frontend serving
│   ├── config.py                # Environment configuration & security/AI caps
│   ├── api/
│   │   └── routes.py            # REST endpoints (/api/health, /api/investigations)
│   ├── security/
│   │   └── url_validator.py     # URL validation, SSRF IP blocking, safe redirects, robots.txt
│   ├── inspector/
│   │   ├── http_crawler.py      # Requests + BeautifulSoup crawler & link follow-up
│   │   └── browser_inspector.py # Read-only Playwright inspection with route guard
│   ├── agent/
│   │   ├── gemini_client.py     # Budgeted Google Gemini API wrapper
│   │   ├── tools.py             # Tool registry & execution trace
│   │   ├── orchestrator.py      # Plan -> Tool Loop -> Diagnose -> Report controller
│   │   └── report_builder.py    # Merges observed facts with AI/rule-based guidance
│   └── storage/
│       └── database.py          # SQLite schema & history queries
├── frontend/
│   ├── index.html               # Single-page dashboard, report, and history UI
│   ├── css/styles.css           # Responsive styles & print stylesheet
│   └── js/
│       ├── api.js               # REST client + client-side URL pre-validation
│       ├── renderer.js          # XSS-safe DOM rendering & Markdown formatter
│       └── main.js              # UI state, polling, filters, and navigation
└── tests/
    ├── test_security.py         # SSRF, redirect, and URL validation tests
    ├── test_crawler_and_agent.py# Crawler, follow-up, Gemini budget, & agent tests
    └── test_api_and_db.py       # SQLite & Flask REST API integration tests
```

---

## Prerequisites

- **Python 3.11+**
- **pip** (included with Python)
- **Google Gemini API Key** (free tier from Google AI Studio; optional if running in rule-based fallback mode)

---

## Installation Instructions

1. **Navigate to the project folder:**
   ```powershell
   cd "d:\MYOWNPROJECTS\Websentinel AI"
   ```

2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

3. **Install Python dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

4. **Install Playwright's headless Chromium browser:**
   ```powershell
   playwright install chromium
   ```

---

## Environment Configuration

1. Copy `.env.example` to `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```

2. Open `.env` and set your own Gemini API key:
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```

   Other configurable limits in `.env`:
   - `MAX_CRAWL_DEPTH=2`
   - `MAX_PAGES=10`
   - `REQUEST_TIMEOUT_SECONDS=10`
   - `MAX_RESPONSE_BYTES=2097152`
   - `RATE_LIMIT_DELAY_SECONDS=0.5`
   - `MAX_AI_CALLS_PER_SCAN=6`
   - `MAX_AGENT_STEPS=8`

> **Security Note:** Never commit `.env` to version control. `.gitignore` already excludes `.env` and `*.db`.

---

## How to Run Frontend and Backend

Flask serves both the REST API (`/api/*`) and the static frontend (`frontend/index.html`) from a single local server:

```powershell
.\venv\Scripts\python.exe run.py
```

Then open your browser to:
- **`http://127.0.0.1:5000`**

*(You can also open `frontend/index.html` directly in a browser without the backend to preview the UI in Phase 2 Demo Mode.)*

---

## Example Usage

1. Start the server with `.\venv\Scripts\python.exe run.py` and open `http://127.0.0.1:5000`.
2. Confirm the top-right badge shows **Backend Connected (Gemini Ready)** (or **No API Key** if using rule-based fallback).
3. Enter a publicly accessible website URL you own or are authorized to test (e.g., `https://example.com`).
4. Click **Start Investigation** and watch the 6-step agent progress indicator.
5. Inspect the **Website Overview**, filter **Evidence Cards** by severity, review **Autonomous Follow-Up Checks**, open **Full Report** to print or copy Markdown, and revisit past scans in **History**.

### Running Automated Tests

```powershell
.\venv\Scripts\pytest.exe -v
```

---

## Screenshots

*Add screenshots of your local demonstration here after capturing them:*
- `Dashboard Overview & Evidence Cards` *(placeholder)*
- `Full Report & Agent Tool Trace` *(placeholder)*
- `Investigation History View` *(placeholder)*

---

## Limitations

- **Read-Only Scope:** WebSentinel AI intentionally does not log in, submit forms, or test authenticated user flows.
- **Bounded Crawl:** Scans are capped by `MAX_PAGES` (default `10`) and `MAX_CRAWL_DEPTH` (default `2`) to remain fast and respectful on free-tier resources.
- **Browser Binary Requirement:** Playwright checks require `playwright install chromium`; if the browser binary is missing, the agent logs a note and continues with static HTTP/HTML inspection.
- **In-Memory Live Progress:** Active scan progress is tracked in memory while running and persisted to SQLite upon completion or failure; restarting the server mid-scan interrupts in-flight background threads.

---

## Future Enhancements

- Exportable JSON and PDF report downloads directly from the backend.
- Optional sitemap.xml parsing to improve discovery on large documentation sites.
- Lighthouse-style performance metrics (Core Web Vitals timing summaries) via Playwright.
- Scheduled recurring checks for monitored portfolio websites.

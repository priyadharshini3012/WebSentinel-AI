/**
 * WebSentinel AI - API Client & Phase 2 Demo Adapter
 *
 * Connects to the Flask REST API when running, and automatically falls back
 * to clearly labeled Demo Mode data before the backend is implemented (Phase 3+).
 */
(function (global) {
  "use strict";

  const DEMO_HISTORY_STORAGE_KEY = "websentinel_demo_history_v1";

  const PIPELINE_STEPS = [
    { id: "validate", label: "URL & Policy Validation" },
    { id: "discover", label: "Site Discovery & Crawl" },
    { id: "inspect", label: "HTTP & HTML Inspection" },
    { id: "browser", label: "Read-Only Browser Checks" },
    { id: "analyze", label: "AI Evidence Diagnosis" },
    { id: "report", label: "Final Report Assembly" }
  ];

  let backendAvailable = false;
  const demoRuns = new Map();

  /**
   * Client-side URL validation mirroring backend SSRF protections.
   * Returns { valid: boolean, normalizedUrl?: string, error?: string }.
   */
  function validateUrlInput(rawValue) {
    const trimmed = (rawValue || "").trim();
    if (!trimmed) {
      return { valid: false, error: "Please enter a website URL (e.g., https://example.com)." };
    }

    let parsed;
    try {
      parsed = new URL(trimmed);
    } catch (_err) {
      return { valid: false, error: "Invalid URL format. Include http:// or https://." };
    }

    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return { valid: false, error: "Only http:// and https:// URLs are supported." };
    }

    const host = parsed.hostname.toLowerCase();
    if (isBlockedHost(host)) {
      return {
        valid: false,
        error: "Private, loopback, and internal network addresses (such as localhost or 127.0.0.1) are blocked for security."
      };
    }

    return { valid: true, normalizedUrl: parsed.href };
  }

  function isBlockedHost(host) {
    if (
      host === "localhost" ||
      host === "0.0.0.0" ||
      host === "::1" ||
      host === "[::1]" ||
      host.endsWith(".local") ||
      host.endsWith(".internal")
    ) {
      return true;
    }

    // Check IPv4 private / loopback / link-local literals
    const ipv4Match = host.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
    if (!ipv4Match) {
      return false;
    }

    const octets = ipv4Match.slice(1).map(Number);
    if (octets.some((n) => n > 255)) {
      return true;
    }

    const [a, b] = octets;
    if (a === 10 || a === 127 || a === 0) return true;
    if (a === 169 && b === 254) return true;
    if (a === 192 && b === 168) return true;
    if (a === 172 && b >= 16 && b <= 31) return true;
    return false;
  }

  /**
   * Probes GET /api/health to detect whether the Flask backend is running.
   */
  async function checkBackendHealth() {
    if (window.location.protocol === "file:") {
      backendAvailable = false;
      return { live: false, reason: "Opened via local file:// (Phase 2 Preview Mode)" };
    }

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 1500);

    try {
      const res = await fetch("/api/health", { signal: controller.signal });
      clearTimeout(timer);
      if (res.ok) {
        const data = await res.json();
        backendAvailable = true;
        return {
          live: true,
          geminiConfigured: Boolean(data.gemini_configured),
          model: data.model || ""
        };
      }
    } catch (_err) {
      clearTimeout(timer);
    }

    backendAvailable = false;
    return { live: false, reason: "Backend API not detected (Phase 2 Demo Mode)" };
  }

  async function startInvestigation(targetUrl) {
    if (backendAvailable) {
      const res = await fetch("/api/investigations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: targetUrl })
      });
      const payload = await res.json();
      if (!res.ok) {
        throw new Error(payload.error || "Failed to start investigation.");
      }
      return payload;
    }

    // Phase 2 Demo Mode simulation
    const id = "demo-" + Date.now();
    demoRuns.set(id, {
      id,
      targetUrl,
      startedAt: Date.now(),
      report: buildDemoReport(id, targetUrl)
    });

    return {
      investigation_id: id,
      status: "running",
      is_demo: true
    };
  }

  async function getInvestigationStatus(investigationId) {
    if (backendAvailable) {
      const res = await fetch(`/api/investigations/${encodeURIComponent(investigationId)}`);
      const payload = await res.json();
      if (!res.ok) {
        throw new Error(payload.error || "Failed to fetch investigation status.");
      }
      return payload;
    }

    const run = demoRuns.get(investigationId);
    if (!run) {
      throw new Error("Demo investigation not found.");
    }

    const elapsedMs = Date.now() - run.startedAt;
    const totalSteps = PIPELINE_STEPS.length;
    const stepDurationMs = 550;
    const completedCount = Math.min(totalSteps, Math.floor(elapsedMs / stepDurationMs));
    const isFinished = completedCount >= totalSteps;

    if (isFinished) {
      saveDemoHistoryItem(run.report);
    }

    return {
      investigation_id: run.id,
      status: isFinished ? "completed" : "running",
      progress_percent: isFinished ? 100 : Math.min(95, Math.round((completedCount / totalSteps) * 100) + 10),
      current_step_index: Math.min(completedCount, totalSteps - 1),
      current_message: isFinished
        ? "Demo investigation complete. Displaying simulated evidence report."
        : `Running step: ${PIPELINE_STEPS[Math.min(completedCount, totalSteps - 1)].label}...`,
      is_demo: true,
      report: isFinished ? run.report : null
    };
  }

  async function getHistory() {
    if (backendAvailable) {
      const res = await fetch("/api/investigations");
      const payload = await res.json();
      if (!res.ok) {
        throw new Error(payload.error || "Failed to load history.");
      }
      return payload.investigations || [];
    }

    return loadDemoHistory();
  }

  async function getInvestigationReport(investigationId) {
    if (backendAvailable) {
      const res = await fetch(`/api/investigations/${encodeURIComponent(investigationId)}`);
      const payload = await res.json();
      if (!res.ok) {
        throw new Error(payload.error || "Failed to load report.");
      }
      if (payload.status === "failed" && !payload.report) {
        throw new Error(payload.error || "This investigation failed before generating a report.");
      }
      return payload.report || payload;
    }

    const items = loadDemoHistory();
    const match = items.find((item) => item.investigation_id === investigationId);
    if (!match) {
      throw new Error("Report not found in demo history.");
    }
    return match;
  }

  function loadDemoHistory() {
    try {
      const raw = localStorage.getItem(DEMO_HISTORY_STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      if (Array.isArray(parsed) && parsed.length > 0) {
        return parsed;
      }
    } catch (_err) {
      // Ignore storage errors
    }

    const seed = [
      buildDemoReport("demo-seed-1", "https://example-shop-demo.org", "2026-12-10T14:20:00Z"),
      buildDemoReport("demo-seed-2", "https://docs-portal-demo.dev", "2026-12-09T09:15:00Z")
    ];
    try {
      localStorage.setItem(DEMO_HISTORY_STORAGE_KEY, JSON.stringify(seed));
    } catch (_err) {
      // Ignore storage errors
    }
    return seed;
  }

  function saveDemoHistoryItem(report) {
    const existing = loadDemoHistory().filter((item) => item.investigation_id !== report.investigation_id);
    existing.unshift(report);
    try {
      localStorage.setItem(DEMO_HISTORY_STORAGE_KEY, JSON.stringify(existing.slice(0, 15)));
    } catch (_err) {
      // Ignore storage errors
    }
  }

  function buildDemoReport(id, targetUrl, customTimestamp) {
    const base = targetUrl.replace(/\/+$/, "");
    const isDocs = base.includes("docs");

    return {
      investigation_id: id,
      is_demo: true,
      target_url: base,
      scan_date: customTimestamp || new Date().toISOString(),
      status: "completed",
      overview: {
        pages_inspected: isDocs ? 5 : 6,
        total_checks_performed: isDocs ? 34 : 42,
        issues_detected: isDocs ? 3 : 4,
        agent_followups: 2,
        executive_summary: isDocs
          ? "Simulated Phase 2 Demo Report: 3 issues detected across 5 documentation pages, including a broken anchor reference and missing page metadata. Connect the Phase 3–8 backend to run real inspections."
          : "Simulated Phase 2 Demo Report: 4 issues detected across 6 inspected pages, including a broken internal checkout link (HTTP 404), a missing product image asset, and accessibility gaps. Connect the Phase 3–8 backend to run real inspections."
      },
      pages: [
        { url: `${base}/`, status_code: 200, title: isDocs ? "Docs Portal Home" : "Demo Store – Home", load_time_ms: 310, issues_count: 1 },
        { url: `${base}/products`, status_code: 200, title: isDocs ? "API Guides" : "Catalog", load_time_ms: 420, issues_count: 1 },
        { url: `${base}/pricing`, status_code: 200, title: "", load_time_ms: 290, issues_count: 1 },
        { url: `${base}/cart-checkout`, status_code: 404, title: "404 Not Found", load_time_ms: 185, issues_count: 1 }
      ],
      issues: [
        {
          id: "iss-1",
          name: "Broken Internal Navigation Link (HTTP 404)",
          severity: "Critical",
          affected_url: `${base}/cart-checkout`,
          observed_result: "HTTP 404 Not Found returned when requesting link target.",
          evidence: `<a href="/cart-checkout" class="nav-cta">Checkout</a> found on ${base}/products`,
          followup_check: `Checked referring page (${base}/products) and scanned site routes: found valid route ${base}/checkout (HTTP 200), suggesting a stale or renamed path.`,
          possible_explanation: "The checkout route may have been renamed from /cart-checkout to /checkout without updating the navigation template.",
          recommended_fix: "Update the href attribute in the navigation component to /checkout or add a permanent 301 redirect."
        },
        {
          id: "iss-2",
          name: "Missing Product Hero Image Asset",
          severity: "High",
          affected_url: `${base}/assets/hero-banner-v2.png`,
          observed_result: "Browser network monitor recorded HTTP 404; image naturalWidth === 0.",
          evidence: `<img src="/assets/hero-banner-v2.png" alt=""> on ${base}/`,
          followup_check: "Verified parent /assets/ directory references; other images load from /static/img/.",
          possible_explanation: "The image file was moved to /static/img/ or omitted from the latest build deployment.",
          recommended_fix: "Restore hero-banner-v2.png at the referenced path or update the src attribute to the active asset directory."
        },
        {
          id: "iss-3",
          name: "Missing Page Title & Meta Description",
          severity: "Medium",
          affected_url: `${base}/pricing`,
          observed_result: "Empty <title> element and no <meta name=\"description\"> tag in HTML <head>.",
          evidence: "Parsed <head>: title='', meta_description=None",
          followup_check: null,
          possible_explanation: "The pricing page template may not be passing SEO metadata props into the base HTML layout.",
          recommended_fix: "Add a descriptive <title> (50–60 chars) and <meta name=\"description\"> tag on the pricing route."
        },
        {
          id: "iss-4",
          name: "Images Missing Descriptive Alt Text",
          severity: "Low",
          affected_url: `${base}/products`,
          observed_result: "3 <img> elements detected without non-empty alt attributes.",
          evidence: "Selectors: img.card-thumb:nth-child(1..3) had alt=\"\" or missing alt.",
          followup_check: null,
          possible_explanation: "Product card templates render image tags without binding product titles to the alt attribute.",
          recommended_fix: "Bind meaningful alt text describing each product image for screen-reader accessibility."
        }
      ].slice(0, isDocs ? 3 : 4)
    };
  }

  global.WebSentinelAPI = {
    PIPELINE_STEPS,
    validateUrlInput,
    checkBackendHealth,
    startInvestigation,
    getInvestigationStatus,
    getHistory,
    getInvestigationReport,
    isBackendLive: () => backendAvailable
  };
})(window);

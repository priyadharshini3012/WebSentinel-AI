/**
 * WebSentinel AI - Main Frontend Controller
 * Coordinates user actions, view switching, progress polling, and rendering.
 */
(function (global) {
  "use strict";

  const API = global.WebSentinelAPI;
  const Renderer = global.WebSentinelRenderer;

  const state = {
    activeView: "dashboard",
    selectedSeverity: "All",
    currentReport: null,
    pollTimer: null
  };

  document.addEventListener("DOMContentLoaded", init);

  async function init() {
    bindEvents();
    await updateBackendStatus();
    Renderer.renderFullReport(null);
    await refreshHistory();
  }

  function bindEvents() {
    // View navigation tabs
    document.querySelectorAll(".nav-tab").forEach((tab) => {
      tab.addEventListener("click", () => switchView(tab.dataset.view));
    });

    // Preset example chips
    document.querySelectorAll(".chip-btn").forEach((chip) => {
      chip.addEventListener("click", () => {
        document.getElementById("targetUrlInput").value = chip.dataset.url;
        hideFormError();
      });
    });

    // Investigation form submit
    document.getElementById("investigationForm").addEventListener("submit", handleStartInvestigation);

    // Report actions
    document.getElementById("printReportBtn").addEventListener("click", () => window.print());
    document.getElementById("copyMarkdownBtn").addEventListener("click", handleCopyMarkdown);

    // History refresh
    document.getElementById("refreshHistoryBtn").addEventListener("click", refreshHistory);
  }

  async function updateBackendStatus() {
    const badge = document.getElementById("backendModeBadge");
    const text = document.getElementById("backendModeText");
    const footerNote = document.getElementById("footerModeNote");

    const health = await API.checkBackendHealth();
    badge.classList.remove("is-live", "is-demo");

    if (health.live) {
      badge.classList.add("is-live");
      text.textContent = health.geminiConfigured ? "Backend Connected (Gemini Ready)" : "Backend Connected (No API Key)";
      footerNote.textContent = health.geminiConfigured
        ? `Live Flask REST API • Model: ${health.model}`
        : "Live Flask REST API • Set GEMINI_API_KEY in .env to enable AI diagnosis (rule-based fallback active)";
    } else {
      badge.classList.add("is-demo");
      text.textContent = "Phase 2 Demo Mode";
      footerNote.textContent = health.reason + " — Simulated results shown until Phase 3+ backend is running.";
    }
  }

  function switchView(viewName) {
    state.activeView = viewName;

    document.querySelectorAll(".nav-tab").forEach((tab) => {
      tab.classList.toggle("is-active", tab.dataset.view === viewName);
    });

    document.querySelectorAll(".view-panel").forEach((panel) => {
      panel.classList.toggle("hidden", panel.id !== `view-${viewName}`);
    });

    if (viewName === "history") {
      refreshHistory();
    }
  }

  async function handleStartInvestigation(event) {
    event.preventDefault();
    hideFormError();

    const urlInput = document.getElementById("targetUrlInput");
    const authCheckbox = document.getElementById("authConfirmCheckbox");
    const startBtn = document.getElementById("startBtn");

    if (!authCheckbox.checked) {
      showFormError("Please confirm you own or are authorized to inspect this website.");
      return;
    }

    const validation = API.validateUrlInput(urlInput.value);
    if (!validation.valid) {
      showFormError(validation.error);
      return;
    }

    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }

    switchView("dashboard");
    startBtn.disabled = true;
    startBtn.textContent = "Investigating...";

    const progressSection = document.getElementById("progressSection");
    progressSection.classList.remove("hidden");
    Renderer.renderPipelineProgress(API.PIPELINE_STEPS, 0, 5, "Starting investigation...", false);

    try {
      const startRes = await API.startInvestigation(validation.normalizedUrl);
      pollProgress(startRes.investigation_id);
    } catch (err) {
      showFormError(err.message || "Unable to start investigation.");
      startBtn.disabled = false;
      startBtn.textContent = "Start Investigation";
    }
  }

  function pollProgress(investigationId) {
    const startBtn = document.getElementById("startBtn");

    const tick = async () => {
      try {
        const status = await API.getInvestigationStatus(investigationId);
        const isDone = status.status === "completed" || status.status === "failed";

        Renderer.renderPipelineProgress(
          API.PIPELINE_STEPS,
          status.current_step_index ?? 0,
          status.progress_percent ?? 0,
          status.current_message,
          status.status === "completed"
        );

        if (isDone) {
          clearInterval(state.pollTimer);
          state.pollTimer = null;
          startBtn.disabled = false;
          startBtn.textContent = "Start Investigation";

          if (status.status === "failed") {
            showFormError(status.error || "Investigation failed.");
            return;
          }

          if (status.report) {
            displayReport(status.report);
            await refreshHistory();
          }
        }
      } catch (err) {
        clearInterval(state.pollTimer);
        state.pollTimer = null;
        startBtn.disabled = false;
        startBtn.textContent = "Start Investigation";
        showFormError(err.message || "Lost connection while checking investigation status.");
      }
    };

    tick();
    state.pollTimer = setInterval(tick, 450);
  }

  function displayReport(report) {
    state.currentReport = report;
    state.selectedSeverity = "All";

    document.getElementById("dashboardEmptyState").classList.add("hidden");
    document.getElementById("dashboardResults").classList.remove("hidden");

    Renderer.renderOverview(report);
    renderFilteredIssues();
    Renderer.renderPagesTable(report.pages || []);
    Renderer.renderFullReport(report);
  }

  function renderFilteredIssues() {
    const issues = state.currentReport?.issues || [];
    Renderer.renderSeverityFilters(issues, state.selectedSeverity, (sev) => {
      state.selectedSeverity = sev;
      renderFilteredIssues();
    });
    Renderer.renderEvidenceCards(issues, state.selectedSeverity);
  }

  async function refreshHistory() {
    try {
      const items = await API.getHistory();
      Renderer.renderHistory(items, async (id) => {
        try {
          const report = await API.getInvestigationReport(id);
          displayReport(report);
          switchView("report");
        } catch (err) {
          showFormError(err.message || "Could not open selected report.");
        }
      });
    } catch (_err) {
      // Keep UI responsive even if history fetch fails
    }
  }

  async function handleCopyMarkdown() {
    const feedback = document.getElementById("reportCopyFeedback");
    const md = Renderer.formatMarkdownReport(state.currentReport);
    if (!md) return;

    try {
      await navigator.clipboard.writeText(md);
      feedback.textContent = "Markdown report copied to clipboard.";
    } catch (_err) {
      feedback.textContent = "Clipboard access unavailable in this browser context.";
    }
    feedback.classList.remove("hidden");
    setTimeout(() => feedback.classList.add("hidden"), 3000);
  }

  function showFormError(message) {
    const banner = document.getElementById("formErrorBanner");
    banner.textContent = message;
    banner.classList.remove("hidden");
  }

  function hideFormError() {
    const banner = document.getElementById("formErrorBanner");
    banner.textContent = "";
    banner.classList.add("hidden");
  }
})(window);

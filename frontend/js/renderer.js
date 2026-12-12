/**
 * WebSentinel AI - Safe DOM Rendering Utilities
 *
 * Uses createElement + textContent throughout so untrusted target website
 * strings (URLs, HTML snippets, titles) are never executed as HTML.
 */
(function (global) {
  "use strict";

  const SEVERITY_ORDER = ["All", "Critical", "High", "Medium", "Low"];

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function clear(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function formatDate(isoString) {
    if (!isoString) return "Unknown date";
    const dt = new Date(isoString);
    if (Number.isNaN(dt.getTime())) return isoString;
    return dt.toLocaleString();
  }

  function getSeverityBadgeClass(severity) {
    const normalized = (severity || "low").toLowerCase();
    if (normalized === "critical") return "badge badge-critical";
    if (normalized === "high") return "badge badge-high";
    if (normalized === "medium") return "badge badge-medium";
    return "badge badge-low";
  }

  function renderPipelineProgress(steps, activeIndex, percent, message, isCompleted) {
    const fill = document.getElementById("progressBarFill");
    const track = document.getElementById("progressBarTrack");
    const pctBadge = document.getElementById("progressPercentBadge");
    const subtitle = document.getElementById("progressSubtitle");
    const list = document.getElementById("pipelineStepsList");

    fill.style.width = `${percent}%`;
    track.setAttribute("aria-valuenow", String(percent));
    pctBadge.textContent = `${percent}%`;
    subtitle.textContent = message || "Running investigation...";

    clear(list);
    steps.forEach((step, idx) => {
      const li = el("li", "pipeline-step");
      const done = isCompleted || idx < activeIndex;
      const active = !isCompleted && idx === activeIndex;

      if (done) li.classList.add("is-done");
      else if (active) li.classList.add("is-active");

      const marker = el("span", "step-marker", done ? "\u2713" : String(idx + 1));
      const label = el("span", "", step.label);
      li.appendChild(marker);
      li.appendChild(label);
      list.appendChild(li);
    });
  }

  function renderOverview(report) {
    const urlEl = document.getElementById("overviewTargetUrl");
    const statusBadge = document.getElementById("overviewStatusBadge");
    const timestampEl = document.getElementById("overviewTimestamp");
    const kpiGrid = document.getElementById("kpiGrid");
    const summaryEl = document.getElementById("agentExecutiveSummary");

    urlEl.textContent = report.target_url + (report.is_demo ? "  [Demo Preview]" : "");
    statusBadge.textContent = (report.status || "completed").toUpperCase();
    statusBadge.className = "badge " + (report.status === "failed" ? "badge-critical" : "badge-success");
    timestampEl.textContent = formatDate(report.scan_date);

    const overview = report.overview || {};
    const issues = report.issues || [];
    const highOrCritical = issues.filter((i) => ["critical", "high"].includes((i.severity || "").toLowerCase())).length;

    const kpis = [
      { label: "Pages Inspected", value: overview.pages_inspected ?? (report.pages || []).length },
      { label: "Checks Performed", value: overview.total_checks_performed ?? 0 },
      { label: "Issues Detected", value: overview.issues_detected ?? issues.length },
      { label: "Critical / High", value: highOrCritical }
    ];

    clear(kpiGrid);
    kpis.forEach((kpi) => {
      const box = el("div", "kpi-box");
      box.appendChild(el("div", "kpi-label", kpi.label));
      box.appendChild(el("div", "kpi-value", kpi.value));
      kpiGrid.appendChild(box);
    });

    clear(summaryEl);
    const strong = el("strong", "", "Investigation Summary: ");
    summaryEl.appendChild(strong);
    summaryEl.appendChild(document.createTextNode(overview.executive_summary || "No summary available."));
  }

  function renderSeverityFilters(issues, selectedSeverity, onSelectSeverity) {
    const container = document.getElementById("severityFilters");
    clear(container);

    const counts = { All: issues.length, Critical: 0, High: 0, Medium: 0, Low: 0 };
    issues.forEach((issue) => {
      const match = SEVERITY_ORDER.find((s) => s.toLowerCase() === (issue.severity || "").toLowerCase());
      if (match && match !== "All") counts[match] += 1;
    });

    SEVERITY_ORDER.forEach((sev) => {
      const btn = el("button", "filter-pill" + (selectedSeverity === sev ? " is-active" : ""), `${sev} (${counts[sev]})`);
      btn.type = "button";
      btn.addEventListener("click", () => onSelectSeverity(sev));
      container.appendChild(btn);
    });
  }

  function renderEvidenceCards(issues, selectedSeverity) {
    const container = document.getElementById("evidenceCardsContainer");
    clear(container);

    const filtered = selectedSeverity === "All"
      ? issues
      : issues.filter((i) => (i.severity || "").toLowerCase() === selectedSeverity.toLowerCase());

    if (filtered.length === 0) {
      container.appendChild(el("p", "muted-text", "No issues match the selected severity filter."));
      return;
    }

    filtered.forEach((issue) => {
      const card = el("article", "evidence-card");

      // Header
      const header = el("div", "evidence-card-header");
      const titleWrap = el("div");
      titleWrap.appendChild(el("h4", "evidence-title", issue.name));
      titleWrap.appendChild(el("p", "evidence-url", issue.affected_url));
      header.appendChild(titleWrap);
      header.appendChild(el("span", getSeverityBadgeClass(issue.severity), issue.severity || "Low"));
      card.appendChild(header);

      // Two-column Facts vs AI Hypotheses grid
      const grid = el("div", "evidence-grid");

      const factBlock = el("div", "evidence-block fact-block");
      factBlock.appendChild(el("span", "block-tag", "Observed Facts (Tool Evidence)"));
      const obsP = el("p");
      obsP.appendChild(el("strong", "", "Observed Result: "));
      obsP.appendChild(document.createTextNode(issue.observed_result || "N/A"));
      factBlock.appendChild(obsP);
      if (issue.evidence) {
        factBlock.appendChild(el("pre", "evidence-code", issue.evidence));
      }

      const aiBlock = el("div", "evidence-block hypothesis-block");
      aiBlock.appendChild(el("span", "block-tag", "AI Analysis (Hypotheses & Fix)"));
      const causeP = el("p");
      causeP.appendChild(el("strong", "", "Possible Explanation: "));
      causeP.appendChild(document.createTextNode(issue.possible_explanation || "Pending analysis."));
      aiBlock.appendChild(causeP);

      const fixP = el("p");
      fixP.appendChild(el("strong", "", "Recommended Fix: "));
      fixP.appendChild(document.createTextNode(issue.recommended_fix || "Review affected resource."));
      aiBlock.appendChild(fixP);

      grid.appendChild(factBlock);
      grid.appendChild(aiBlock);
      card.appendChild(grid);

      if (issue.followup_check) {
        const followup = el("div", "followup-note");
        followup.appendChild(el("strong", "", "Autonomous Follow-Up Check: "));
        followup.appendChild(document.createTextNode(issue.followup_check));
        card.appendChild(followup);
      }

      container.appendChild(card);
    });
  }

  function renderPagesTable(pages) {
    const tbody = document.getElementById("pagesTableBody");
    clear(tbody);

    if (!pages || pages.length === 0) {
      const tr = el("tr");
      const td = el("td", "muted-text", "No pages recorded.");
      td.colSpan = 5;
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    pages.forEach((page) => {
      const tr = el("tr");
      tr.appendChild(el("td", "mono-cell", page.url));

      const statusTd = el("td");
      const ok = page.status_code >= 200 && page.status_code < 400;
      statusTd.appendChild(el("span", ok ? "badge badge-success" : "badge badge-critical", page.status_code));
      tr.appendChild(statusTd);

      tr.appendChild(el("td", "", page.title || "(Missing Title)"));
      tr.appendChild(el("td", "", page.load_time_ms !== undefined ? `${page.load_time_ms} ms` : "—"));
      tr.appendChild(el("td", "", page.issues_count ?? 0));
      tbody.appendChild(tr);
    });
  }

  function renderFullReport(report) {
    const container = document.getElementById("fullReportContainer");
    clear(container);

    if (!report) {
      container.appendChild(el("p", "muted-text", "Run an investigation or load one from History to view the structured report."));
      return;
    }

    const overview = report.overview || {};
    const issues = report.issues || [];
    const pages = report.pages || [];

    // Section 1: Metadata & Summary
    const sec1 = el("div", "report-section");
    sec1.appendChild(el("h3", "", "1. Website Overview"));
    sec1.appendChild(el("p", "", `Target URL: ${report.target_url}`));
    sec1.appendChild(el("p", "", `Scan Date: ${formatDate(report.scan_date)} | Status: ${(report.status || "completed").toUpperCase()}`));
    sec1.appendChild(el("p", "", `Pages Inspected: ${overview.pages_inspected ?? pages.length} | Total Checks: ${overview.total_checks_performed ?? 0} | Issues Detected: ${issues.length}`));
    sec1.appendChild(el("p", "", overview.executive_summary || ""));
    container.appendChild(sec1);

    // Section 2: Findings & Evidence
    const sec2 = el("div", "report-section");
    sec2.appendChild(el("h3", "", "2. Issues, Evidence & Recommendations"));
    if (issues.length === 0) {
      sec2.appendChild(el("p", "muted-text", "No issues were detected during this investigation."));
    } else {
      issues.forEach((issue, idx) => {
        const block = el("div", "evidence-card");
        block.style.marginBottom = "0.75rem";
        block.appendChild(el("h4", "evidence-title", `${idx + 1}. [${issue.severity}] ${issue.name}`));
        block.appendChild(el("p", "evidence-url", `Affected URL: ${issue.affected_url}`));
        block.appendChild(el("p", "", `Observed Fact: ${issue.observed_result}`));
        if (issue.evidence) block.appendChild(el("pre", "evidence-code", issue.evidence));
        if (issue.followup_check) block.appendChild(el("p", "", `Follow-Up Check: ${issue.followup_check}`));
        block.appendChild(el("p", "", `Possible Cause (AI Hypothesis): ${issue.possible_explanation}`));
        block.appendChild(el("p", "", `Recommended Fix: ${issue.recommended_fix}`));
        sec2.appendChild(block);
      });
    }
    container.appendChild(sec2);

    // Section 3: Pages
    const sec3 = el("div", "report-section");
    sec3.appendChild(el("h3", "", "3. Pages Inspected"));
    const ul = el("ul");
    pages.forEach((p) => {
      ul.appendChild(el("li", "", `${p.url} — HTTP ${p.status_code} (${p.title || "Missing Title"})`));
    });
    sec3.appendChild(ul);
    container.appendChild(sec3);

    // Section 4: Agent Tool Trace (when present)
    if (Array.isArray(report.agent_trace) && report.agent_trace.length > 0) {
      const sec4 = el("div", "report-section");
      sec4.appendChild(el("h3", "", "4. Autonomous Agent Tool Execution Trace"));
      const traceList = el("ol");
      report.agent_trace.forEach((entry) => {
        traceList.appendChild(
          el("li", "", `${entry.tool} — ${entry.reason} (${entry.result})`)
        );
      });
      sec4.appendChild(traceList);
      if (report.robots_note) sec4.appendChild(el("p", "muted-text", `Robots Policy: ${report.robots_note}`));
      if (report.browser_note) sec4.appendChild(el("p", "muted-text", `Browser Engine: ${report.browser_note}`));
      container.appendChild(sec4);
    }
  }

  function renderHistory(items, onOpenReport) {
    const container = document.getElementById("historyContainer");
    clear(container);

    if (!items || items.length === 0) {
      container.appendChild(el("p", "muted-text", "No investigations have been recorded yet."));
      return;
    }

    const wrapper = el("div", "table-wrapper");
    const table = el("table", "data-table");
    const thead = el("thead");
    const headRow = el("tr");
    ["Website URL", "Scan Date", "Status", "Issues", "Action"].forEach((h) => headRow.appendChild(el("th", "", h)));
    thead.appendChild(headRow);
    table.appendChild(thead);

    const tbody = el("tbody");
    items.forEach((item) => {
      const tr = el("tr");
      tr.appendChild(el("td", "mono-cell", item.target_url));
      tr.appendChild(el("td", "", formatDate(item.scan_date)));

      const statusTd = el("td");
      statusTd.appendChild(el("span", "badge badge-success", (item.status || "completed").toUpperCase()));
      tr.appendChild(statusTd);

      const count = item.overview?.issues_detected ?? (item.issues ? item.issues.length : item.issues_count ?? 0);
      tr.appendChild(el("td", "", count));

      const actionTd = el("td");
      const openBtn = el("button", "btn btn-secondary", "View Report");
      openBtn.type = "button";
      openBtn.addEventListener("click", () => onOpenReport(item.investigation_id));
      actionTd.appendChild(openBtn);
      tr.appendChild(actionTd);

      tbody.appendChild(tr);
    });

    table.appendChild(tbody);
    wrapper.appendChild(table);
    container.appendChild(wrapper);
  }

  function formatMarkdownReport(report) {
    if (!report) return "";
    const overview = report.overview || {};
    const lines = [
      `# WebSentinel AI Investigation Report`,
      ``,
      `- **Target URL:** ${report.target_url}`,
      `- **Scan Date:** ${report.scan_date}`,
      `- **Status:** ${report.status}`,
      `- **Pages Inspected:** ${overview.pages_inspected ?? (report.pages || []).length}`,
      `- **Checks Performed:** ${overview.total_checks_performed ?? 0}`,
      `- **Issues Detected:** ${overview.issues_detected ?? (report.issues || []).length}`,
      ``,
      `## Investigation Summary`,
      overview.executive_summary || "",
      ``,
      `## Detected Issues & Evidence`
    ];

    (report.issues || []).forEach((issue, idx) => {
      lines.push(
        `### ${idx + 1}. [${issue.severity}] ${issue.name}`,
        `- **Affected URL:** ${issue.affected_url}`,
        `- **Observed Result (Fact):** ${issue.observed_result}`,
        `- **Evidence:** \`${issue.evidence || "N/A"}\``,
        issue.followup_check ? `- **Follow-Up Check:** ${issue.followup_check}` : "",
        `- **Possible Explanation (Hypothesis):** ${issue.possible_explanation}`,
        `- **Recommended Fix:** ${issue.recommended_fix}`,
        ``
      );
    });

    return lines.filter((l) => l !== undefined).join("\n");
  }

  global.WebSentinelRenderer = {
    renderPipelineProgress,
    renderOverview,
    renderSeverityFilters,
    renderEvidenceCards,
    renderPagesTable,
    renderFullReport,
    renderHistory,
    formatMarkdownReport
  };
})(window);

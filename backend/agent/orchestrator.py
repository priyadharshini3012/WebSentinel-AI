"""Autonomous website investigation orchestrator (Plan -> Tool Loop -> Diagnose -> Report)."""

from __future__ import annotations

from typing import Any, Callable

from backend.agent.gemini_client import GeminiClient
from backend.agent.report_builder import build_final_report
from backend.agent.tools import AgentToolkit
from backend.config import Config
from backend.security.url_validator import normalize_url, validate_public_url

ProgressCallback = Callable[[int, int, str], None]


class InvestigationOrchestrator:
    """Runs the bounded autonomous agent investigation workflow."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def run(
        self,
        investigation_id: str,
        raw_url: str,
        on_progress: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        """Execute a complete read-only investigation and return the structured report."""

        def emit(step_idx: int, percent: int, message: str) -> None:
            if on_progress:
                on_progress(step_idx, percent, message)

        # Step 0: URL & Security Validation
        emit(0, 10, "Validating target URL and SSRF security policies...")
        target_url = normalize_url(raw_url) if self.config.TESTING else validate_public_url(raw_url)

        toolkit = AgentToolkit(self.config)
        gemini = GeminiClient(self.config)

        # Step 1 & 2: Site Discovery + Static HTTP/HTML Inspection
        emit(1, 25, f"Discovering internal pages and checking robots.txt for {target_url}...")
        toolkit.run_http_discovery(target_url)
        emit(
            2,
            45,
            f"Completed static HTTP/HTML checks across {len(toolkit.pages)} page(s); "
            f"found {len(toolkit.issues)} issue(s) so far.",
        )

        # Autonomous Tool Selection Loop (bounded by MAX_AGENT_STEPS)
        for step in range(self.config.MAX_AGENT_STEPS):
            available = toolkit.get_available_actions()
            if available == ["finalize_report"]:
                break

            decision = gemini.plan_next_action(
                target_url=target_url,
                step_number=step + 1,
                completed_tools=toolkit.completed_tools,
                findings_summary=toolkit.get_findings_summary(),
                available_actions=available,
            )

            chosen_action = None
            reason = "Autonomous planner decision"
            if decision and decision.get("next_action") in available:
                chosen_action = decision["next_action"]
                reason = decision.get("reason") or reason
            else:
                # Deterministic fallback policy when AI is unconfigured/quota-limited
                if "investigate_broken_links" in available:
                    chosen_action = "investigate_broken_links"
                    reason = "Broken links detected; running targeted referrer and alternative-route follow-up."
                elif "run_browser_inspection" in available:
                    chosen_action = "run_browser_inspection"
                    reason = "Running read-only headless browser inspection for JS, asset, and UI checks."
                else:
                    chosen_action = "finalize_report"

            if chosen_action == "investigate_broken_links":
                emit(2, 55, "Running targeted follow-up checks on broken links...")
                toolkit.investigate_broken_links(reason=reason)
            elif chosen_action == "run_browser_inspection":
                emit(3, 70, "Running read-only Playwright browser inspection...")
                toolkit.run_browser_inspection(reason=reason)
            elif chosen_action == "finalize_report":
                break

        # Step 4: AI Evidence Diagnosis
        emit(4, 85, "Analyzing verified evidence with Google Gemini...")
        ai_analysis = gemini.analyze_findings(
            target_url=target_url,
            pages=toolkit.pages,
            issues=toolkit.issues,
            robots_note=toolkit.robots_note,
        )

        # Step 5: Assemble Final Report
        emit(5, 95, "Assembling structured investigation report...")
        report = build_final_report(
            investigation_id=investigation_id,
            target_url=target_url,
            pages=toolkit.pages,
            issues=toolkit.issues,
            total_checks_performed=toolkit.total_checks_performed,
            tool_trace=toolkit.tool_trace,
            robots_note=toolkit.robots_note,
            browser_note=toolkit.browser_note,
            ai_analysis=ai_analysis,
            ai_status=gemini.status,
            ai_calls_used=gemini.calls_used,
            ai_note=gemini.last_error,
        )
        emit(5, 100, "Investigation complete.")
        return report

"""Builds structured reports while keeping verified tool facts separate from AI hypotheses."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

# Deterministic fallback guidance used when Gemini is unconfigured or quota-limited
FALLBACK_GUIDANCE: dict[str, tuple[str, str]] = {
    "broken_link": (
        "The target route may have been moved, renamed, or linked with an outdated relative path.",
        "Update the anchor href on the referring page to the valid destination or configure an HTTP 301 redirect.",
    ),
    "http_error": (
        "The server rejected the request or encountered an error serving this endpoint.",
        "Inspect server route handlers and logs for this URL and ensure public pages return HTTP 200.",
    ),
    "missing_image": (
        "The image asset path may be misspelled, omitted during build/deployment, or moved to another directory.",
        "Verify the image file exists at the referenced URL and update the <img> src attribute if needed.",
    ),
    "metadata": (
        "The page template may be missing SEO <head> metadata fields or dynamic title bindings.",
        "Add a concise, unique <title> and <meta name=\"description\"> inside the page's <head>.",
    ),
    "content": (
        "The page returned very little static HTML text—either the page is incomplete or depends purely on client-side JS.",
        "Ensure meaningful primary content is rendered and accessible without errors.",
    ),
    "accessibility": (
        "HTML accessibility attributes (such as lang or img alt) were omitted in the page markup.",
        "Add lang=\"en\" (or appropriate locale) on <html> and descriptive alt text on informative <img> elements.",
    ),
    "js_error": (
        "A client-side script threw an unhandled exception or logged a runtime error during page load.",
        "Inspect the browser console stack trace and fix the failing JavaScript reference or API call.",
    ),
    "browser_network": (
        "A sub-resource (script, stylesheet, image, or API call) failed to load while rendering the page.",
        "Check the failing asset URL and server/CORS configuration so all required page resources load with HTTP 200.",
    ),
    "ui_control": (
        "An interactive button or link uses a placeholder href or lacks an accessible label.",
        "Wire placeholder links to real destinations/handlers and ensure all buttons have visible text or aria-label.",
    ),
    "browser_load": (
        "The headless browser timed out or could not complete navigation for this page.",
        "Verify page availability, TLS configuration, and response time.",
    ),
}


def build_final_report(
    *,
    investigation_id: str,
    target_url: str,
    pages: list[dict[str, Any]],
    issues: list[dict[str, Any]],
    total_checks_performed: int,
    tool_trace: list[dict[str, str]],
    robots_note: str,
    browser_note: str,
    ai_analysis: dict[str, Any] | None,
    ai_status: str,
    ai_calls_used: int,
    ai_note: str | None = None,
) -> dict[str, Any]:
    """
    Assemble the final investigation report.
    Tool-observed fields (`observed_result`, `evidence`, `affected_url`, `followup_check`)
    are preserved verbatim; AI output only populates hypotheses and recommendations.
    """
    ai_by_id: dict[str, dict[str, Any]] = {}
    if ai_analysis and isinstance(ai_analysis.get("issue_analyses"), list):
        for item in ai_analysis["issue_analyses"]:
            if isinstance(item, dict) and item.get("id"):
                ai_by_id[str(item["id"])] = item

    enriched_issues: list[dict[str, Any]] = []
    for raw in issues:
        category = raw.get("category", "http_error")
        fallback_cause, fallback_fix = FALLBACK_GUIDANCE.get(
            category,
            (
                "Observed technical issue detected by automated inspection.",
                "Review the affected URL and evidence snippet to resolve the underlying defect.",
            ),
        )
        ai_item = ai_by_id.get(raw["id"], {})

        explanation = (ai_item.get("possible_explanation") or "").strip() or fallback_cause
        uncertainty = (ai_item.get("evidence_vs_uncertainty") or "").strip()
        if uncertainty:
            explanation = f"{explanation} ({uncertainty})"

        fix = (ai_item.get("recommended_fix") or "").strip() or fallback_fix

        enriched_issues.append({
            "id": raw["id"],
            "name": raw["name"],
            "severity": raw["severity"],
            "affected_url": raw["affected_url"],
            "observed_result": raw["observed_result"],
            "evidence": raw["evidence"],
            "followup_check": raw.get("followup_check"),
            "possible_explanation": explanation,
            "recommended_fix": fix,
        })

    # Recompute per-page issue counts from merged issue list
    page_issue_counts: dict[str, int] = {}
    for iss in enriched_issues:
        url = iss["affected_url"]
        page_issue_counts[url] = page_issue_counts.get(url, 0) + 1

    final_pages = []
    for page in pages:
        updated = dict(page)
        updated["issues_count"] = max(page.get("issues_count", 0), page_issue_counts.get(page["url"], 0))
        final_pages.append(updated)

    ai_summary = (ai_analysis or {}).get("executive_summary", "").strip() if ai_analysis else ""
    if not ai_summary:
        ai_summary = (
            f"Inspected {len(final_pages)} page(s) across {total_checks_performed} checks and detected "
            f"{len(enriched_issues)} issue(s). "
            + (ai_note if ai_note else "Explanations above are grounded in observed inspection evidence.")
        )

    followups_count = sum(1 for i in enriched_issues if i.get("followup_check"))

    return {
        "investigation_id": investigation_id,
        "is_demo": False,
        "target_url": target_url,
        "scan_date": datetime.now(timezone.utc).isoformat(),
        "status": "completed",
        "ai_status": ai_status,
        "ai_calls_used": ai_calls_used,
        "robots_note": robots_note,
        "browser_note": browser_note,
        "agent_trace": tool_trace,
        "overview": {
            "pages_inspected": len(final_pages),
            "total_checks_performed": total_checks_performed,
            "issues_detected": len(enriched_issues),
            "agent_followups": followups_count,
            "executive_summary": ai_summary,
        },
        "pages": final_pages,
        "issues": enriched_issues,
    }

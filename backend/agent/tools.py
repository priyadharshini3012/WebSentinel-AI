"""Backend tool registry exposed to the autonomous investigation agent."""

from __future__ import annotations

from typing import Any

from backend.config import Config
from backend.inspector.browser_inspector import ReadOnlyBrowserInspector
from backend.inspector.http_crawler import HttpSiteInspector


class AgentToolkit:
    """Encapsulates real read-only inspection tools and tracks tool execution state."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.http_inspector = HttpSiteInspector(config)
        self.browser_inspector = ReadOnlyBrowserInspector(config)

        self.target_url: str = ""
        self.robots_note: str = ""
        self.pages: list[dict[str, Any]] = []
        self.issues: list[dict[str, Any]] = []
        self.total_checks_performed: int = 0
        self.browser_note: str = "Browser check not run."
        self.completed_tools: list[str] = []
        self.tool_trace: list[dict[str, str]] = []

    def run_http_discovery(self, target_url: str, reason: str = "Initial site discovery and static checks") -> dict[str, Any]:
        """Crawl reachable internal pages and collect HTTP/HTML evidence."""
        self.target_url = target_url
        result = self.http_inspector.crawl_and_inspect(target_url)
        self.robots_note = result["robots_note"]
        self.pages = result["pages"]
        self.issues.extend(result["issues"])
        self.total_checks_performed += result["total_checks_performed"]
        self.completed_tools.append("crawl_and_inspect_site")
        self.tool_trace.append({
            "tool": "crawl_and_inspect_site",
            "reason": reason,
            "result": f"Crawled {len(self.pages)} page(s), found {len(result['issues'])} static issue(s).",
        })
        return result

    def run_browser_inspection(self, reason: str = "Verify rendered DOM, JS errors, and UI controls") -> dict[str, Any]:
        """Run read-only Playwright inspection on up to 4 discovered HTTP 2xx pages."""
        candidate_urls = [p["url"] for p in self.pages if 200 <= p.get("status_code", 0) < 400]
        if not candidate_urls and self.target_url:
            candidate_urls = [self.target_url]

        result = self.browser_inspector.inspect_pages(candidate_urls, max_browser_pages=4)
        self.browser_note = result.get("note", "")
        self.total_checks_performed += result.get("checks_performed", 0)

        existing_keys = {(i["name"], i["affected_url"]) for i in self.issues}
        added_count = 0
        for issue in result.get("issues", []):
            key = (issue["name"], issue["affected_url"])
            if key not in existing_keys:
                self.issues.append(issue)
                existing_keys.add(key)
                added_count += 1

        self.completed_tools.append("run_browser_inspection")
        self.tool_trace.append({
            "tool": "run_browser_inspection",
            "reason": reason,
            "result": f"{self.browser_note} Added {added_count} browser-specific issue(s).",
        })
        return result

    def investigate_broken_links(self, reason: str = "Investigate 404/broken link causes and alternatives") -> dict[str, Any]:
        """Perform targeted follow-up analysis on any detected broken links or HTTP 404s."""
        followups_done = 0
        for issue in self.issues:
            if issue.get("category") in ("broken_link", "http_error") and not issue.get("followup_check"):
                details = self.http_inspector.investigate_broken_link(
                    broken_url=issue["affected_url"],
                    referring_page=issue.get("referring_page"),
                )
                parts: list[str] = []
                if details["referring_page"]:
                    parts.append(f"Referrer: {details['referring_page']}")
                if details["malformed_indicators"]:
                    parts.append("URL anomalies: " + "; ".join(details["malformed_indicators"]))
                else:
                    parts.append("URL syntax appears well-formed (no obvious path typo/spaces)")
                if details["alternative_valid_urls"]:
                    parts.append("Possible valid alternatives on site: " + ", ".join(details["alternative_valid_urls"]))
                else:
                    parts.append("No similar valid route found among crawled pages")

                issue["followup_check"] = ". ".join(parts) + "."
                followups_done += 1

        self.completed_tools.append("investigate_broken_links")
        self.tool_trace.append({
            "tool": "investigate_broken_links",
            "reason": reason,
            "result": f"Completed targeted follow-up checks on {followups_done} broken/error URL(s).",
        })
        return {"followups_done": followups_done}

    def get_available_actions(self) -> list[str]:
        """Return permitted actions not yet run, plus finalize_report."""
        actions: list[str] = []
        has_broken = any(
            i.get("category") in ("broken_link", "http_error") and not i.get("followup_check")
            for i in self.issues
        )
        if has_broken and "investigate_broken_links" not in self.completed_tools:
            actions.append("investigate_broken_links")
        if "run_browser_inspection" not in self.completed_tools:
            actions.append("run_browser_inspection")
        actions.append("finalize_report")
        return actions

    def get_findings_summary(self) -> dict[str, Any]:
        """Compact summary passed to the planner without sending large HTML blobs."""
        by_category: dict[str, int] = {}
        for issue in self.issues:
            cat = issue.get("category", "other")
            by_category[cat] = by_category.get(cat, 0) + 1
        return {
            "pages_crawled": len(self.pages),
            "issues_so_far": len(self.issues),
            "issues_by_category": by_category,
            "robots_note": self.robots_note,
        }

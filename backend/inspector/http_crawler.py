"""Static HTTP website discovery and technical inspection engine."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from difflib import get_close_matches
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from backend.config import Config
from backend.security.url_validator import (
    ResponseTooLargeError,
    RobotsPolicy,
    UnsafeURLError,
    normalize_url,
    safe_fetch,
)


@dataclass
class InspectionIssue:
    """Raw technical finding backed directly by observed evidence."""

    id: str
    name: str
    severity: str
    affected_url: str
    observed_result: str
    evidence: str
    category: str
    referring_page: str | None = None
    followup_check: str | None = None


@dataclass
class PageRecord:
    """Metadata and summary of a single crawled page."""

    url: str
    status_code: int
    title: str
    meta_description: str
    load_time_ms: int
    word_count: int
    issues_count: int = 0
    internal_links: list[dict[str, str]] = field(default_factory=list)
    image_urls: list[dict[str, str]] = field(default_factory=list)


class HttpSiteInspector:
    """Discovers internal pages and runs read-only HTTP + BeautifulSoup checks."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.session = requests.Session()
        self.robots = RobotsPolicy(user_agent=config.USER_AGENT)
        self.pages: list[PageRecord] = []
        self.issues: list[InspectionIssue] = []
        self.total_checks_performed: int = 0
        self.skipped_by_robots: list[str] = []
        self._issue_counter = 0
        self._checked_asset_cache: dict[str, tuple[int, str]] = {}

    def _next_issue_id(self) -> str:
        self._issue_counter += 1
        return f"http-iss-{self._issue_counter}"

    def _record_issue(self, issue: InspectionIssue) -> None:
        # Deduplicate by (name, affected_url)
        for existing in self.issues:
            if existing.name == issue.name and existing.affected_url == issue.affected_url:
                return
        self.issues.append(issue)

    def crawl_and_inspect(self, start_url: str) -> dict[str, Any]:
        """Discover internal pages up to configured limits and collect technical evidence."""
        skip_ssrf = self.config.TESTING
        canonical_start = normalize_url(start_url)
        start_netloc = urlparse(canonical_start).netloc.lower()

        self.robots.load(
            self.session,
            canonical_start,
            timeout=self.config.REQUEST_TIMEOUT_SECONDS,
            skip_ssrf_check=skip_ssrf,
        )

        queue: deque[tuple[str, int, str | None]] = deque([(canonical_start, 0, None)])
        visited: set[str] = set()
        link_referrers: list[tuple[str, str, str]] = []  # (target_url, referring_page, anchor_html)

        while queue and len(self.pages) < self.config.MAX_PAGES:
            current_url, depth, referrer = queue.popleft()
            if current_url in visited:
                continue
            visited.add(current_url)

            if not self.robots.is_allowed(current_url):
                self.skipped_by_robots.append(current_url)
                continue

            if len(self.pages) > 0 and self.config.RATE_LIMIT_DELAY_SECONDS > 0:
                time.sleep(self.config.RATE_LIMIT_DELAY_SECONDS)

            page_record, discovered_links = self._inspect_page(current_url, referrer, skip_ssrf)
            if page_record is not None:
                self.pages.append(page_record)

            if depth < self.config.MAX_CRAWL_DEPTH:
                for link_info in discovered_links:
                    target = link_info["url"]
                    target_netloc = urlparse(target).netloc.lower()
                    if target_netloc == start_netloc:
                        link_referrers.append((target, current_url, link_info["snippet"]))
                        if target not in visited and len(visited) + len(queue) < self.config.MAX_PAGES * 3:
                            queue.append((target, depth + 1, current_url))

        # Verify discovered internal links that were not directly crawled (e.g., due to max_pages/depth)
        crawled_map = {p.url: p for p in self.pages}
        checked_links: set[str] = set(crawled_map.keys())
        for target_url, ref_page, snippet in link_referrers:
            if target_url in checked_links:
                # If already crawled and had >= 400, attach referrer if missing
                existing_page = crawled_map.get(target_url)
                if existing_page and existing_page.status_code >= 400:
                    self._record_issue(
                        InspectionIssue(
                            id=self._next_issue_id(),
                            name=f"Broken Internal Link (HTTP {existing_page.status_code})",
                            severity="Critical" if existing_page.status_code >= 500 else "High",
                            affected_url=target_url,
                            observed_result=f"HTTP {existing_page.status_code} returned when requesting internal link.",
                            evidence=f"{snippet} on referring page {ref_page}",
                            category="broken_link",
                            referring_page=ref_page,
                        )
                    )
                continue

            checked_links.add(target_url)
            if not self.robots.is_allowed(target_url):
                continue

            status_code, note = self._probe_url(target_url, skip_ssrf)
            self.total_checks_performed += 1
            if status_code == 0 or status_code >= 400:
                self._record_issue(
                    InspectionIssue(
                        id=self._next_issue_id(),
                        name=f"Broken Internal Link (HTTP {status_code or 'Error'})",
                        severity="High" if status_code == 404 else "Critical",
                        affected_url=target_url,
                        observed_result=note,
                        evidence=f"{snippet} found on {ref_page}",
                        category="broken_link",
                        referring_page=ref_page,
                    )
                )

        return {
            "target_url": canonical_start,
            "robots_note": self.robots.fetch_note,
            "skipped_by_robots": self.skipped_by_robots,
            "pages": [self._page_to_dict(p) for p in self.pages],
            "issues": [self._issue_to_dict(i) for i in self.issues],
            "total_checks_performed": self.total_checks_performed,
        }

    def _inspect_page(
        self, url: str, referrer: str | None, skip_ssrf: bool
    ) -> tuple[PageRecord | None, list[dict[str, str]]]:
        """Fetch and inspect a single HTML page."""
        start_t = time.perf_counter()
        try:
            res = safe_fetch(
                self.session,
                url,
                method="GET",
                timeout=self.config.REQUEST_TIMEOUT_SECONDS,
                max_bytes=self.config.MAX_RESPONSE_BYTES,
                user_agent=self.config.USER_AGENT,
                skip_ssrf_check=skip_ssrf,
            )
            elapsed_ms = int((time.perf_counter() - start_t) * 1000)
            self.total_checks_performed += 1
        except (UnsafeURLError, ResponseTooLargeError, requests.RequestException) as exc:
            elapsed_ms = int((time.perf_counter() - start_t) * 1000)
            self.total_checks_performed += 1
            self._record_issue(
                InspectionIssue(
                    id=self._next_issue_id(),
                    name="HTTP Request Failed",
                    severity="High",
                    affected_url=url,
                    observed_result=f"Request failed: {exc}",
                    evidence=f"Requested from referrer: {referrer or 'initial target'}",
                    category="http_error",
                    referring_page=referrer,
                )
            )
            return PageRecord(url=url, status_code=0, title="", meta_description="", load_time_ms=elapsed_ms, word_count=0, issues_count=1), []

        issues_before = len(self.issues)

        if res.status_code >= 400:
            self._record_issue(
                InspectionIssue(
                    id=self._next_issue_id(),
                    name=f"HTTP Error {res.status_code}",
                    severity="Critical" if res.status_code >= 500 else "High",
                    affected_url=res.final_url,
                    observed_result=f"Server returned HTTP {res.status_code} for {res.final_url}.",
                    evidence=f"Status: {res.status_code}; Referrer: {referrer or 'direct target URL'}",
                    category="http_error",
                    referring_page=referrer,
                )
            )
            return (
                PageRecord(
                    url=res.final_url,
                    status_code=res.status_code,
                    title="",
                    meta_description="",
                    load_time_ms=elapsed_ms,
                    word_count=0,
                    issues_count=len(self.issues) - issues_before,
                ),
                [],
            )

        # Skip deep HTML parsing for non-HTML responses
        if "text/html" not in res.content_type.lower() and "application/xhtml+xml" not in res.content_type.lower():
            return (
                PageRecord(
                    url=res.final_url,
                    status_code=res.status_code,
                    title=f"({res.content_type or 'non-HTML'})",
                    meta_description="",
                    load_time_ms=elapsed_ms,
                    word_count=0,
                ),
                [],
            )

        soup = BeautifulSoup(res.text, "html.parser")

        # 1. Title check
        self.total_checks_performed += 1
        title_tag = soup.find("title")
        title_text = title_tag.get_text(strip=True) if title_tag else ""
        if not title_text:
            self._record_issue(
                InspectionIssue(
                    id=self._next_issue_id(),
                    name="Missing Page Title",
                    severity="Medium",
                    affected_url=res.final_url,
                    observed_result="Page <title> tag is missing or empty.",
                    evidence=f"Parsed <head>: title={repr(title_text)}",
                    category="metadata",
                )
            )

        # 2. Meta description check
        self.total_checks_performed += 1
        meta_desc_tag = soup.find("meta", attrs={"name": lambda v: v and v.lower() == "description"})
        meta_desc = (meta_desc_tag.get("content") or "").strip() if meta_desc_tag else ""
        if not meta_desc:
            self._record_issue(
                InspectionIssue(
                    id=self._next_issue_id(),
                    name="Missing Meta Description",
                    severity="Low",
                    affected_url=res.final_url,
                    observed_result="No non-empty <meta name=\"description\"> found in <head>.",
                    evidence=f"meta[name=description] content={repr(meta_desc)}",
                    category="metadata",
                )
            )

        # 3. Empty / thin content check
        self.total_checks_performed += 1
        body_soup = BeautifulSoup(res.text, "html.parser")
        for tag in body_soup(["script", "style", "noscript"]):
            tag.decompose()
        visible_text = " ".join(body_soup.get_text(" ", strip=True).split())
        word_count = len(visible_text.split()) if visible_text else 0
        if len(visible_text) < 40:
            self._record_issue(
                InspectionIssue(
                    id=self._next_issue_id(),
                    name="Empty or Incomplete Page Content",
                    severity="High",
                    affected_url=res.final_url,
                    observed_result=f"Extracted visible text contains only {len(visible_text)} characters ({word_count} words).",
                    evidence=f"Visible text sample: {repr(visible_text[:120])}",
                    category="content",
                )
            )

        # 4. Accessibility checks: html[lang], img[alt], h1 presence
        self.total_checks_performed += 1
        html_tag = soup.find("html")
        if html_tag is not None and not (html_tag.get("lang") or "").strip():
            self._record_issue(
                InspectionIssue(
                    id=self._next_issue_id(),
                    name="Missing HTML lang Attribute",
                    severity="Low",
                    affected_url=res.final_url,
                    observed_result="Root <html> element lacks a lang attribute (e.g., lang=\"en\").",
                    evidence="<html> element attributes do not include 'lang'.",
                    category="accessibility",
                )
            )

        # 5. Images: missing src, broken image URLs, missing alt attribute
        missing_alt_snippets: list[str] = []
        image_records: list[dict[str, str]] = []
        for img in soup.find_all("img"):
            raw_src = (img.get("src") or "").strip()
            snippet = str(img)[:160]
            if not img.has_attr("alt"):
                missing_alt_snippets.append(snippet)

            if not raw_src:
                self._record_issue(
                    InspectionIssue(
                        id=self._next_issue_id(),
                        name="Image Tag Missing src Attribute",
                        severity="Medium",
                        affected_url=res.final_url,
                        observed_result="Found <img> tag with empty or missing src attribute.",
                        evidence=snippet,
                        category="missing_image",
                    )
                )
                continue

            if raw_src.startswith("data:"):
                continue

            abs_img_url = urljoin(res.final_url, raw_src)
            image_records.append({"url": abs_img_url, "snippet": snippet})
            self.total_checks_performed += 1
            img_status, img_note = self._probe_url(abs_img_url, skip_ssrf)
            if img_status == 0 or img_status >= 400:
                self._record_issue(
                    InspectionIssue(
                        id=self._next_issue_id(),
                        name=f"Missing or Broken Image (HTTP {img_status or 'Error'})",
                        severity="High",
                        affected_url=abs_img_url,
                        observed_result=img_note,
                        evidence=f"{snippet} referenced on {res.final_url}",
                        category="missing_image",
                        referring_page=res.final_url,
                    )
                )

        if missing_alt_snippets:
            self.total_checks_performed += 1
            self._record_issue(
                InspectionIssue(
                    id=self._next_issue_id(),
                    name="Images Missing alt Attribute",
                    severity="Low",
                    affected_url=res.final_url,
                    observed_result=f"{len(missing_alt_snippets)} <img> element(s) missing the alt attribute.",
                    evidence=f"First example: {missing_alt_snippets[0]}",
                    category="accessibility",
                )
            )

        # 6. Collect internal <a href> links
        discovered_links: list[dict[str, str]] = []
        for anchor in soup.find_all("a", href=True):
            raw_href = (anchor.get("href") or "").strip()
            if not raw_href or raw_href.startswith(("#", "mailto:", "tel:", "javascript:")):
                continue
            abs_link = urljoin(res.final_url, raw_href)
            try:
                norm_link = normalize_url(abs_link)
            except UnsafeURLError:
                continue
            discovered_links.append({
                "url": norm_link,
                "text": anchor.get_text(" ", strip=True)[:80],
                "snippet": str(anchor)[:160],
            })

        page_record = PageRecord(
            url=res.final_url,
            status_code=res.status_code,
            title=title_text,
            meta_description=meta_desc,
            load_time_ms=elapsed_ms,
            word_count=word_count,
            issues_count=len(self.issues) - issues_before,
            internal_links=discovered_links,
            image_urls=image_records,
        )
        return page_record, discovered_links

    def _probe_url(self, url: str, skip_ssrf: bool) -> tuple[int, str]:
        """Check availability of a link or image URL using HEAD with GET fallback."""
        if url in self._checked_asset_cache:
            return self._checked_asset_cache[url]

        try:
            res = safe_fetch(
                self.session,
                url,
                method="HEAD",
                timeout=self.config.REQUEST_TIMEOUT_SECONDS,
                max_bytes=self.config.MAX_RESPONSE_BYTES,
                user_agent=self.config.USER_AGENT,
                skip_ssrf_check=skip_ssrf,
            )
            if res.status_code in (405, 501):
                res = safe_fetch(
                    self.session,
                    url,
                    method="GET",
                    timeout=self.config.REQUEST_TIMEOUT_SECONDS,
                    max_bytes=self.config.MAX_RESPONSE_BYTES,
                    user_agent=self.config.USER_AGENT,
                    skip_ssrf_check=skip_ssrf,
                )
            result = (res.status_code, f"HTTP {res.status_code} returned for {url}")
        except (UnsafeURLError, ResponseTooLargeError, requests.RequestException) as exc:
            result = (0, f"Request error checking {url}: {exc}")

        self._checked_asset_cache[url] = result
        return result

    def investigate_broken_link(self, broken_url: str, referring_page: str | None = None) -> dict[str, Any]:
        """
        Focused follow-up tool used when a broken link is detected:
        - Checks whether the URL looks malformed.
        - Inspects the referring page context.
        - Searches crawled valid routes for close alternative URLs.
        """
        parsed = urlparse(broken_url)
        malformed_reasons: list[str] = []
        if "//" in parsed.path:
            malformed_reasons.append("Contains duplicate slashes ('//') in path.")
        if " " in broken_url or "%20" in broken_url:
            malformed_reasons.append("Contains whitespace in URL path.")
        if parsed.path != parsed.path.lower():
            malformed_reasons.append("Contains uppercase path segments (case-sensitive server mismatch risk).")
        if parsed.path.endswith((".htm", ".html")) is False and "." not in parsed.path.split("/")[-1]:
            pass

        valid_candidates = [p.url for p in self.pages if 200 <= p.status_code < 400]
        close_matches = get_close_matches(broken_url, valid_candidates, n=3, cutoff=0.45)

        anchor_contexts: list[str] = []
        if referring_page:
            for page in self.pages:
                if page.url == referring_page:
                    for link in page.internal_links:
                        if link["url"] == broken_url:
                            anchor_contexts.append(link["snippet"])

        return {
            "broken_url": broken_url,
            "referring_page": referring_page,
            "malformed_indicators": malformed_reasons,
            "anchor_contexts": anchor_contexts,
            "alternative_valid_urls": close_matches,
        }

    @staticmethod
    def _page_to_dict(page: PageRecord) -> dict[str, Any]:
        return {
            "url": page.url,
            "status_code": page.status_code,
            "title": page.title,
            "meta_description": page.meta_description,
            "load_time_ms": page.load_time_ms,
            "word_count": page.word_count,
            "issues_count": page.issues_count,
        }

    @staticmethod
    def _issue_to_dict(issue: InspectionIssue) -> dict[str, Any]:
        return {
            "id": issue.id,
            "name": issue.name,
            "severity": issue.severity,
            "affected_url": issue.affected_url,
            "observed_result": issue.observed_result,
            "evidence": issue.evidence,
            "category": issue.category,
            "referring_page": issue.referring_page,
            "followup_check": issue.followup_check,
        }

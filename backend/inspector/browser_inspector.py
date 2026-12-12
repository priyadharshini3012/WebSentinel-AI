"""Read-only Playwright browser automation for rendered DOM, console, and UI checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend.config import Config
from backend.security.url_validator import UnsafeURLError, validate_public_url


@dataclass
class BrowserPageObservation:
    """Observed browser-level facts for a single rendered URL."""

    url: str
    loaded: bool
    rendered_text_length: int
    console_errors: list[str] = field(default_factory=list)
    page_errors: list[str] = field(default_factory=list)
    failed_requests: list[dict[str, Any]] = field(default_factory=list)
    broken_images: list[str] = field(default_factory=list)
    suspicious_buttons: list[dict[str, str]] = field(default_factory=list)
    error_message: str | None = None


class ReadOnlyBrowserInspector:
    """
    Uses headless Chromium via Playwright strictly for read-only inspection.
    Does NOT fill or submit forms, mutate state, or navigate to private networks.
    """

    def __init__(self, config: Config) -> None:
        self.config = config

    def inspect_pages(self, urls: list[str], max_browser_pages: int = 4) -> dict[str, Any]:
        """Inspect up to `max_browser_pages` URLs in a read-only headless browser."""
        targets = urls[:max_browser_pages]
        if not targets:
            return {
                "available": True,
                "pages_checked": 0,
                "observations": [],
                "issues": [],
                "checks_performed": 0,
                "note": "No URLs provided for browser inspection.",
            }

        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            return {
                "available": False,
                "pages_checked": 0,
                "observations": [],
                "issues": [],
                "checks_performed": 0,
                "note": f"Playwright is not installed: {exc}",
            }

        observations: list[BrowserPageObservation] = []
        issues: list[dict[str, Any]] = []
        checks_performed = 0
        issue_seq = 0

        def next_id() -> str:
            nonlocal issue_seq
            issue_seq += 1
            return f"pw-iss-{issue_seq}"

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(
                    user_agent=self.config.USER_AGENT,
                    viewport={"width": 1280, "height": 800},
                )

                # SSRF guard on all browser-initiated network requests
                if not self.config.TESTING:
                    def _route_guard(route: Any) -> None:
                        req_url = route.request.url
                        if req_url.startswith(("data:", "blob:")):
                            route.continue_()
                            return
                        try:
                            validate_public_url(req_url)
                            route.continue_()
                        except UnsafeURLError:
                            route.abort("accessdenied")

                    context.route("**/*", _route_guard)

                timeout_ms = self.config.REQUEST_TIMEOUT_SECONDS * 1000

                for url in targets:
                    obs = self._inspect_single_page(context, url, timeout_ms)
                    observations.append(obs)
                    checks_performed += 4  # console, network, images, interactive UI

                    if not obs.loaded and obs.error_message:
                        issues.append({
                            "id": next_id(),
                            "name": "Browser Page Load Failure",
                            "severity": "High",
                            "affected_url": url,
                            "observed_result": f"Playwright failed to load page: {obs.error_message}",
                            "evidence": f"Headless Chromium navigation error on {url}",
                            "category": "browser_load",
                            "referring_page": None,
                            "followup_check": None,
                        })
                        continue

                    if obs.console_errors or obs.page_errors:
                        combined = obs.page_errors + obs.console_errors
                        issues.append({
                            "id": next_id(),
                            "name": "JavaScript Console / Runtime Errors",
                            "severity": "Medium",
                            "affected_url": url,
                            "observed_result": f"Detected {len(combined)} browser console/runtime error(s).",
                            "evidence": combined[0][:240],
                            "category": "js_error",
                            "referring_page": None,
                            "followup_check": None,
                        })

                    for failed in obs.failed_requests[:5]:
                        issues.append({
                            "id": next_id(),
                            "name": f"Failed Browser Asset Request ({failed.get('status', 'ERR')})",
                            "severity": "High",
                            "affected_url": failed["url"],
                            "observed_result": f"Browser received {failed.get('status', 'network failure')} for {failed.get('resource_type', 'resource')}.",
                            "evidence": f"Triggered while rendering {url}",
                            "category": "browser_network",
                            "referring_page": url,
                            "followup_check": None,
                        })

                    if obs.broken_images:
                        issues.append({
                            "id": next_id(),
                            "name": "Unrendered Broken Images in DOM",
                            "severity": "High",
                            "affected_url": obs.broken_images[0],
                            "observed_result": f"{len(obs.broken_images)} rendered <img> element(s) reported naturalWidth === 0.",
                            "evidence": f"Broken image src on {url}: {obs.broken_images[0]}",
                            "category": "missing_image",
                            "referring_page": url,
                            "followup_check": None,
                        })

                    if obs.suspicious_buttons:
                        sample = obs.suspicious_buttons[0]
                        issues.append({
                            "id": next_id(),
                            "name": "Potentially Non-Functional or Inaccessible Interactive Controls",
                            "severity": "Medium",
                            "affected_url": url,
                            "observed_result": f"Found {len(obs.suspicious_buttons)} control(s) with placeholder href/missing action or missing accessible label.",
                            "evidence": f"{sample['reason']}: {sample['snippet']}",
                            "category": "ui_control",
                            "referring_page": url,
                            "followup_check": None,
                        })

                context.close()
                browser.close()
        except Exception as exc:
            return {
                "available": False,
                "pages_checked": len(observations),
                "observations": [self._obs_to_dict(o) for o in observations],
                "issues": issues,
                "checks_performed": checks_performed,
                "note": f"Playwright browser check unavailable: {exc}",
            }

        return {
            "available": True,
            "pages_checked": len(observations),
            "observations": [self._obs_to_dict(o) for o in observations],
            "issues": issues,
            "checks_performed": checks_performed,
            "note": f"Inspected {len(observations)} page(s) in read-only headless Chromium.",
        }

    def _inspect_single_page(self, context: Any, url: str, timeout_ms: int) -> BrowserPageObservation:
        obs = BrowserPageObservation(url=url, loaded=False, rendered_text_length=0)
        page = context.new_page()

        page.on("console", lambda msg: obs.console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: obs.page_errors.append(str(err)))
        page.on(
            "response",
            lambda resp: obs.failed_requests.append({
                "url": resp.url,
                "status": resp.status,
                "resource_type": resp.request.resource_type,
            })
            if resp.status >= 400
            else None,
        )
        page.on(
            "requestfailed",
            lambda req: obs.failed_requests.append({
                "url": req.url,
                "status": "FAILED",
                "resource_type": req.resource_type,
            }),
        )

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            page.wait_for_timeout(450)
            obs.loaded = True

            # Read-only DOM inspection script (no mutations)
            dom_info = page.evaluate(
                """() => {
                    const bodyText = (document.body && document.body.innerText) ? document.body.innerText.trim() : "";
                    const brokenImages = Array.from(document.querySelectorAll("img"))
                        .filter(img => img.complete && img.naturalWidth === 0 && img.getAttribute("src"))
                        .map(img => img.src || img.getAttribute("src"));

                    const suspiciousButtons = [];
                    document.querySelectorAll("a, button").forEach(el => {
                        const tag = el.tagName.toLowerCase();
                        const text = (el.innerText || "").trim();
                        const aria = (el.getAttribute("aria-label") || el.getAttribute("title") || "").trim();
                        const href = (el.getAttribute("href") || "").trim();

                        if (tag === "a" && (href === "#" || href.toLowerCase().startsWith("javascript:void"))) {
                            suspiciousButtons.push({
                                reason: "Placeholder anchor href",
                                snippet: el.outerHTML.slice(0, 140)
                            });
                        } else if (tag === "button" && !text && !aria) {
                            suspiciousButtons.push({
                                reason: "Button missing visible text and aria-label",
                                snippet: el.outerHTML.slice(0, 140)
                            });
                        }
                    });

                    return {
                        renderedTextLength: bodyText.length,
                        brokenImages: brokenImages.slice(0, 10),
                        suspiciousButtons: suspiciousButtons.slice(0, 10)
                    };
                }"""
            )
            obs.rendered_text_length = dom_info.get("renderedTextLength", 0)
            obs.broken_images = dom_info.get("brokenImages", [])
            obs.suspicious_buttons = dom_info.get("suspiciousButtons", [])
        except Exception as exc:
            obs.error_message = str(exc)
        finally:
            page.close()

        return obs

    @staticmethod
    def _obs_to_dict(obs: BrowserPageObservation) -> dict[str, Any]:
        return {
            "url": obs.url,
            "loaded": obs.loaded,
            "rendered_text_length": obs.rendered_text_length,
            "console_errors_count": len(obs.console_errors),
            "page_errors_count": len(obs.page_errors),
            "failed_requests_count": len(obs.failed_requests),
            "broken_images_count": len(obs.broken_images),
            "suspicious_buttons_count": len(obs.suspicious_buttons),
        }

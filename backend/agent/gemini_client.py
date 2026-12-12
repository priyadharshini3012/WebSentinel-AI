"""Google Gemini API integration with strict call budgeting and quota-safe fallbacks."""

from __future__ import annotations

import json
from typing import Any

from backend.config import Config


class GeminiClient:
    """
    Wrapper around the official google-genai SDK.
    Enforces MAX_AI_CALLS_PER_SCAN and handles missing keys or free-tier quota
    exhaustion gracefully without any paid fallback provider.
    """

    def __init__(self, config: Config) -> None:
        self.config = config
        self.calls_used: int = 0
        self.status: str = "ready" if config.GEMINI_API_KEY else "unconfigured"
        self.last_error: str | None = None
        self._client: Any = None

    def _get_client(self) -> Any:
        if not self.config.GEMINI_API_KEY:
            self.status = "unconfigured"
            return None
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=self.config.GEMINI_API_KEY)
        return self._client

    def can_call(self) -> bool:
        if not self.config.GEMINI_API_KEY:
            self.status = "unconfigured"
            return False
        if self.status == "quota_exhausted":
            return False
        if self.calls_used >= self.config.MAX_AI_CALLS_PER_SCAN:
            self.status = "budget_reached"
            return False
        return True

    def _generate_json(self, system_instruction: str, user_payload: dict[str, Any]) -> dict[str, Any] | None:
        """Send a bounded JSON-structured request to Gemini."""
        if not self.can_call():
            return None

        client = self._get_client()
        if client is None:
            return None

        self.calls_used += 1
        try:
            from google.genai import types

            response = client.models.generate_content(
                model=self.config.GEMINI_MODEL,
                contents=json.dumps(user_payload, ensure_ascii=False),
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
            )
            raw_text = (response.text or "").strip()
            if not raw_text:
                return None
            self.status = "active"
            return json.loads(raw_text)
        except Exception as exc:
            err_str = str(exc)
            lower = err_str.lower()
            if "429" in lower or "quota" in lower or "resource_exhausted" in lower:
                self.status = "quota_exhausted"
                self.last_error = "Gemini free-tier API quota exhausted; continuing with factual tool evidence."
            else:
                self.status = "error"
                self.last_error = f"Gemini API error: {err_str[:220]}"
            return None

    def plan_next_action(
        self,
        target_url: str,
        step_number: int,
        completed_tools: list[str],
        findings_summary: dict[str, Any],
        available_actions: list[str],
    ) -> dict[str, Any] | None:
        """
        Ask Gemini to choose the next permitted investigation action based on current evidence.
        Returns None if unconfigured, over budget, or quota-limited.
        """
        system_prompt = (
            "You are WebSentinel AI, an autonomous read-only website investigation planner. "
            "Choose the single best next action from `available_actions` based on current evidence. "
            "Never invent findings. Respond with valid JSON containing keys: "
            "`next_action` (string from available_actions), `reason` (short string), and "
            "`target_param` (optional string such as a broken URL to investigate)."
        )
        payload = {
            "target_url": target_url,
            "step_number": step_number,
            "completed_tools": completed_tools,
            "findings_summary": findings_summary,
            "available_actions": available_actions,
        }
        return self._generate_json(system_prompt, payload)

    def analyze_findings(
        self,
        target_url: str,
        pages: list[dict[str, Any]],
        issues: list[dict[str, Any]],
        robots_note: str,
    ) -> dict[str, Any] | None:
        """
        Ask Gemini to synthesize possible causes, recommended fixes, and an executive summary
        strictly grounded in the provided tool-observed issues.
        """
        system_prompt = (
            "You are WebSentinel AI, a meticulous software engineering diagnostics analyst. "
            "Given ONLY verified tool observations (`issues` and `pages`), provide hypotheses and fixes. "
            "RULES: "
            "1) Never invent new URLs, status codes, or facts not in the input. "
            "2) Clearly distinguish observed facts from possible causes. "
            "3) Return valid JSON with keys: "
            "`executive_summary` (string, 2-4 sentences) and "
            "`issue_analyses` (array of objects with `id`, `possible_explanation`, `recommended_fix`, "
            "`evidence_vs_uncertainty`)."
        )
        compact_issues = [
            {
                "id": i["id"],
                "name": i["name"],
                "severity": i["severity"],
                "affected_url": i["affected_url"],
                "observed_result": i["observed_result"],
                "evidence": i["evidence"],
                "followup_check": i.get("followup_check"),
            }
            for i in issues[:25]
        ]
        payload = {
            "target_url": target_url,
            "robots_note": robots_note,
            "pages_count": len(pages),
            "issues": compact_issues,
        }
        return self._generate_json(system_prompt, payload)

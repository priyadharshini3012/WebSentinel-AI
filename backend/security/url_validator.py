"""URL validation, SSRF protection, safe HTTP fetching, and robots.txt compliance."""

from __future__ import annotations

import ipaddress
import socket
import urllib.robotparser
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urljoin, urlparse, urlunparse

import requests

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "0.0.0.0",
    "ip6-localhost",
    "ip6-loopback",
}
BLOCKED_SUFFIXES = (".local", ".internal", ".localhost", ".lan", ".home")


class UnsafeURLError(ValueError):
    """Raised when a URL fails validation or resolves to a restricted network."""


class ResponseTooLargeError(ValueError):
    """Raised when an HTTP response exceeds the configured byte limit."""


@dataclass
class FetchResult:
    """Result of a safely fetched HTTP response."""

    requested_url: str
    final_url: str
    status_code: int
    headers: dict[str, str]
    content_type: str
    body_bytes: bytes
    text: str
    redirect_chain: list[str]


def normalize_url(raw_url: str) -> str:
    """Validate syntax and return a canonical URL without fragments."""
    candidate = (raw_url or "").strip()
    if not candidate:
        raise UnsafeURLError("URL cannot be empty.")

    parsed = urlparse(candidate)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise UnsafeURLError("Only http:// and https:// URLs are permitted.")

    if not parsed.netloc or not parsed.hostname:
        raise UnsafeURLError("URL must include a valid hostname.")

    if parsed.username or parsed.password:
        raise UnsafeURLError("URLs containing embedded credentials are not allowed.")

    hostname = parsed.hostname.lower().rstrip(".")
    netloc = hostname
    if parsed.port:
        default_port = (scheme == "http" and parsed.port == 80) or (scheme == "https" and parsed.port == 443)
        if not default_port:
            netloc = f"{hostname}:{parsed.port}"

    path = parsed.path or "/"
    return urlunparse((scheme, netloc, path, parsed.params, parsed.query, ""))


def _is_disallowed_ip(ip_str: str) -> bool:
    """Return True if the IP address is private, loopback, link-local, or non-global."""
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return True

    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    )


def validate_public_url(
    raw_url: str,
    resolver: Callable[[str], list[str]] | None = None,
) -> str:
    """
    Validate URL structure and verify via DNS resolution that it does not point
    to localhost, private networks, link-local metadata endpoints, or reserved IPs.
    """
    canonical = normalize_url(raw_url)
    parsed = urlparse(canonical)
    hostname = (parsed.hostname or "").lower().rstrip(".")

    if hostname in BLOCKED_HOSTNAMES or any(hostname.endswith(sfx) for sfx in BLOCKED_SUFFIXES):
        raise UnsafeURLError(f"Restricted or internal hostname blocked: {hostname}")

    # Direct IP literal check
    try:
        ipaddress.ip_address(hostname)
        if _is_disallowed_ip(hostname):
            raise UnsafeURLError(f"Restricted IP address blocked: {hostname}")
        return canonical
    except ValueError:
        pass  # Not an IP literal; resolve hostname below

    resolved_ips = resolver(hostname) if resolver else _resolve_hostname(hostname)
    if not resolved_ips:
        raise UnsafeURLError(f"Unable to resolve hostname: {hostname}")

    for ip_addr in resolved_ips:
        if _is_disallowed_ip(ip_addr):
            raise UnsafeURLError(
                f"Hostname '{hostname}' resolves to a restricted non-public IP ({ip_addr})."
            )

    return canonical


def _resolve_hostname(hostname: str) -> list[str]:
    """Resolve hostname to a deduplicated list of IP strings."""
    try:
        infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeURLError(f"DNS lookup failed for '{hostname}': {exc}") from exc

    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            ip = sockaddr[0].split("%")[0]  # strip IPv6 zone id if any
            if ip not in ips:
                ips.append(ip)
    return ips


def safe_fetch(
    session: requests.Session,
    url: str,
    *,
    method: str = "GET",
    timeout: int = 10,
    max_bytes: int = 2 * 1024 * 1024,
    max_redirects: int = 5,
    user_agent: str = "WebSentinelAI/1.0",
    skip_ssrf_check: bool = False,
) -> FetchResult:
    """
    Perform an HTTP request with manual redirect validation and response size cap.
    Every redirect hop is re-validated against SSRF rules before requesting.
    """
    current_url = normalize_url(url) if skip_ssrf_check else validate_public_url(url)
    redirect_chain: list[str] = []
    headers = {"User-Agent": user_agent, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}

    for _ in range(max_redirects + 1):
        resp = session.request(
            method=method.upper(),
            url=current_url,
            headers=headers,
            timeout=timeout,
            allow_redirects=False,
            stream=True,
        )

        if 300 <= resp.status_code < 400 and "Location" in resp.headers:
            next_raw = urljoin(current_url, resp.headers["Location"])
            resp.close()
            redirect_chain.append(current_url)
            current_url = normalize_url(next_raw) if skip_ssrf_check else validate_public_url(next_raw)
            continue

        # Read bounded response body
        chunks: list[bytes] = []
        total = 0
        try:
            if method.upper() != "HEAD":
                for chunk in resp.iter_content(chunk_size=16384):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > max_bytes:
                        raise ResponseTooLargeError(
                            f"Response from {current_url} exceeded {max_bytes} bytes limit."
                        )
                    chunks.append(chunk)
        finally:
            resp.close()

        body_bytes = b"".join(chunks)
        content_type = resp.headers.get("Content-Type", "")
        encoding = resp.encoding or "utf-8"
        text = body_bytes.decode(encoding, errors="replace") if body_bytes else ""

        return FetchResult(
            requested_url=url,
            final_url=current_url,
            status_code=resp.status_code,
            headers=dict(resp.headers),
            content_type=content_type,
            body_bytes=body_bytes,
            text=text,
            redirect_chain=redirect_chain,
        )

    raise UnsafeURLError(f"Exceeded maximum redirect limit ({max_redirects}) for {url}.")


class RobotsPolicy:
    """Checks and enforces robots.txt rules for the target origin."""

    def __init__(self, user_agent: str = "WebSentinelAI") -> None:
        self.user_agent = user_agent
        self._parser = urllib.robotparser.RobotFileParser()
        self.loaded = False
        self.robots_url: str | None = None
        self.fetch_note: str = "Not checked yet."

    def load(
        self,
        session: requests.Session,
        base_url: str,
        *,
        timeout: int = 10,
        max_bytes: int = 512_000,
        skip_ssrf_check: bool = False,
    ) -> None:
        parsed = urlparse(base_url)
        self.robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        try:
            res = safe_fetch(
                session,
                self.robots_url,
                method="GET",
                timeout=timeout,
                max_bytes=max_bytes,
                user_agent=self.user_agent,
                skip_ssrf_check=skip_ssrf_check,
            )
            if res.status_code == 200:
                self._parser.parse(res.text.splitlines())
                self.loaded = True
                self.fetch_note = "Loaded and enforced robots.txt rules."
            else:
                self.loaded = False
                self.fetch_note = f"robots.txt returned HTTP {res.status_code}; proceeding within rate limits."
        except Exception as exc:
            self.loaded = False
            self.fetch_note = f"robots.txt unavailable ({exc}); proceeding within rate limits."

    def is_allowed(self, url: str) -> bool:
        if not self.loaded:
            return True
        return self._parser.can_fetch(self.user_agent, url)

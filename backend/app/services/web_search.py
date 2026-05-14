from __future__ import annotations

import json
import logging
import subprocess
from urllib.parse import urlparse
from typing import Any, Dict, List

import requests


logger = logging.getLogger(__name__)


class TavilyWebSearchService:
    def __init__(self, config):
        self.api_key = config.get("TAVILY_API_KEY", "")
        self.base_url = (config.get("TAVILY_BASE_URL") or "https://api.tavily.com").rstrip("/")
        self.timeout = int(config.get("TAVILY_TIMEOUT", 30))
        self.max_results = int(config.get("TAVILY_MAX_RESULTS", 5))

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def search(self, query: str, search_depth: str = "basic") -> Dict[str, Any]:
        if not self.enabled:
            return {
                "provider": "tavily",
                "enabled": False,
                "query": query,
                "results": [],
                "message": "未配置 TAVILY_API_KEY，已跳过联网检索。",
            }

        preferred_domains = self._preferred_domains_for_query(query)
        body, error = self._search_once(query, search_depth)
        if error:
            return error

        normalized_results = [self._normalize_result(item) for item in body.get("results", [])]
        filtered_results, filter_meta = self._filter_results_for_query(query, normalized_results)
        retry_query = ""
        if preferred_domains and filter_meta.get("mode") == "preferred_missing_fallback":
            retry_query = self._build_domain_limited_query(query, preferred_domains)
            retry_body, retry_error = self._search_once(retry_query, search_depth, include_domains=preferred_domains)
            if not retry_error:
                retry_results = [self._normalize_result(item) for item in retry_body.get("results", [])]
                retry_filtered, retry_meta = self._filter_results_for_query(query, retry_results)
                if retry_meta.get("mode") == "preferred_only":
                    body = retry_body
                    filtered_results = retry_filtered
                    filter_meta = {
                        **retry_meta,
                        "retriedWithQuery": retry_query,
                    }

        return {
            "provider": "tavily",
            "enabled": True,
            "query": query,
            "results": self._rank_results(filtered_results),
            "filter": filter_meta,
            "raw": body,
        }

    def _search_once(
        self,
        query: str,
        search_depth: str,
        include_domains: List[str] | None = None,
    ) -> tuple[Dict[str, Any], Dict[str, Any] | None]:
        payload = {
            "query": query,
            "search_depth": search_depth,
            "max_results": self.max_results,
            "include_answer": False,
            "include_raw_content": False,
        }
        if include_domains:
            payload["include_domains"] = include_domains
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"}
        try:
            response = requests.post(f"{self.base_url}/search", json=payload, headers=headers, timeout=self.timeout)
            response.raise_for_status()
            return response.json(), None
        except requests.RequestException as exc:
            fallback_body = self._search_with_powershell(payload, headers)
            if fallback_body is not None:
                return fallback_body, None
            logger.exception("Tavily 联网检索失败")
            detail = exc.response.text[:500] if getattr(exc, "response", None) is not None else ""
            return {}, {
                "provider": "tavily",
                "enabled": True,
                "query": query,
                "results": [],
                "message": str(exc),
                "detail": detail,
            }

    def _search_with_powershell(self, payload: Dict[str, Any], headers: Dict[str, str]) -> Dict[str, Any] | None:
        command = (
            "$headers = @{'Authorization'='Bearer "
            + self.api_key
            + "'; 'Content-Type'='application/json'}; "
            + "$body = @'\n"
            + json.dumps(payload, ensure_ascii=False)
            + "\n'@; "
            + "$result = Invoke-RestMethod -Method Post -Uri '"
            + f"{self.base_url}/search"
            + "' -Headers $headers -Body $body; "
            + "$result | ConvertTo-Json -Depth 10"
        )
        try:
            completed = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command", command],
                capture_output=True,
                text=True,
                timeout=self.timeout + 5,
                check=True,
            )
        except (subprocess.SubprocessError, OSError):
            return None
        stdout = (completed.stdout or "").strip()
        if not stdout:
            return None
        try:
            return json.loads(stdout)
        except json.JSONDecodeError:
            return None

    def _normalize_result(self, item: Dict[str, Any]) -> Dict[str, str]:
        content = str(item.get("content") or "").strip()
        title = str(item.get("title") or "").strip() or "联网补充来源"
        url = str(item.get("url") or "").strip()
        domain = urlparse(url).netloc.lower()
        credibility = self._classify_domain(domain)
        return {
            "title": title,
            "url": url,
            "snippet": content[:280],
            "domain": domain,
            "credibility": credibility["label"],
            "credibilityScore": credibility["score"],
        }

    def _rank_results(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return sorted(results, key=lambda item: (-int(item.get("credibilityScore", 0)), item.get("domain", ""), item.get("title", "")))

    def _filter_results_for_query(self, query: str, results: List[Dict[str, Any]]) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
        preferred_domains = self._preferred_domains_for_query(query)
        if not preferred_domains:
            return results, {"mode": "default", "preferredDomains": []}

        official_results = [
            item for item in results if any(self._domain_matches(item.get("domain", ""), preferred) for preferred in preferred_domains)
        ]
        if official_results:
            return official_results, {"mode": "preferred_only", "preferredDomains": preferred_domains}
        return results, {"mode": "preferred_missing_fallback", "preferredDomains": preferred_domains}

    def _preferred_domains_for_query(self, query: str) -> List[str]:
        normalized = (query or "").lower()
        if "openai" in normalized:
            return [
                "openai.com",
                "platform.openai.com",
                "developers.openai.com",
                "help.openai.com",
            ]
        return []

    def _build_domain_limited_query(self, query: str, preferred_domains: List[str]) -> str:
        domain_clause = " OR ".join(f"site:{domain}" for domain in preferred_domains)
        return f"{query} ({domain_clause})"

    def _domain_matches(self, domain: str, preferred: str) -> bool:
        domain = (domain or "").lower()
        preferred = (preferred or "").lower()
        return domain == preferred or domain.endswith(f".{preferred}")

    def _classify_domain(self, domain: str) -> Dict[str, Any]:
        official_markers = (
            ".gov",
            ".edu",
            "openai.com",
            "platform.openai.com",
            "developers.openai.com",
            "docs.",
            "developer.",
            "official",
        )
        medium_markers = (
            "wikipedia.org",
            "mozilla.org",
            "microsoft.com",
            "cloudflare.com",
            "aws.amazon.com",
            "developers.google.com",
            "github.com",
            "huggingface.co",
        )
        low_markers = (
            "aibase.com",
            "explinks.com",
            "medsci.cn",
            "news.qq.com",
            "sohu.com",
            "163.com",
        )
        if any(marker in domain for marker in official_markers):
            return {"label": "高", "score": 300}
        if any(marker in domain for marker in medium_markers):
            return {"label": "中", "score": 200}
        if any(marker in domain for marker in low_markers):
            return {"label": "低", "score": 80}
        return {"label": "未知", "score": 120}

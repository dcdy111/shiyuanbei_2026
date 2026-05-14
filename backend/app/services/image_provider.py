from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
from typing import Any, Dict, Optional

import requests


logger = logging.getLogger(__name__)


class LinApiImageService:
    def __init__(self, config):
        self.base_url = (config.get("LINAPI_BASE_URL") or "https://api.linapi.net").rstrip("/")
        self.api_key = config.get("LINAPI_API_KEY")
        self.model = config.get("LINAPI_IMAGE_MODEL", "gpt-image-2")
        self.timeout = int(config.get("LINAPI_TIMEOUT", 120))
        self.provider_name = self._detect_provider_name()

    def _detect_provider_name(self) -> str:
        host = self.base_url.lower()
        if "beecode.cc" in host:
            return "beecode"
        if "linapi" in host:
            return "linapi"
        return "openai-compatible-image"

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    @property
    def endpoint_path(self) -> str:
        return "/v1/images/generations"

    def generate(self, prompt: str, size: str = "1024x1024", n: int = 1, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if not self.enabled:
            return {
                "provider": self.provider_name,
                "status": "disabled",
                "model": self.model,
                "images": [],
                "message": "未配置图片 API Key，已跳过真实生图调用。",
            }
        payload: Dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
        }
        if size:
            payload["size"] = size
        if n and int(n) > 1:
            payload["n"] = int(n)
        if extra:
            payload.update(extra)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            response = requests.post(f"{self.base_url}{self.endpoint_path}", json=payload, headers=headers, timeout=self.timeout)
            response.raise_for_status()
            body = response.json()
        except requests.RequestException as exc:
            logger.warning("LinAPI requests 调用失败，尝试 curl 回退：%s", exc)
            curl_result = self._generate_with_curl(payload)
            if curl_result is not None:
                return curl_result
            logger.exception("LinAPI 生图请求失败")
            detail = ""
            if getattr(exc, "response", None) is not None:
                detail = exc.response.text[:500]
            return {
                "provider": self.provider_name,
                "status": "error",
                "model": self.model,
                "images": [],
                "message": str(exc),
                "detail": detail,
            }
        if body.get("error"):
            return {
                "provider": self.provider_name,
                "status": "error",
                "model": self.model,
                "images": [],
                "message": body.get("error", {}).get("message", "LinAPI 返回错误"),
                "raw": body,
            }
        images = body.get("data") or body.get("images") or []
        return {
            "provider": self.provider_name,
            "status": "ok",
            "model": self.model,
            "images": images,
            "raw": body,
        }

    def _generate_with_curl(self, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as tmp:
                tmp.write(json.dumps(payload, ensure_ascii=False))
                tmp_path = tmp.name
            command = [
                "curl.exe",
                "-sS",
                "-X",
                "POST",
                f"{self.base_url}{self.endpoint_path}",
                "-H",
                "Content-Type: application/json",
                "-H",
                f"Authorization: Bearer {self.api_key}",
                "--data-binary",
                "@{0}".format(tmp_path),
            ]
            completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=self.timeout, check=True)
            body = json.loads(completed.stdout)
            images = body.get("data") or body.get("images") or []
            if body.get("error"):
                return {
                    "provider": self.provider_name,
                    "status": "error",
                    "model": self.model,
                    "images": [],
                    "message": body.get("error", {}).get("message", "LinAPI 返回错误"),
                    "raw": body,
                    "transport": "curl",
                }
            return {
                "provider": self.provider_name,
                "status": "ok",
                "model": self.model,
                "images": images,
                "raw": body,
                "transport": "curl",
            }
        except (subprocess.SubprocessError, json.JSONDecodeError) as exc:
            logger.warning("LinAPI curl 回退失败：%s", exc)
            return None
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)

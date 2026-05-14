from __future__ import annotations

import json
import logging
from typing import Any, Dict


logger = logging.getLogger(__name__)


class DashScopeLLMService:
    def __init__(self, config):
        self.api_key = config.get("DASHSCOPE_API_KEY")
        self.base_url = config.get("DASHSCOPE_BASE_URL")
        self.model = config.get("DASHSCOPE_MODEL", "deepseek-v4-flash")
        self.enable_thinking = config.get("DASHSCOPE_ENABLE_THINKING", True)
        self.timeout = int(config.get("DASHSCOPE_TIMEOUT", 60))

    @property
    def enabled(self) -> bool:
        return bool(self.api_key and self.base_url)

    def chat(self, system_prompt: str, user_prompt: str, temperature: float = 0.3) -> str:
        if not self.enabled:
            return ""
        try:
            from openai import OpenAI
        except ImportError:
            logger.warning("openai SDK 未安装，跳过 DashScope 文本模型调用。")
            return ""

        client = OpenAI(api_key=self.api_key, base_url=self.base_url, timeout=self.timeout)
        completion = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            extra_body={"enable_thinking": self.enable_thinking},
        )
        return completion.choices[0].message.content or ""

    def chat_stream(self, system_prompt: str, user_prompt: str, temperature: float = 0.3):
        if not self.enabled:
            return
        try:
            from openai import OpenAI
        except ImportError:
            logger.warning("openai SDK 未安装，跳过 DashScope 流式文本模型调用。")
            return

        client = OpenAI(api_key=self.api_key, base_url=self.base_url, timeout=self.timeout)
        stream = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            stream=True,
            extra_body={"enable_thinking": self.enable_thinking},
        )
        for chunk in stream:
            try:
                delta = chunk.choices[0].delta.content
            except (AttributeError, IndexError):
                delta = None
            if delta:
                yield delta

    def chat_json(self, system_prompt: str, user_prompt: str, fallback: Dict[str, Any]) -> Dict[str, Any]:
        raw = self.chat(system_prompt, user_prompt)
        if not raw:
            return fallback
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("DashScope 返回内容不是 JSON，使用后端兜底结果。")
            return fallback

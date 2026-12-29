"""Small OpenAI-compatible client; provider secrets never cross the API boundary."""
from dataclasses import dataclass

import httpx

from app.core.config import get_settings


@dataclass
class LLMServiceError(Exception):
    status_code: int
    public_message: str


class LLMClient:
    def __init__(self):
        self.settings = get_settings()

    def _post(self, payload: dict) -> dict:
        if self.settings.llm_model == "deepseek-flash":
            payload["thinking"] = {"type": "disabled"}
        endpoint = f"{self.settings.llm_base_url.rstrip('/')}/chat/completions"
        try:
            with httpx.Client(timeout=self.settings.llm_timeout_seconds) as client:
                response = client.post(endpoint, json=payload, headers={
                    "Authorization": f"Bearer {self.settings.llm_api_key}",
                    "Content-Type": "application/json",
                })
        except httpx.TimeoutException as exc:
            raise LLMServiceError(504, "企业大模型响应超时，请稍后重试") from exc
        except httpx.RequestError as exc:
            raise LLMServiceError(503, "企业大模型服务暂不可达") from exc
        if response.status_code in {401, 403}:
            raise LLMServiceError(503, "企业大模型认证配置无效")
        if response.status_code == 402:
            raise LLMServiceError(503, "大模型账户余额不足，请联系管理员")
        if response.status_code == 429:
            raise LLMServiceError(429, "企业大模型请求繁忙，请稍后重试")
        if response.status_code >= 500:
            raise LLMServiceError(503, "企业大模型服务暂时异常")
        if response.status_code >= 400:
            raise LLMServiceError(502, "企业大模型拒绝了本次请求")
        try:
            return response.json()["choices"][0]["message"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMServiceError(502, "企业大模型返回格式异常") from exc

    def chat(self, messages: list[dict], temperature: float, max_tokens: int) -> str:
        if not self.settings.llm_configured:
            raise LLMServiceError(503, "企业大模型尚未配置")
        message = self._post({
            "model": self.settings.llm_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        })
        content = (message.get("content") or "").strip()
        if not content:
            raise LLMServiceError(502, "企业大模型未返回有效内容")
        return content

    def chat_with_tools(self, messages: list[dict], tools: list[dict],
                        temperature: float, max_tokens: int) -> dict:
        """返回 {"content": str|None, "tool_calls": list|None}。"""
        if not self.settings.llm_configured:
            raise LLMServiceError(503, "企业大模型尚未配置")
        message = self._post({
            "model": self.settings.llm_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
            "tools": tools,
            "tool_choice": "auto",
        })
        return {
            "content": (message.get("content") or "").strip() or None,
            "tool_calls": message.get("tool_calls"),
        }

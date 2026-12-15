"""VLM (vision-language model) HTTP client — OpenAI-compatible multimodal endpoint.

Hard-codes temperature=0 for reproducible judgements; maps all errors to
LLMServiceError so callers can degrade uniformly without fabricating results.
"""
import json

import httpx

from app.core.config import get_settings
from app.services.llm_client import LLMServiceError


class VLMClient:
    def __init__(self):
        self.settings = get_settings()

    def _post(self, payload: dict) -> dict:
        endpoint = f"{self.settings.llm_vision_base_url.rstrip('/')}/chat/completions"
        try:
            with httpx.Client(timeout=self.settings.vlm_timeout_seconds) as client:
                response = client.post(endpoint, json=payload, headers={
                    "Authorization": f"Bearer {self.settings.llm_vision_api_key}",
                    "Content-Type": "application/json",
                })
        except httpx.TimeoutException as exc:
            raise LLMServiceError(504, "视觉大模型响应超时") from exc
        except httpx.RequestError as exc:
            raise LLMServiceError(503, "视觉大模型服务暂不可达") from exc
        if response.status_code in {401, 403}:
            raise LLMServiceError(503, "视觉大模型认证配置无效")
        if response.status_code == 429:
            raise LLMServiceError(429, "视觉大模型请求繁忙，请稍后重试")
        if response.status_code >= 500:
            raise LLMServiceError(503, "视觉大模型服务暂时异常")
        if response.status_code >= 400:
            raise LLMServiceError(502, "视觉大模型拒绝了本次请求")
        try:
            return response.json()["choices"][0]["message"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMServiceError(502, "视觉大模型返回格式异常") from exc

    def judge(self, image_b64: str, prompt: str, model: str | None = None) -> dict:
        """Send ROI image + prompt to VLM; return parsed JSON dict from content.

        temperature is always 0 (hard-coded, never configurable).
        Raises LLMServiceError on any failure; never fabricates a result.
        """
        if not self.settings.vlm_configured:
            raise LLMServiceError(503, "视觉大模型尚未配置")
        message = self._post({
            "model": model or self.settings.llm_vision_model,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {
                        "url": f"data:image/jpeg;base64,{image_b64}",
                    }},
                    {"type": "text", "text": prompt},
                ],
            }],
            "temperature": 0,
            "stream": False,
        })
        content = (message.get("content") or "").strip()
        if not content:
            raise LLMServiceError(502, "视觉大模型未返回有效内容")
        try:
            return json.loads(content)
        except ValueError as exc:
            raise LLMServiceError(502, "视觉大模型返回非 JSON") from exc
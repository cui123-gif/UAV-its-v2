import json

import httpx

from app.core.config import Settings
from app.services import llm_client


def test_deepseek_key_pins_endpoint_and_enables_tool_calls(monkeypatch):
    settings = Settings(_env_file=None, deepseek_api_key="test-token",
                        llm_base_url="https://unrelated.invalid", llm_enabled=False)
    assert settings.llm_configured
    assert "test-token" not in repr(settings)
    monkeypatch.setattr(llm_client, "get_settings", lambda: settings)

    def post(self, endpoint, **kwargs):
        assert endpoint == "https://api.deepseek.com/chat/completions"
        assert kwargs["headers"]["Authorization"] == "Bearer test-token"
        payload = kwargs["json"]
        assert payload["thinking"]["type"] == "disabled"
        assert payload["model"] == "deepseek-flash"
        assert "test-token" not in json.dumps(payload)
        assert payload["tool_choice"] == "auto"
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr(httpx.Client, "post", post)
    result = llm_client.LLMClient().chat_with_tools([], [], 0.1, 128)
    assert result["content"] == "ok"

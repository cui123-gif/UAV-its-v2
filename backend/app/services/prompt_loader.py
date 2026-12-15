"""Prompt 模板版本化加载器。

模板文件位于 backend/app/prompts/vlm/{name}.v{version}.txt，
含类别候选占位 {candidates}、上下文占位 {context}、JSON 输出格式约束。
"""
from functools import lru_cache
from pathlib import Path

_PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts" / "vlm"


class PromptLoadError(Exception):
    pass


@lru_cache(maxsize=32)
def load(name: str, version: str) -> tuple[str, str]:
    """Return (template_text, version_string). Raises PromptLoadError if missing."""
    path = _PROMPT_DIR / f"{name}.{version}.txt"
    if not path.is_file():
        raise PromptLoadError(f"prompt 模板不存在: {name}.v{version}")
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise PromptLoadError(f"prompt 模板为空: {name}.v{version}")
    return text, version


def render(name: str, version: str, candidates: list[str], context: dict) -> str:
    """Load template and inject candidates/context placeholders."""
    template, _ = load(name, version)
    return template.format(
        candidates=", ".join(candidates),
        context=_format_context(context),
    )


def _format_context(context: dict | None) -> str:
    if not context:
        return "（无额外上下文）"
    parts = []
    for key, value in context.items():
        parts.append(f"- {key}: {value}")
    return "\n".join(parts)
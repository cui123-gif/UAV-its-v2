"""Validated payloads for the server-owned enterprise AI assistant."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def bound_total_content(self):
        if sum(len(message.content) for message in self.messages) > 12000:
            raise ValueError("会话内容过长")
        return self


class ReportIn(BaseModel):
    task_id: int = Field(gt=0)
    instruction: str = Field(default="", max_length=1000)

# ---------------- VLM 认知层 schema ----------------

class ScreenIn(BaseModel):
    job_id: int = Field(gt=0, description="视频巡检任务 ID")
    interval_seconds: float = Field(default=2.0, ge=2.0, description="抽帧间隔，不小于 2 秒")
    max_frames: int = Field(default=60, ge=1, le=60, description="最多送审帧数，上限 60")


class VerifyIn(BaseModel):
    detection_ids: list[int] = Field(min_length=1, max_length=50)


class SubmitIn(BaseModel):
    image_id: int = Field(gt=0)
    bbox: list[float] = Field(min_length=4, max_length=4, description="裁剪框 [x,y,w,h] 归一化")
    context: dict | None = None


class JudgementOut(BaseModel):
    id: int | None = None
    image_id: int | None = None
    detection_id: int | None = None
    is_disease: bool | None = None
    cls: str | None = None
    severity_hint: str | None = None
    evidence: str | None = None
    confidence: float | None = None
    is_decidable: bool = True
    status: Literal["judged", "undecidable", "degraded", "invalid"] = "judged"
    model_id: str | None = None
    prompt_version: str | None = None
    latency_ms: int | None = None
    token_usage: int | None = None
    cache_hit: bool = False


class SkippedItem(BaseModel):
    detection_id: int
    reason: str


class ScreenOut(BaseModel):
    job_id: int
    sampled_count: int
    results: list[JudgementOut]
    degraded_count: int
    cache_hit_count: int


class VerifyOut(BaseModel):
    results: list[JudgementOut]
    skipped: list[SkippedItem]


class AssessmentDraftIn(BaseModel):
    detection_id: int = Field(gt=0)
    instruction: str = Field(default="", max_length=1000)


class ReportDraftIn(BaseModel):
    task_id: int = Field(gt=0)
    instruction: str = Field(default="", max_length=1000)


class OrderDraftIn(BaseModel):
    detection_id: int = Field(gt=0)
    instruction: str = Field(default="", max_length=1000)


class HardExampleIn(BaseModel):
    detection_id: int = Field(gt=0)
    human_cls: str | None = None
    human_level: int | None = Field(default=None, ge=1, le=4)

class HardExampleAnnotateIn(BaseModel):
    human_cls: str | None = None
    human_level: int | None = Field(default=None, ge=1, le=4)
    annotate_status: str = Field(default="annotated", pattern="^(annotated|skipped|pending)$")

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

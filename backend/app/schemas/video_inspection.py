from pydantic import BaseModel, Field


class VideoInspectionOptions(BaseModel):
    task_id: int
    sample_interval_seconds: float = Field(default=0.5, ge=0.5, le=30.0)

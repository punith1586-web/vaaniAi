from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TranscriptIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = ""
    language: str | None = Field(default=None, max_length=20)


class TranscriptOut(TranscriptIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime

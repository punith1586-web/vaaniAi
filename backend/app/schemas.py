from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TranscriptIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=100000)
    language: str | None = Field(default=None, max_length=20)

    @field_validator("title", "text", mode="before")
    @classmethod
    def validate_content(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Content cannot be empty or whitespace only")
        return value

    @field_validator("language", mode="before")
    @classmethod
    def normalize_language(cls, value):
        if isinstance(value, str):
            value = value.strip().lower()
            if value in ("", "auto"):
                return None
        return value


class TranscriptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    text: str
    language: str | None = None
    id: int
    created_at: datetime
    updated_at: datetime

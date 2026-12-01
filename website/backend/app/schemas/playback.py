from uuid import UUID

from pydantic import BaseModel, Field


class PlaybackStateIn(BaseModel):
    session_id: UUID | None = None
    queue: list[UUID] = Field(default_factory=list, max_length=200)
    target_mood: str | None = Field(default=None, max_length=50)


class PlaybackStateOut(BaseModel):
    session_id: UUID
    queue: list[UUID]
    target_mood: str | None = None

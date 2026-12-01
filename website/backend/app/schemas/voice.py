from pydantic import BaseModel

from app.schemas.track import TrackOut


class VoiceMoodOut(BaseModel):
    valence: float
    arousal: float
    label: str
    confidence: float = 0.0
    emotion_scores: dict[str, float] = {}


class VoiceAnalysisPayload(BaseModel):
    """The ai-engine response, validated before it reaches the client."""

    transcript: str
    mood: VoiceMoodOut
    search_query: str
    arc_label: str


class VoiceAnalysisResponse(BaseModel):
    transcript: str
    mood: VoiceMoodOut
    tracks: list[TrackOut]
    arc_label: str
    generated_for_mood: str

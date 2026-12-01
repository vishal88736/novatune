"""
Voice-first mood analysis.

The product's primary input is the user's voice. This module turns a short
recording into the two things the rest of the stack needs:

1. a transcript (Groq Whisper), and
2. the same 27-dim GoEmotions vector + valence/arousal projection the Mood
   Agent produces for text and mood-wheel input.

It deliberately does NOT choose tracks. Searching and persisting a real
catalog is website/backend's job (it owns the YouTube key and the `tracks`
table); this endpoint returns a mood-shaped `search_query` and an arc hint
instead, so the AI service stays free of product-catalog concerns.
"""

import asyncio
import re
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from agents.base import AgentContext
from agents.mood_agent.agent import MoodAgent
from providers.llm.provider_factory import get_llm_provider
from service.config import settings

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MiB is plenty for a 20s voice note.
ALLOWED_CONTENT_TYPES = {
    "audio/webm",
    "audio/ogg",
    "audio/mp4",
    "audio/mpeg",
    "audio/wav",
    "audio/x-wav",
    "video/webm",  # some Chromium builds report MediaRecorder as video/webm
}

# GoEmotions label -> a human search phrase that tends to return the right
# corner of YouTube. These are intentionally concrete; "sad music" returns
# generic compilations, "melancholic indie folk" returns actual songs.
MOOD_SEARCH_QUERIES: dict[str, str] = {
    "admiration": "uplifting indie anthems",
    "amusement": "playful feel good songs",
    "anger": "intense rock songs",
    "annoyance": "gritty garage rock",
    "approval": "warm acoustic favourites",
    "caring": "gentle soul songs",
    "confusion": "dreamy atmospheric indie",
    "curiosity": "eclectic indie discoveries",
    "desire": "slow burn r&b",
    "disappointment": "melancholic indie folk",
    "disapproval": "brooding alternative rock",
    "disgust": "raw punk songs",
    "embarrassment": "soft lo-fi songs",
    "excitement": "high energy dance anthems",
    "fear": "calming ambient music",
    "gratitude": "warm folk songs",
    "grief": "quiet acoustic songs about loss",
    "joy": "bright upbeat pop songs",
    "love": "romantic soul songs",
    "nervousness": "soothing ambient piano",
    "optimism": "hopeful indie pop",
    "pride": "confident hip hop",
    "realization": "thoughtful singer songwriter",
    "relief": "slow calming folk",
    "remorse": "sparse acoustic ballads",
    "sadness": "melancholic indie folk",
    "surprise": "eclectic left field pop",
    "neutral": "chill indie songs",
}


class VoiceMood(BaseModel):
    valence: float
    arousal: float
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    emotion_scores: dict[str, float]


class VoiceAnalysis(BaseModel):
    transcript: str
    mood: VoiceMood
    search_query: str
    arc_label: str


def search_query_for_mood(mood: dict[str, Any]) -> str:
    """Maps a Mood Agent result onto a concrete YouTube search phrase."""
    label = str(mood.get("label", "neutral")).strip().lower()
    return MOOD_SEARCH_QUERIES.get(label, f"{label} music")


def arc_for_mood(mood: dict[str, Any]) -> str:
    """Chooses a listening arc from the valence/arousal projection."""
    arousal = float(mood.get("arousal", 0.0))
    if arousal <= -0.15:
        return "wind_down"
    if arousal >= 0.25:
        return "build"
    return "steady"


def _clean_content_type(content_type: str | None) -> str:
    return (content_type or "").split(";", 1)[0].strip().lower()


def _validate_upload(filename: str | None, content_type: str | None, size: int) -> None:
    if size == 0:
        raise HTTPException(status_code=422, detail="The recording was empty.")
    if size > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=413,
            detail="That recording is too large. Keep voice notes under 10 MB.",
        )
    if _clean_content_type(content_type) not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=415,
            detail="Unsupported audio format. Send webm, ogg, mp4, mpeg or wav.",
        )
    if filename and not re.search(r"\.(webm|ogg|oga|mp4|m4a|mp3|mpeg|wav)$", filename, re.I):
        raise HTTPException(status_code=415, detail="Unsupported audio file extension.")


router = APIRouter()


@router.post("/analyze", response_model=VoiceAnalysis)
async def analyze_voice(
    file: UploadFile = File(...),
    user_id: str = Form(..., min_length=1),
    session_id: str | None = Form(default=None),
) -> VoiceAnalysis:
    """
    Transcribes a short voice note and returns the caller's mood plus a
    search intent the product API can turn into a real queue.
    """
    if not settings.groq_api_key:
        raise HTTPException(
            status_code=503,
            detail="Voice transcription is not configured. Add GROQ_API_KEY.",
        )

    audio = await file.read(MAX_AUDIO_BYTES + 1)
    _validate_upload(file.filename, file.content_type, len(audio))

    try:
        transcript = await get_llm_provider().transcribe(
            audio, filename=file.filename or "voice.webm"
        )
    except Exception as exc:  # noqa: BLE001 - provider errors become a clean 502
        raise HTTPException(
            status_code=502, detail="We couldn't transcribe that recording."
        ) from exc

    transcript = transcript.strip()
    if not transcript:
        raise HTTPException(
            status_code=422, detail="We couldn't hear any words in that recording."
        )

    # GoEmotions is CPU-bound; keep it off the event loop so concurrent
    # voice notes and chat streams stay responsive.
    mood = await asyncio.to_thread(
        _run_mood_agent, user_id, session_id, transcript
    )

    return VoiceAnalysis(
        transcript=transcript,
        mood=VoiceMood(**mood),
        search_query=search_query_for_mood(mood),
        arc_label=arc_for_mood(mood),
    )


def _run_mood_agent(user_id: str, session_id: str | None, transcript: str) -> dict[str, Any]:
    agent = MoodAgent()
    ctx = AgentContext(
        user_id=user_id,
        session_id=session_id,
        payload={"text": transcript},
    )
    result = asyncio.run(agent.run(ctx))
    return result.data

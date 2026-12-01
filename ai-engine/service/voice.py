"""
Voice-first mood analysis.

The product's primary input is the user's voice. This module turns a short
recording into the two things the rest of the stack needs:

1. a transcript (Groq Whisper, when configured), and
2. a mood vector built from both the words *and* the tone of voice.

Text mood comes from GoEmotions; tone comes from a free, local speech-emotion
model (`superb/wav2vec2-base-superb-er`). The two distributions are blended,
so flat or agitated delivery can move the result even when the words are
neutral. The speech path works without GROQ_API_KEY; transcription is an
enhancement, not a dependency.

It deliberately does NOT choose tracks. Searching and persisting a real
catalog is website/backend's job (it owns the YouTube key and the `tracks`
table); this endpoint returns a mood-shaped `search_query` and an arc hint
instead, so the AI service stays free of product-catalog concerns.
"""

import asyncio
import logging
import re
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from providers.emotion.goemotions_provider import goemotions_provider
from providers.emotion.speech_emotion_provider import speech_emotion_provider
from providers.llm.provider_factory import get_llm_provider
from service.config import settings

logger = logging.getLogger(__name__)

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

# Weight of the transcript signal when both text and tone are available.
# Tone is useful but transcript semantics are less noisy for most clips, so
# text gets the larger share without letting it drown out strong delivery.
TEXT_WEIGHT = 0.65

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
    """Maps a mood result onto a concrete YouTube search phrase."""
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


def blend_mood_scores(
    text_scores: dict[str, float],
    speech_scores: dict[str, float],
    *,
    text_weight: float = TEXT_WEIGHT,
) -> dict[str, float]:
    """
    Merges the GoEmotions and speech-emotion distributions on shared labels.

    If only one side is available it is returned unchanged, which is what
    makes the voice path work without a Groq key (and the text path work
    without the speech model).
    """
    if not text_scores:
        return dict(speech_scores)
    if not speech_scores:
        return dict(text_scores)

    merged = {label: score * text_weight for label, score in text_scores.items()}
    for label, score in speech_scores.items():
        merged[label] = merged.get(label, 0.0) + score * (1.0 - text_weight)

    total = sum(merged.values()) or 1.0
    return {label: round(score / total, 4) for label, score in merged.items()}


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


async def _transcribe(audio: bytes, filename: str | None) -> str:
    """Returns an empty string when Whisper is unavailable rather than failing."""
    if not settings.groq_api_key:
        return ""
    try:
        transcript = await get_llm_provider().transcribe(
            audio, filename=filename or "voice.webm"
        )
        return transcript.strip()
    except Exception:  # noqa: BLE001 - speech-only mood is still useful
        logger.warning("Voice transcription failed; falling back to tone only", exc_info=True)
        return ""


def _analyze_mood(audio: bytes, transcript: str) -> dict[str, Any]:
    """
    Runs both models. CPU-bound, so callers dispatch this with
    `asyncio.to_thread`.
    """
    text_scores = goemotions_provider.classify(transcript) if transcript else {}

    speech_scores: dict[str, float] = {}
    try:
        speech_scores = speech_emotion_provider.classify(audio)
    except Exception:  # noqa: BLE001 - transcript-only mood is still useful
        if not text_scores:
            raise
        logger.warning("Speech emotion failed; falling back to transcript", exc_info=True)

    scores = blend_mood_scores(text_scores, speech_scores)
    if not scores:
        raise ValueError("No mood signal could be extracted.")

    valence, arousal = goemotions_provider.to_valence_arousal(scores)
    label = goemotions_provider.dominant_label(scores)
    confidence = max(scores.values(), default=0.0)

    return {
        "valence": valence,
        "arousal": arousal,
        "label": label.capitalize(),
        "confidence": round(float(confidence), 3),
        "emotion_scores": scores,
    }


router = APIRouter()


@router.post("/analyze", response_model=VoiceAnalysis)
async def analyze_voice(
    file: UploadFile = File(...),
    user_id: str = Form(..., min_length=1),
    session_id: str | None = Form(default=None),
) -> VoiceAnalysis:
    """
    Transcribes a short voice note (when possible), reads its tone, and
    returns the caller's mood plus a search intent the product API can turn
    into a real queue.
    """
    audio = await file.read(MAX_AUDIO_BYTES + 1)
    _validate_upload(file.filename, file.content_type, len(audio))

    transcript = await _transcribe(audio, file.filename)

    try:
        mood = await asyncio.to_thread(_analyze_mood, audio, transcript)
    except Exception as exc:  # noqa: BLE001 - surfaced as a clean client error
        logger.warning("Voice mood analysis failed for user %s", user_id, exc_info=True)
        raise HTTPException(
            status_code=502, detail="We couldn't read the mood from that recording."
        ) from exc

    return VoiceAnalysis(
        transcript=transcript,
        mood=VoiceMood(**mood),
        search_query=search_query_for_mood(mood),
        arc_label=arc_for_mood(mood),
    )

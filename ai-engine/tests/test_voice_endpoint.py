import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from service import voice
from service.config import settings
from providers.emotion.goemotions_provider import goemotions_provider
from providers.emotion.speech_emotion_provider import speech_emotion_provider

app = FastAPI()
app.include_router(voice.router, prefix="/voice")


class FakeTranscriber:
    def __init__(self, transcript: str = "I feel calm but a little sad") -> None:
        self.transcript = transcript

    async def transcribe(self, audio: bytes, filename: str = "voice.webm") -> str:
        return self.transcript


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.asyncio
async def test_voice_analyze_blends_transcript_and_tone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(voice, "get_llm_provider", lambda: FakeTranscriber())
    monkeypatch.setattr(
        goemotions_provider,
        "classify",
        lambda text: {"sadness": 0.8, "neutral": 0.2},
    )
    monkeypatch.setattr(
        speech_emotion_provider,
        "classify",
        lambda audio: {"sadness": 0.9, "neutral": 0.1},
    )

    async with _client() as client:
        resp = await client.post(
            "/voice/analyze",
            data={"user_id": "user-1"},
            files={"file": ("note.webm", b"fake-audio", "audio/webm")},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["transcript"] == "I feel calm but a little sad"
    assert body["mood"]["label"] == "Sadness"
    assert body["mood"]["confidence"] > 0.8
    assert body["search_query"] == "melancholic indie folk"
    assert body["arc_label"] == "wind_down"


@pytest.mark.asyncio
async def test_voice_analyze_works_without_groq_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """The free local speech model is enough to detect mood; Whisper is optional."""
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(
        speech_emotion_provider,
        "classify",
        lambda audio: {"joy": 0.9, "neutral": 0.1},
    )

    async with _client() as client:
        resp = await client.post(
            "/voice/analyze",
            data={"user_id": "user-1"},
            files={"file": ("note.webm", b"fake-audio", "audio/webm")},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["transcript"] == ""
    assert body["mood"]["label"] == "Joy"
    assert body["search_query"] == "bright upbeat pop songs"
    assert body["arc_label"] == "build"


@pytest.mark.asyncio
async def test_voice_analyze_rejects_unsupported_audio(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", "test-key")

    async with _client() as client:
        resp = await client.post(
            "/voice/analyze",
            data={"user_id": "user-1"},
            files={"file": ("note.txt", b"not audio", "text/plain")},
        )

    assert resp.status_code == 415


@pytest.mark.asyncio
async def test_voice_analyze_rejects_empty_recording(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", "test-key")

    async with _client() as client:
        resp = await client.post(
            "/voice/analyze",
            data={"user_id": "user-1"},
            files={"file": ("note.webm", b"", "audio/webm")},
        )

    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_voice_analyze_reports_model_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", "")

    def explode(audio: bytes) -> dict[str, float]:
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(speech_emotion_provider, "classify", explode)

    async with _client() as client:
        resp = await client.post(
            "/voice/analyze",
            data={"user_id": "user-1"},
            files={"file": ("note.webm", b"fake-audio", "audio/webm")},
        )

    assert resp.status_code == 502


def test_blend_mood_scores_prefers_text_but_keeps_tone_signal() -> None:
    blended = voice.blend_mood_scores(
        {"sadness": 1.0},
        {"joy": 1.0},
        text_weight=0.65,
    )
    assert blended["sadness"] == pytest.approx(0.65, abs=0.001)
    assert blended["joy"] == pytest.approx(0.35, abs=0.001)

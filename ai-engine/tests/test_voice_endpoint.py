import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from agents.base import AgentContext, AgentResult
from service import voice
from service.config import settings

app = FastAPI()
app.include_router(voice.router, prefix="/voice")


class FakeTranscriber:
    def __init__(self, transcript: str = "I feel calm but a little sad") -> None:
        self.transcript = transcript

    async def transcribe(self, audio: bytes, filename: str = "voice.webm") -> str:
        return self.transcript


class FakeMoodAgent:
    async def run(self, ctx: AgentContext) -> AgentResult:
        return AgentResult(
            agent_name="mood_agent",
            data={
                "valence": -0.2,
                "arousal": -0.3,
                "label": "Sadness",
                "confidence": 0.78,
                "emotion_scores": {"sadness": 0.78, "neutral": 0.22},
            },
        )


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.asyncio
async def test_voice_analyze_returns_transcript_and_mood(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(voice, "get_llm_provider", lambda: FakeTranscriber())
    monkeypatch.setattr(voice, "MoodAgent", FakeMoodAgent)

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
    assert body["mood"]["confidence"] == 0.78
    assert body["search_query"] == "melancholic indie folk"
    assert body["arc_label"] == "wind_down"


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
async def test_voice_analyze_requires_groq_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", "")

    async with _client() as client:
        resp = await client.post(
            "/voice/analyze",
            data={"user_id": "user-1"},
            files={"file": ("note.webm", b"fake-audio", "audio/webm")},
        )

    assert resp.status_code == 503
    assert "GROQ_API_KEY" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_voice_analyze_rejects_silent_transcript(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(voice, "get_llm_provider", lambda: FakeTranscriber(transcript="   "))

    async with _client() as client:
        resp = await client.post(
            "/voice/analyze",
            data={"user_id": "user-1"},
            files={"file": ("note.webm", b"fake-audio", "audio/webm")},
        )

    assert resp.status_code == 422

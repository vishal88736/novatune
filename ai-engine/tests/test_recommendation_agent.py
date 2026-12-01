import pytest

from agents.base import AgentContext
from agents.recommendation_agent.agent import RecommendationAgent


class FakeLLM:
    def __init__(self, payload: str) -> None:
        self.payload = payload
        self.calls = 0

    async def complete(self, *args: object, **kwargs: object) -> str:
        self.calls += 1
        return self.payload


class BrokenLLM:
    async def complete(self, *args: object, **kwargs: object) -> str:
        raise RuntimeError("groq is down")


TRACKS = [
    {"id": "a", "title": "Quiet", "artist": "A", "duration_seconds": 200},
    {"id": "b", "title": "Bright", "artist": "B", "duration_seconds": 190},
]


@pytest.mark.asyncio
async def test_recommendation_agent_ranks_supplied_candidates() -> None:
    agent = RecommendationAgent()
    llm = FakeLLM(
        '{"rankings": ['
        '{"id": "b", "mood_fit": 0.9, "priority": 0.9},'
        '{"id": "a", "mood_fit": 0.4, "priority": 0.2}]}'
    )
    agent._llm = llm  # type: ignore[assignment]
    ctx = AgentContext(
        user_id="u1",
        payload={
            "mood": {"label": "Joy", "valence": 0.8, "arousal": 0.6},
            "candidate_tracks": list(TRACKS),
        },
    )

    result = await agent.run(ctx)

    assert [track["id"] for track in result.data["tracks"]] == ["b", "a"]
    assert "90%" in result.data["tracks"][0]["reason_summary"]
    assert result.data["generated_for_mood"] == "Joy"


@pytest.mark.asyncio
async def test_recommendation_agent_returns_empty_without_candidates() -> None:
    agent = RecommendationAgent()
    llm = FakeLLM("{}")
    agent._llm = llm  # type: ignore[assignment]

    result = await agent.run(AgentContext(user_id="u1", payload={}))

    assert result.data["tracks"] == []
    assert result.trace["reason"] == "no_candidates"
    assert llm.calls == 0


@pytest.mark.asyncio
async def test_recommendation_agent_survives_llm_failure() -> None:
    agent = RecommendationAgent()
    agent._llm = BrokenLLM()  # type: ignore[assignment]

    result = await agent.run(
        AgentContext(
            user_id="u1",
            payload={"mood": {"label": "Sadness"}, "candidate_tracks": list(TRACKS)},
        )
    )

    assert [track["id"] for track in result.data["tracks"]] == ["a", "b"]
    assert all(track["reason_summary"] for track in result.data["tracks"])

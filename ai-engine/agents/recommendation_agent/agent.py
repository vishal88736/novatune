"""
Hybrid recommendation: Qdrant ANN search over tracks_embeddings (query
vector = weighted blend of mood + taste embeddings), diversity injection
reserved for the Discovery Agent's quota, then an LLM re-ranking pass for
final ordering rationale.

Candidate generation lives in website/backend because it owns the YouTube
key and the `tracks` table. This agent ranks and explains the candidates it
receives; when none are supplied it returns an empty batch rather than
inventing placeholder tracks.
"""

import json
import logging
from typing import Any

from agents.base import AgentContext, AgentResult, BaseAgent
from agents.recommendation_agent.prompts import RERANK_PROMPT
from providers.llm.provider_factory import get_llm_provider

logger = logging.getLogger(__name__)

MOOD_TASTE_BLEND_WEIGHTS = {"mood": 0.6, "taste": 0.4}
DEFAULT_MOOD = {"label": "Neutral", "valence": 0.0, "arousal": 0.0}


class RecommendationAgent(BaseAgent):
    name = "recommendation_agent"

    def __init__(self) -> None:
        self._llm = get_llm_provider()

    async def run(self, ctx: AgentContext) -> AgentResult:
        if ctx.payload.get("feedback"):
            # Feedback path: log signal for the nightly taste recompute, no
            # recommendation batch needs to be returned.
            return AgentResult(agent_name=self.name, data={"acknowledged": True}, trace={})

        mood: dict[str, Any] = (
            ctx.payload.get("mood") or ctx.shared_state.get("mood") or DEFAULT_MOOD
        )
        top_genres = list(ctx.shared_state.get("genre_affinity", {}).keys())[:5]
        candidates: list[dict[str, Any]] = (
            ctx.payload.get("candidate_tracks")
            or ctx.shared_state.get("candidate_tracks")
            or []
        )
        arc_label = str(ctx.payload.get("arc_label") or "steady")

        if not candidates:
            return AgentResult(
                agent_name=self.name,
                data={
                    "tracks": [],
                    "arc_label": arc_label,
                    "generated_for_mood": str(mood.get("label", "Neutral")),
                },
                trace={"reason": "no_candidates"},
            )

        rankings = await self._rank(mood, top_genres, candidates)
        ordered = sorted(
            candidates,
            key=lambda c: _priority(rankings, c),
            reverse=True,
        )
        for candidate in ordered:
            candidate["reason_summary"] = _reason(rankings, candidate, mood)

        return AgentResult(
            agent_name=self.name,
            data={
                "tracks": ordered,
                "arc_label": arc_label,
                "generated_for_mood": str(mood.get("label", "Neutral")),
            },
            trace={"ranked_count": len(rankings), "candidate_count": len(candidates)},
        )

    async def _rank(
        self,
        mood: dict[str, Any],
        top_genres: list[str],
        candidates: list[dict[str, Any]],
    ) -> dict[str, dict[str, Any]]:
        """
        Re-ranks candidates with the fast LLM tier. A model failure must not
        take down recommendations: the caller's search order is a reasonable
        fallback.
        """
        try:
            raw = await self._llm.complete(
                "You output only strict JSON.",
                RERANK_PROMPT.format(
                    mood_label=mood.get("label", "Neutral"),
                    valence=mood.get("valence", 0.0),
                    arousal=mood.get("arousal", 0.0),
                    top_genres=top_genres,
                    candidates=json.dumps(
                        [
                            {
                                "id": str(c.get("id")),
                                "title": c.get("title"),
                                "artist": c.get("artist"),
                            }
                            for c in candidates
                        ]
                    ),
                ),
                model_tier="fast",
                json_mode=True,
                temperature=0.3,
                max_tokens=500,
            )
            parsed = json.loads(raw)
        except Exception:  # noqa: BLE001 - re-ranking is an enhancement
            logger.warning("Recommendation re-ranking failed", exc_info=True)
            return {}

        if not isinstance(parsed, dict):
            return {}
        return {
            str(item.get("id")): item
            for item in parsed.get("rankings", [])
            if isinstance(item, dict) and item.get("id")
        }


def _priority(rankings: dict[str, dict[str, Any]], candidate: dict[str, Any]) -> float:
    ranking = rankings.get(str(candidate.get("id")), {})
    try:
        return float(ranking.get("priority", 0.0))
    except (TypeError, ValueError):
        return 0.0


def _reason(
    rankings: dict[str, dict[str, Any]],
    candidate: dict[str, Any],
    mood: dict[str, Any],
) -> str:
    label = str(mood.get("label", "current")).lower()
    ranking = rankings.get(str(candidate.get("id")), {})
    raw_fit = ranking.get("mood_fit")
    if raw_fit is None:
        return f"Picked for your {label} mood"
    try:
        mood_fit = float(raw_fit)
    except (TypeError, ValueError):
        return f"Picked for your {label} mood"
    return f"Mood fit {mood_fit:.0%} with your {label} energy"

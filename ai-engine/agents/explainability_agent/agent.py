"""
Generates the human-readable "why this track, why now" narrative shown in
the Explain drill-down. Uses the fast LLM tier since this sits on a
latency-sensitive click path (the user is actively waiting to see the
rationale after tapping a track).

The backend supplies the grounded track, mood, and signals; this agent never
invents a fallback track or fake weights.
"""

import logging
from typing import Any

from agents.base import AgentContext, AgentResult, BaseAgent
from agents.explainability_agent.prompts import EXPLANATION_PROMPT
from providers.llm.provider_factory import get_llm_provider

logger = logging.getLogger(__name__)


class ExplainabilityAgent(BaseAgent):
    name = "explainability_agent"

    def __init__(self) -> None:
        self._llm = get_llm_provider()

    async def run(self, ctx: AgentContext) -> AgentResult:
        track = ctx.payload.get("track") or ctx.shared_state.get("track")
        if not isinstance(track, dict) or not track.get("title"):
            return AgentResult(
                agent_name=self.name,
                data={"track_title": "", "narrative": "", "signals": []},
                trace={"error": "missing_track"},
            )

        mood: dict[str, Any] = ctx.payload.get("mood") or {"label": "Neutral"}
        signals: list[dict[str, Any]] = (
            ctx.payload.get("signals") or ctx.shared_state.get("signals") or []
        )

        try:
            narrative = await self._llm.complete(
                "You write short, warm, specific explanations. No corporate tone.",
                EXPLANATION_PROMPT.format(
                    track_title=track["title"],
                    artist=track.get("artist", "Unknown artist"),
                    mood_label=mood.get("label", "Neutral"),
                    signals=signals,
                ),
                model_tier="fast",
                temperature=0.6,
                max_tokens=150,
            )
        except Exception:  # noqa: BLE001 - explanation is an enhancement
            logger.warning("Explanation generation failed", exc_info=True)
            narrative = (
                f"{track['title']} by {track.get('artist', 'Unknown artist')} was picked "
                f"for your {str(mood.get('label', 'current')).lower()} mood."
            )

        return AgentResult(
            agent_name=self.name,
            data={
                "track_title": track["title"],
                "narrative": narrative,
                "signals": signals,
            },
            trace={"track_id": ctx.payload.get("track_id")},
        )

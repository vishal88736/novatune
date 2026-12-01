"""
Surfaces underexposed artists matching the user's taste/mood, explicitly
penalizing popularity_score so VibeAI doesn't converge on the same
mainstream catalog every other recommender pushes.

As with the Recommendation Agent, candidate generation belongs to
website/backend (it owns the catalog). This agent only filters the supplied
candidates and returns an empty batch when none are available.
"""

from typing import Any

from agents.base import AgentContext, AgentResult, BaseAgent

POPULARITY_CEILING = 0.35  # tracks above this popularity_score are not hidden gems


class DiscoveryAgent(BaseAgent):
    name = "discovery_agent"

    async def run(self, ctx: AgentContext) -> AgentResult:
        candidates: list[dict[str, Any]] = (
            ctx.payload.get("candidate_tracks")
            or ctx.shared_state.get("candidate_tracks")
            or []
        )
        hidden_gems = [
            c for c in candidates if float(c.get("popularity_score") or 0) <= POPULARITY_CEILING
        ][:20]
        for candidate in hidden_gems:
            candidate.setdefault(
                "reason_summary", "Under-the-radar artist matching your taste profile"
            )

        return AgentResult(
            agent_name=self.name,
            data={
                "tracks": hidden_gems,
                "arc_label": "discovery",
                "generated_for_mood": "exploratory",
            },
            trace={"pool_size": len(candidates), "surfaced": len(hidden_gems)},
        )

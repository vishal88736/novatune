"""
Builds/serves the user's taste embedding — a weighted centroid of liked and
completed tracks' embeddings in Qdrant, plus a genre/artist affinity map
computed from listening_events. Heavy recompute happens nightly via Celery
(website/backend), so this agent mostly serves the cached profile and
performs light incremental nudges on strong real-time signals.

Affinity data is never invented here: callers (or the context bus) supply
the cached profile, and an empty profile is returned when none is available.
"""

from typing import Any

from agents.base import AgentContext, AgentResult, BaseAgent


class TasteProfilingAgent(BaseAgent):
    name = "taste_profiling_agent"

    async def run(self, ctx: AgentContext) -> AgentResult:
        genre_affinity: dict[str, Any] = (
            ctx.payload.get("genre_affinity")
            or ctx.shared_state.get("genre_affinity")
            or {}
        )
        artist_affinity: dict[str, Any] = (
            ctx.payload.get("artist_affinity")
            or ctx.shared_state.get("artist_affinity")
            or {}
        )
        embedding_ref = (
            ctx.payload.get("embedding_ref")
            or ctx.shared_state.get("embedding_ref")
        )

        return AgentResult(
            agent_name=self.name,
            data={
                "genre_affinity": genre_affinity,
                "artist_affinity": artist_affinity,
                "embedding_ref": embedding_ref,
            },
            trace={"source": "cached_profile" if genre_affinity or artist_affinity else "empty"},
        )

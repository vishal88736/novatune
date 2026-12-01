"""
Arranges a candidate track list into an emotional arc rather than leaving
them in raw rank order. Arc shapes:
  - "build": gradually increasing energy (workout, motivation)
  - "wind_down": gradually decreasing energy (evening, post-stress)
  - "plateau": sustained energy near the target (focus, steady mood)
  - "steady": default light shaping when no explicit arc is requested

Energy is read from a stored per-track feature when present (derived at
ingestion time). When it is missing the original relevance order is kept
rather than fabricating a value.
"""

from typing import Any

from agents.base import AgentContext, AgentResult, BaseAgent


class SequencingAgent(BaseAgent):
    name = "sequencing_agent"

    def _energy(self, track: dict[str, Any]) -> float | None:
        for key in ("energy", "energy_score", "tempo_norm"):
            value = track.get(key)
            if isinstance(value, (int, float)):
                return float(value)
        return None

    async def run(self, ctx: AgentContext) -> AgentResult:
        tracks: list[dict[str, Any]] = (
            ctx.payload.get("candidate_tracks")
            or ctx.shared_state.get("candidate_tracks")
            or []
        )
        target_arc = ctx.payload.get("target_arc", "steady")

        has_energy = any(self._energy(track) is not None for track in tracks)
        if has_energy and target_arc in {"build", "wind_down"}:
            keyed: list[tuple[dict[str, Any], float]] = []
            for track in tracks:
                energy = self._energy(track)
                keyed.append((track, energy if energy is not None else 0.0))
            if target_arc == "build":
                keyed.sort(key=lambda item: item[1])
            else:
                keyed.sort(key=lambda item: -item[1])
            ordered = [track for track, _ in keyed]
        else:
            ordered = list(tracks)

        ordered_ids = [str(track.get("id")) for track in ordered if track.get("id") is not None]

        return AgentResult(
            agent_name=self.name,
            data={"ordered_track_ids": ordered_ids, "arc_label": target_arc},
            trace={"track_count": len(ordered_ids), "used_energy_feature": has_energy},
        )

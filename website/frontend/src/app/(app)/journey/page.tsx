"use client";

import { SurfaceCard } from "@/components/shared/surface-card";
import { MoodTimeline } from "@/components/analytics/mood-timeline";
import { useJourney } from "@/hooks/use-journey";

export default function JourneyPage() {
  const { data, isLoading, isError } = useJourney();
  const timeline = (data?.timeline ?? []).map((point) => ({
    date: point.date,
    valence: point.valence,
  }));
  const milestones = data?.milestones ?? [];

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="font-[var(--font-display)] text-3xl font-bold">Emotional Journey</h1>
        <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
          The Memory Agent's long-term view of how you've been feeling.
        </p>
      </div>

      {isLoading && (
        <p className="text-sm text-[var(--color-ink-muted)]">Reading your mood history…</p>
      )}

      {isError && (
        <SurfaceCard className="text-sm text-[var(--color-ink-muted)]">
          We couldn't load your journey right now. Try again in a moment.
        </SurfaceCard>
      )}

      {!isLoading && !isError && timeline.length === 0 && (
        <SurfaceCard className="text-sm text-[var(--color-ink-muted)]">
          Nothing here yet — check in with your mood or record a voice note and your
          journey will start filling in.
        </SurfaceCard>
      )}

      {timeline.length > 0 && (
        <>
          <SurfaceCard strong>
            <MoodTimeline data={timeline} />
          </SurfaceCard>

          {data?.summary && (
            <SurfaceCard className="text-sm leading-relaxed text-[var(--color-ink-soft)]">
              {data.summary}
            </SurfaceCard>
          )}

          <div className="flex flex-col gap-3">
            {milestones.length === 0 ? (
              <p className="text-xs text-[var(--color-ink-muted)]">
                No milestones detected yet. Keep checking in — patterns show up over time.
              </p>
            ) : (
              milestones.map((milestone) => (
                <SurfaceCard key={`${milestone.date}-${milestone.label}`} className="flex gap-4">
                  <span className="font-[var(--font-mono)] text-xs text-[var(--color-grape)]">
                    {milestone.date}
                  </span>
                  <div>
                    <p className="text-sm font-medium">{milestone.label}</p>
                    <p className="text-xs text-[var(--color-ink-muted)]">{milestone.detail}</p>
                  </div>
                </SurfaceCard>
              ))
            )}
          </div>
        </>
      )}
    </div>
  );
}

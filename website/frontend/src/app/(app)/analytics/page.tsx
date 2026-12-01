"use client";

import { SurfaceCard } from "@/components/shared/surface-card";
import { GenreRadar } from "@/components/analytics/genre-radar";
import { ListeningHeatmap } from "@/components/analytics/listening-heatmap";
import { MoodTimeline } from "@/components/analytics/mood-timeline";
import {
  useAnalyticsOverview,
  useCheckinActivity,
  useGenreRadar,
  useMoodTimeline,
} from "@/hooks/use-analytics";

const EMPTY_HEATMAP = Array.from({ length: 7 }, () => Array.from({ length: 24 }, () => 0));

export default function AnalyticsPage() {
  const overview = useAnalyticsOverview();
  const genres = useGenreRadar();
  const activity = useCheckinActivity();
  const moodTimeline = useMoodTimeline();

  const genreData = genres.data ?? [];
  const heatmap = activity.data ?? EMPTY_HEATMAP;
  const moodData = (moodTimeline.data ?? []).map((point) => ({
    date: point.date,
    valence: point.valence,
  }));
  const moodDistribution = Object.entries(overview.data?.mood_distribution ?? {}).slice(0, 6);

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="font-[var(--font-display)] text-3xl font-bold">Analytics</h1>
        <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
          What your check-ins and listening history say about your taste.
        </p>
      </div>

      {(overview.isError || genres.isError || activity.isError || moodTimeline.isError) && (
        <SurfaceCard className="text-sm text-[var(--color-ink-muted)]">
          Some analytics aren't available right now. Try again in a moment.
        </SurfaceCard>
      )}

      {overview.isLoading && (
        <p className="text-sm text-[var(--color-ink-muted)]">Crunching your numbers…</p>
      )}

      {moodData.length > 0 && (
        <SurfaceCard strong>
          <h3 className="mb-4 font-[var(--font-display)] text-base font-bold">Mood over time</h3>
          <MoodTimeline data={moodData} />
        </SurfaceCard>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <SurfaceCard strong>
          <h3 className="mb-4 font-[var(--font-display)] text-base font-bold">Genre affinity</h3>
          {genreData.length > 0 ? (
            <GenreRadar data={genreData} />
          ) : (
            <p className="py-10 text-center text-sm text-[var(--color-ink-muted)]">
              Genres appear after you play a few recommended tracks.
            </p>
          )}
        </SurfaceCard>

        <SurfaceCard strong>
          <h3 className="mb-1 font-[var(--font-display)] text-base font-bold">Check-in rhythm</h3>
          <p className="mb-4 text-xs text-[var(--color-ink-muted)]">
            When you tend to check in, by day and hour.
          </p>
          <ListeningHeatmap data={heatmap} />
        </SurfaceCard>
      </div>

      {moodDistribution.length > 0 && (
        <SurfaceCard>
          <h3 className="mb-3 font-[var(--font-display)] text-base font-bold">Mood mix</h3>
          <div className="flex flex-wrap gap-2">
            {moodDistribution.map(([label, share]) => (
              <span
                key={label}
                className="rounded-full bg-[var(--color-grape-wash)] px-3 py-1 text-xs text-[var(--color-grape)]"
              >
                {label} · {Math.round(share * 100)}%
              </span>
            ))}
          </div>
        </SurfaceCard>
      )}
    </div>
  );
}

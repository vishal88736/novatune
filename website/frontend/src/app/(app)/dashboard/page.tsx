"use client";

import { MoodCheckinCard } from "@/components/mood/mood-checkin-card";
import { NowPlayingCard } from "@/components/player/now-playing-card";
import { PlaylistRow } from "@/components/recommendation/playlist-row";
import { SurfaceCard } from "@/components/shared/surface-card";
import { useRecommendations } from "@/hooks/use-recommendations";
import { usePlayerStore } from "@/stores/player-store";

export default function DashboardPage() {
  const setQueue = usePlayerStore((s) => s.setQueue);
  const playAt = usePlayerStore((s) => s.playAt);
  const { data, isLoading, isError } = useRecommendations();
  const tracks = data?.tracks ?? [];

  return (
    <div className="flex flex-col gap-10">
      <div>
        <h1 className="font-[var(--font-display)] text-3xl font-bold">Today's Vibe</h1>
        <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
          Check in, and VibeAI will build the next hour around how you actually feel.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_1.2fr]">
        <MoodCheckinCard />
        <NowPlayingCard />
      </div>

      {isLoading && (
        <p className="text-sm text-[var(--color-ink-muted)]">Building a set for right now…</p>
      )}

      {isError && (
        <SurfaceCard className="text-sm text-[var(--color-ink-muted)]">
          We couldn't build a set yet. Check in above, or make sure track search is
          configured on the server.
        </SurfaceCard>
      )}

      {!isLoading && tracks.length > 0 && (
        <PlaylistRow
          title={`Built for your ${data?.generatedForMood.toLowerCase() ?? "current"} mood`}
          tracks={tracks}
          onPlayTrack={(index) => {
            setQueue(tracks);
            playAt(index);
          }}
        />
      )}
    </div>
  );
}

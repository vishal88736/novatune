"use client";

import { DiscoveryGrid } from "@/components/recommendation/discovery-grid";
import { SurfaceCard } from "@/components/shared/surface-card";
import { useHiddenGems } from "@/hooks/use-recommendations";
import { usePlayerStore } from "@/stores/player-store";

export default function DiscoverPage() {
  const setQueue = usePlayerStore((s) => s.setQueue);
  const playAt = usePlayerStore((s) => s.playAt);
  const { data, isLoading, isError } = useHiddenGems();
  const tracks = data?.tracks ?? [];

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="font-[var(--font-display)] text-3xl font-bold">Discover</h1>
        <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
          The Discovery Agent deliberately surfaces artists the popularity algorithm buries.
        </p>
      </div>

      {isLoading && (
        <p className="text-sm text-[var(--color-ink-muted)]">Digging up hidden gems…</p>
      )}

      {isError && (
        <SurfaceCard className="text-sm text-[var(--color-ink-muted)]">
          Discovery isn't available right now. Make sure track search is configured on
          the server, then try again.
        </SurfaceCard>
      )}

      {!isLoading && tracks.length > 0 && (
        <DiscoveryGrid
          tracks={tracks}
          onPlay={(index) => {
            setQueue(tracks);
            playAt(index);
          }}
        />
      )}

      {!isLoading && !isError && tracks.length === 0 && (
        <SurfaceCard className="text-sm text-[var(--color-ink-muted)]">
          No hidden gems yet — check in with your mood first and we'll start digging.
        </SurfaceCard>
      )}
    </div>
  );
}

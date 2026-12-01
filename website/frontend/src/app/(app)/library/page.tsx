"use client";

import Link from "next/link";
import { Trash2, UploadCloud } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SurfaceCard } from "@/components/shared/surface-card";
import { Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api-client";

type Playlist = {
  id: string;
  status: string;
  source: string;
  created_at: string;
};

export default function LibraryPage() {
  const queryClient = useQueryClient();

  const { data, isLoading, isError } = useQuery({
    queryKey: ["playlists"],
    queryFn: () => apiClient.get<Playlist[]>("/playlists"),
    refetchInterval: (query) => {
      const rows = query.state.data ?? [];
      return rows.some((p) => p.status === "processing" || p.status === "pending")
        ? 3000
        : false;
    },
    retry: 1,
  });

  const remove = useMutation({
    mutationFn: (id: string) => apiClient.delete(`/playlists/${id}`),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["playlists"] }),
  });

  const playlists = data ?? [];

  return (
    <div className="flex flex-col gap-8">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-[var(--font-display)] text-3xl font-bold">Library</h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Your uploaded playlists and taste profile.
          </p>
        </div>
        <Link href="/library/upload">
          <Button size="sm" variant="secondary">
            <UploadCloud size={16} /> Upload playlist
          </Button>
        </Link>
      </div>

      {isLoading && (
        <p className="text-sm text-[var(--color-ink-muted)]">Loading your library…</p>
      )}

      {isError && (
        <SurfaceCard className="text-sm text-[var(--color-ink-muted)]">
          We couldn't load your playlists right now.
        </SurfaceCard>
      )}

      {!isLoading && !isError && playlists.length === 0 && (
        <SurfaceCard className="flex flex-col items-center justify-center gap-3 py-16 text-center">
          <UploadCloud size={28} className="text-[var(--color-ink-muted)]" />
          <p className="text-sm text-[var(--color-ink-muted)]">
            No playlists uploaded yet. Upload one and the Playlist Upload Analysis Agent
            will break down its genre and mood DNA in seconds.
          </p>
          <Link href="/library/upload">
            <Button size="sm" className="mt-2">Upload your first playlist</Button>
          </Link>
        </SurfaceCard>
      )}

      {playlists.length > 0 && (
        <div className="flex flex-col gap-3">
          {playlists.map((playlist) => (
            <SurfaceCard key={playlist.id} className="flex items-center justify-between gap-4">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium">
                  {playlist.source.replace(/_/g, " ")}
                </p>
                <p className="text-xs text-[var(--color-ink-muted)]">
                  {new Date(playlist.created_at).toLocaleDateString()} · {playlist.status}
                </p>
              </div>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => remove.mutate(playlist.id)}
                disabled={remove.isPending}
                aria-label="Delete playlist"
              >
                <Trash2 size={14} />
              </Button>
            </SurfaceCard>
          ))}
        </div>
      )}
    </div>
  );
}

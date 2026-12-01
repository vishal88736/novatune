"use client";

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";
import type { QueueTrack } from "@/stores/player-store";

export interface RecommendationBatchResponse {
  tracks: {
    id: string;
    youtube_video_id: string;
    title: string;
    artist: string;
    duration_seconds: number;
    thumbnail_url: string;
    reason_summary?: string | null;
  }[];
  arc_label: string;
  generated_for_mood: string;
}

export interface RecommendationBatch {
  tracks: QueueTrack[];
  arcLabel: string;
  generatedForMood: string;
}

function toQueueTrack(track: RecommendationBatchResponse["tracks"][number]): QueueTrack {
  return {
    id: track.id,
    youtubeVideoId: track.youtube_video_id,
    title: track.title,
    artist: track.artist,
    durationSeconds: track.duration_seconds,
    thumbnailUrl: track.thumbnail_url,
    reasonSummary: track.reason_summary ?? undefined,
  };
}

function toBatch(data: RecommendationBatchResponse): RecommendationBatch {
  return {
    tracks: data.tracks.map(toQueueTrack),
    arcLabel: data.arc_label,
    generatedForMood: data.generated_for_mood,
  };
}

export const recommendationKeys = {
  all: ["recommendations"] as const,
  current: (mood?: string) => ["recommendations", "current", mood ?? "latest"] as const,
  hiddenGems: ["recommendations", "hidden-gems"] as const,
};

/** Mood-matched batch built from the real catalog. */
export function useRecommendations(mood?: string) {
  return useQuery({
    queryKey: recommendationKeys.current(mood),
    queryFn: async () => {
      const query = mood ? `?mood=${encodeURIComponent(mood)}` : "";
      return toBatch(await apiClient.get<RecommendationBatchResponse>(`/recommendations${query}`));
    },
    staleTime: 5 * 60 * 1000,
    retry: 1,
  });
}

/** Underexposed tracks from the Discovery Agent's catalog. */
export function useHiddenGems() {
  return useQuery({
    queryKey: recommendationKeys.hiddenGems,
    queryFn: async () =>
      toBatch(await apiClient.get<RecommendationBatchResponse>("/discovery/hidden-gems")),
    staleTime: 10 * 60 * 1000,
    retry: 1,
  });
}

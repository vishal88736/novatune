"use client";

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";

export interface AnalyticsOverview {
  total_listen_minutes: number;
  top_genres: Record<string, number>;
  mood_distribution: Record<string, number>;
}

export interface MoodPoint {
  date: string;
  valence: number;
  arousal?: number;
  label?: string;
}

export interface GenrePoint {
  genre: string;
  affinity: number;
}

export function useAnalyticsOverview() {
  return useQuery({
    queryKey: ["analytics", "overview"],
    queryFn: () => apiClient.get<AnalyticsOverview>("/analytics/overview"),
    staleTime: 2 * 60 * 1000,
    retry: 1,
  });
}

export function useMoodTimeline() {
  return useQuery({
    queryKey: ["analytics", "mood-timeline"],
    queryFn: () => apiClient.get<MoodPoint[]>("/analytics/mood-timeline"),
    staleTime: 2 * 60 * 1000,
    retry: 1,
  });
}

export function useGenreRadar() {
  return useQuery({
    queryKey: ["analytics", "genre-radar"],
    queryFn: () => apiClient.get<GenrePoint[]>("/analytics/genre-radar"),
    staleTime: 2 * 60 * 1000,
    retry: 1,
  });
}

export function useCheckinActivity() {
  return useQuery({
    queryKey: ["analytics", "activity"],
    queryFn: () => apiClient.get<number[][]>("/analytics/activity"),
    staleTime: 2 * 60 * 1000,
    retry: 1,
  });
}

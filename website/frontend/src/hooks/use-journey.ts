"use client";

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";

export interface JourneyPoint {
  date: string;
  timestamp?: string;
  valence: number;
  arousal?: number;
  label?: string;
  source?: string;
}

export interface JourneyMilestone {
  date: string;
  label: string;
  detail: string;
}

export interface JourneyResponse {
  timeline: JourneyPoint[];
  milestones: JourneyMilestone[];
  summary: string;
}

export function useJourney() {
  return useQuery({
    queryKey: ["journey"],
    queryFn: () => apiClient.get<JourneyResponse>("/memory/journey"),
    staleTime: 2 * 60 * 1000,
    retry: 1,
  });
}

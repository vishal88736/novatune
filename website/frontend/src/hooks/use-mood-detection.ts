"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";
import { recommendationKeys } from "@/hooks/use-recommendations";
import { useMoodStore, type MoodVector } from "@/stores/mood-store";

interface MoodCheckinResponse {
  valence: number;
  arousal: number;
  label: string;
  emotion_scores: Record<string, number>;
}

/** Submits a manual or text-derived mood signal to the Mood Agent (via backend). */
export function useMoodDetection() {
  const setCurrent = useMoodStore((s) => s.setCurrent);
  const pushHistory = useMoodStore((s) => s.pushHistory);
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: { text?: string; mood_tap?: string }) =>
      apiClient.post<MoodCheckinResponse>("/mood/checkin", payload),
    onSuccess: (data) => {
      const mood: MoodVector = {
        valence: data.valence,
        arousal: data.arousal,
        label: data.label,
        emotionScores: data.emotion_scores,
      };
      setCurrent(mood);
      pushHistory({ timestamp: new Date().toISOString(), mood });
      void queryClient.invalidateQueries({ queryKey: recommendationKeys.all });
      void queryClient.invalidateQueries({ queryKey: ["analytics"] });
      void queryClient.invalidateQueries({ queryKey: ["journey"] });
    },
  });
}

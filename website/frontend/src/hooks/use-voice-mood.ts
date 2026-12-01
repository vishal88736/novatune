"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api-client";
import { recommendationKeys } from "@/hooks/use-recommendations";
import { useChatStore } from "@/stores/chat-store";
import { useMoodStore, type MoodVector } from "@/stores/mood-store";
import { usePlayerStore, type QueueTrack } from "@/stores/player-store";

interface VoiceMoodResponse {
  transcript: string;
  mood: {
    valence: number;
    arousal: number;
    label: string;
    confidence: number;
    emotion_scores: Record<string, number>;
  };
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

function toQueueTrack(track: VoiceMoodResponse["tracks"][number]): QueueTrack {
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

/**
 * Uploads a voice note and fans the result out to the mood history and the
 * player queue. The backend owns transcription, mood detection and catalog
 * search; this hook only translates snake_case API fields into the camelCase
 * store shapes.
 */
export function useVoiceMood() {
  const setCurrent = useMoodStore((store) => store.setCurrent);
  const pushHistory = useMoodStore((store) => store.pushHistory);
  const setQueue = usePlayerStore((store) => store.setQueue);
  const play = usePlayerStore((store) => store.play);
  const setThinking = useChatStore((store) => store.setThinking);
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (audio: Blob) => {
      const form = new FormData();
      form.append("file", audio, "voice-note.webm");
      return apiClient.postForm<VoiceMoodResponse>("/voice/analyze", form);
    },
    onMutate: () => {
      setThinking(true, "mood_agent");
    },
    onSuccess: (data) => {
      const mood: MoodVector = {
        valence: data.mood.valence,
        arousal: data.mood.arousal,
        label: data.mood.label,
        emotionScores: data.mood.emotion_scores,
      };
      setCurrent(mood);
      pushHistory({ timestamp: new Date().toISOString(), mood });
      setQueue(data.tracks.map(toQueueTrack));
      play();
      setThinking(false);
      void queryClient.invalidateQueries({ queryKey: recommendationKeys.all });
      void queryClient.invalidateQueries({ queryKey: ["analytics"] });
      void queryClient.invalidateQueries({ queryKey: ["journey"] });
    },
    onError: () => {
      setThinking(false);
    },
  });
}

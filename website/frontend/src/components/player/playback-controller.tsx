"use client";

import { useEffect, useRef } from "react";
import { useYoutubePlayer } from "@/hooks/use-youtube-player";
import { usePlayerStore } from "@/stores/player-store";

const CONTAINER_ID = "vibeai-youtube-player";

/**
 * Owns the single YouTube IFrame player for the authenticated shell and keeps
 * it in sync with the player store. Mounted once in the app layout so audio
 * survives navigation.
 */
export function PlaybackController() {
  const queue = usePlayerStore((s) => s.queue);
  const currentIndex = usePlayerStore((s) => s.currentIndex);
  const isPlaying = usePlayerStore((s) => s.isPlaying);
  const volume = usePlayerStore((s) => s.volume);
  const next = usePlayerStore((s) => s.next);
  const setProgress = usePlayerStore((s) => s.setProgress);

  const { ready, loadVideo, cueVideo, play, pause, setVolume, getCurrentTime } =
    useYoutubePlayer(CONTAINER_ID, { onEnded: next });

  const track = queue[currentIndex];
  const loadedVideoId = useRef<string | null>(null);

  // Loading a new video is separate from play/pause so pausing mid-track does
  // not reload it when state changes.
  useEffect(() => {
    if (!ready || !track) return;
    if (loadedVideoId.current === track.youtubeVideoId) return;

    loadedVideoId.current = track.youtubeVideoId;
    if (isPlaying) {
      loadVideo(track.youtubeVideoId);
    } else {
      cueVideo(track.youtubeVideoId);
    }
  }, [ready, track, isPlaying, loadVideo, cueVideo]);

  useEffect(() => {
    if (!ready) return;
    if (isPlaying) play();
    else pause();
  }, [ready, isPlaying, play, pause, track?.youtubeVideoId]);

  useEffect(() => {
    if (ready) setVolume(volume);
  }, [ready, volume, setVolume]);

  // The player is the source of truth for elapsed time; mirror it into the
  // store so the dock's progress bar moves.
  useEffect(() => {
    if (!ready || !isPlaying) return;
    const timer = setInterval(() => {
      setProgress(Math.floor(getCurrentTime()));
    }, 1000);
    return () => clearInterval(timer);
  }, [ready, isPlaying, getCurrentTime, setProgress]);

  return (
    <div
      id={CONTAINER_ID}
      aria-hidden
      className="pointer-events-none fixed bottom-0 left-0 h-px w-px overflow-hidden opacity-0"
    />
  );
}

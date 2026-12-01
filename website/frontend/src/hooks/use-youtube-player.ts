"use client";

import { useCallback, useEffect, useRef, useState } from "react";

declare global {
  interface Window {
    YT?: typeof YT;
    onYouTubeIframeAPIReady?: () => void;
  }
}

type Options = {
  onEnded?: () => void;
};

const SCRIPT_ID = "youtube-iframe-api";

/**
 * Thin wrapper around the YouTube IFrame Player API. Loads the API script
 * once, mounts a player into the given container id, and exposes transport
 * controls. The Sequencing Agent decides *what* plays; this hook only
 * concerns itself with *how* playback happens in the browser.
 */
export function useYoutubePlayer(containerId: string, options: Options = {}) {
  const playerRef = useRef<YT.Player | null>(null);
  const [ready, setReady] = useState(false);
  const onEndedRef = useRef(options.onEnded);

  useEffect(() => {
    onEndedRef.current = options.onEnded;
  }, [options.onEnded]);

  useEffect(() => {
    let cancelled = false;

    const createPlayer = () => {
      if (cancelled || playerRef.current) return;
      playerRef.current = new window.YT!.Player(containerId, {
        height: "0",
        width: "0",
        playerVars: {
          autoplay: 0,
          controls: 0,
          playsinline: 1,
          origin: window.location.origin,
        },
        events: {
          onReady: () => {
            if (!cancelled) setReady(true);
          },
          onStateChange: (event) => {
            if (event.data === window.YT?.PlayerState.ENDED) {
              onEndedRef.current?.();
            }
          },
        },
      });
    };

    if (window.YT?.Player) {
      createPlayer();
      return;
    }

    const previous = window.onYouTubeIframeAPIReady;
    window.onYouTubeIframeAPIReady = () => {
      previous?.();
      createPlayer();
    };

    if (!document.getElementById(SCRIPT_ID)) {
      const tag = document.createElement("script");
      tag.id = SCRIPT_ID;
      tag.src = "https://www.youtube.com/iframe_api";
      tag.async = true;
      document.body.appendChild(tag);
    }

    return () => {
      cancelled = true;
      playerRef.current?.destroy();
      playerRef.current = null;
    };
  }, [containerId]);

  const loadVideo = useCallback((videoId: string) => {
    playerRef.current?.loadVideoById(videoId);
  }, []);

  const cueVideo = useCallback((videoId: string) => {
    playerRef.current?.cueVideoById(videoId);
  }, []);

  const play = useCallback(() => {
    playerRef.current?.playVideo();
  }, []);

  const pause = useCallback(() => {
    playerRef.current?.pauseVideo();
  }, []);

  const seekTo = useCallback((seconds: number) => {
    playerRef.current?.seekTo(seconds, true);
  }, []);

  const setVolume = useCallback((v: number) => {
    playerRef.current?.setVolume(Math.round(v * 100));
  }, []);

  const getCurrentTime = useCallback(
    () => playerRef.current?.getCurrentTime() ?? 0,
    [],
  );

  return { ready, loadVideo, cueVideo, play, pause, seekTo, setVolume, getCurrentTime };
}

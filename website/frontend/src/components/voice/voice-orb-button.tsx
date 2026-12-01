"use client";

import { useEffect, useRef, useState } from "react";
import { Mic, Square } from "lucide-react";
import { VibeOrb } from "@/components/magic/vibe-orb";

const MAX_RECORDING_SECONDS = 20;

type Props = {
  onRecording: (audio: Blob) => void;
  disabled?: boolean;
};

/**
 * Records a short voice note with MediaRecorder and hands the blob to the
 * caller. Transport stays out of this component: the chat page and mood card
 * both feed the same `/voice/analyze` pipeline.
 */
export function VoiceOrbButton({ onRecording, disabled = false }: Props) {
  const [recording, setRecording] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const onRecordingRef = useRef(onRecording);

  useEffect(() => {
    onRecordingRef.current = onRecording;
  }, [onRecording]);

  const releaseStream = () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  };

  const clearTimer = () => {
    if (timeoutRef.current) {
      clearTimeout(timeoutRef.current);
      timeoutRef.current = null;
    }
  };

  useEffect(() => {
    return () => {
      clearTimer();
      releaseStream();
      if (recorderRef.current?.state === "recording") {
        recorderRef.current.stop();
      }
    };
  }, []);

  const stop = () => {
    clearTimer();
    if (recorderRef.current?.state === "recording") {
      recorderRef.current.stop();
    }
  };

  const start = async () => {
    setError(null);

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("Voice notes aren't supported in this browser.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const mimeType = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/mp4",
        "audio/ogg",
      ].find((type) => MediaRecorder.isTypeSupported?.(type));

      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      recorderRef.current = recorder;
      chunksRef.current = [];

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, {
          type: recorder.mimeType || mimeType || "audio/webm",
        });
        clearTimer();
        releaseStream();
        setRecording(false);
        if (blob.size > 0) onRecordingRef.current(blob);
      };
      recorder.onerror = () => {
        clearTimer();
        releaseStream();
        setRecording(false);
        setError("Recording failed. Try again.");
      };

      recorder.start();
      setRecording(true);
      timeoutRef.current = setTimeout(stop, MAX_RECORDING_SECONDS * 1000);
    } catch {
      releaseStream();
      setRecording(false);
      setError("Microphone access was blocked. Allow it in your browser settings.");
    }
  };

  const toggle = () => {
    if (disabled) return;
    if (recording) {
      stop();
    } else {
      void start();
    }
  };

  return (
    <button
      type="button"
      onClick={toggle}
      disabled={disabled}
      aria-label={recording ? "Stop recording" : "Record a voice note"}
      aria-pressed={recording}
      title={error ?? (recording ? "Stop recording" : "Record a voice note")}
      className="relative flex h-11 w-11 shrink-0 items-center justify-center rounded-full surface disabled:opacity-50"
    >
      {recording ? (
        <>
          <VibeOrb size={30} listening energy={0.8} />
          <span className="absolute -right-0.5 -top-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-[var(--color-coral)] text-white">
            <Square size={8} fill="currentColor" />
          </span>
        </>
      ) : (
        <Mic size={18} className="text-[var(--color-ink-soft)]" />
      )}
      {error && (
        <span role="alert" className="sr-only">
          {error}
        </span>
      )}
    </button>
  );
}

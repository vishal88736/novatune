"use client";

import { SurfaceCard } from "@/components/shared/surface-card";
import { MoodWheel } from "./mood-wheel";
import { useMoodDetection } from "@/hooks/use-mood-detection";
import { useVoiceMood } from "@/hooks/use-voice-mood";
import { EmotionBadge } from "./emotion-badge";
import { useMoodStore } from "@/stores/mood-store";
import { VoiceOrbButton } from "@/components/voice/voice-orb-button";

export function MoodCheckinCard() {
  const { mutate, isPending } = useMoodDetection();
  const { mutate: analyzeVoice, isPending: isVoicePending } = useVoiceMood();
  const current = useMoodStore((s) => s.current);

  return (
    <SurfaceCard strong className="flex flex-col items-center gap-6 py-8">
      <MoodWheel onSelect={(label) => mutate({ mood_tap: label })} />
      <div className="flex items-center gap-3">
        <VoiceOrbButton
          onRecording={(audio) => analyzeVoice(audio)}
          disabled={isVoicePending}
        />
        <p className="text-xs text-[var(--color-ink-muted)]">
          {isVoicePending ? "Reading your tone…" : "Or just say how you feel"}
        </p>
      </div>
      {(isPending || isVoicePending) && (
        <p className="text-xs text-[var(--color-ink-muted)]">Reading your vibe…</p>
      )}
      {current && !isPending && !isVoicePending && <EmotionBadge mood={current} />}
    </SurfaceCard>
  );
}

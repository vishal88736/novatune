"use client";

import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { SurfaceCard } from "@/components/shared/surface-card";
import { ExplanationPanel } from "@/components/explainability/explanation-panel";
import { apiClient } from "@/lib/api-client";

type ExplanationResponse = {
  track_title?: string;
  narrative?: string;
  signals?: { label: string; weight: number }[];
};

export default function ExplainPage() {
  const params = useParams<{ trackId: string }>();
  const trackId = params.trackId;

  const { data, isLoading, isError } = useQuery({
    queryKey: ["explain", trackId],
    queryFn: () => apiClient.get<ExplanationResponse>(`/explain/${trackId}`),
    retry: 1,
  });

  return (
    <div className="mx-auto max-w-xl">
      <h1 className="mb-6 font-[var(--font-display)] text-2xl font-bold">Explanation</h1>
      {isLoading && (
        <p className="text-sm text-[var(--color-ink-muted)]">Reading the track…</p>
      )}
      {isError && (
        <SurfaceCard className="text-sm text-[var(--color-ink-muted)]">
          We couldn't explain that track. It may not be in your catalog yet.
        </SurfaceCard>
      )}
      {data && (
        <>
          <ExplanationPanel
            trackTitle={data.track_title ?? "This track"}
            narrative={
              data.narrative ??
              "No explanation available yet — play a few tracks and check back."
            }
            signals={data.signals ?? []}
          />
          <p className="mt-3 text-xs text-[var(--color-ink-muted)]">Track ID: {trackId}</p>
        </>
      )}
    </div>
  );
}

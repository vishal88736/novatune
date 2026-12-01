"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SurfaceCard } from "@/components/shared/surface-card";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useSession, signOut } from "@/lib/auth-client";
import { apiClient } from "@/lib/api-client";

export default function SettingsPage() {
  const { data: session } = useSession();
  const queryClient = useQueryClient();
  const [name, setName] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const profile = useQuery({
    queryKey: ["profile"],
    queryFn: () => apiClient.post<{ display_name: string }>("/auth/session/sync"),
    enabled: !!session?.user,
    retry: 1,
  });

  const currentName =
    name ?? profile.data?.display_name ?? session?.user?.name ?? "";

  const save = useMutation({
    mutationFn: () =>
      apiClient.patch<{ display_name: string }>("/auth/profile", {
        display_name: currentName,
      }),
    onSuccess: (data) => {
      setSaved(true);
      setName(data.display_name);
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
    },
  });

  return (
    <div className="mx-auto flex max-w-xl flex-col gap-6">
      <h1 className="font-[var(--font-display)] text-3xl font-bold">Settings</h1>

      <SurfaceCard strong>
        <h3 className="mb-4 font-[var(--font-display)] text-base font-bold">Profile</h3>
        <div className="flex flex-col gap-4">
          <div>
            <Label htmlFor="name">Name</Label>
            <Input
              id="name"
              value={currentName}
              onChange={(e) => {
                setName(e.target.value);
                setSaved(false);
              }}
            />
          </div>
          <div>
            <Label htmlFor="email">Email</Label>
            <Input id="email" defaultValue={session?.user?.email ?? ""} disabled />
          </div>
          <div className="flex items-center gap-3">
            <Button
              onClick={() => save.mutate()}
              disabled={save.isPending || currentName.trim().length === 0}
            >
              {save.isPending ? "Saving…" : "Save changes"}
            </Button>
            {saved && !save.isPending && (
              <span className="text-xs text-[var(--color-grape)]">Saved.</span>
            )}
            {save.isError && (
              <span className="text-xs text-red-500">
                {save.error instanceof Error ? save.error.message : "Couldn't save."}
              </span>
            )}
          </div>
        </div>
      </SurfaceCard>

      <SurfaceCard>
        <h3 className="mb-2 font-[var(--font-display)] text-base font-bold">Session</h3>
        <p className="mb-4 text-sm text-[var(--color-ink-muted)]">Sign out of VibeAI on this device.</p>
        <Button variant="outline" onClick={() => signOut()}>Sign out</Button>
      </SurfaceCard>
    </div>
  );
}

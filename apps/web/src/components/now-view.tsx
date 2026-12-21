"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, apiFetch } from "@/lib/api-client";
import { queryKeys, workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import { OnboardingCard } from "@/components/onboarding-card";
import { useTheme } from "@/components/theme-context";
import { CommandDeckNow } from "@/components/now-views/command-deck-now";
import { QuietRailNow } from "@/components/now-views/quiet-rail-now";
import { SpotlightNow } from "@/components/now-views/spotlight-now";
import { TriageDeskNow } from "@/components/now-views/triage-desk-now";
import type { NowModel } from "@/components/now-views/shared";
import type { NowResponse, Workspace } from "@/lib/types";

interface NowViewProps {
  userId: string;
  workspace: Workspace;
  userName?: string;
}

export function NowView({ userId, workspace, userName }: NowViewProps) {
  const { t } = useI18n();
  const { theme } = useTheme();
  const queryClient = useQueryClient();
  const canWrite = workspace.role !== "viewer";

  const nowQuery = useQuery({
    queryKey: queryKeys.now(userId, workspace.id),
    queryFn: () => apiFetch<NowResponse>(`${workspaceEndpoint(workspace.id)}/now`),
  });

  const pinMutation = useMutation({
    mutationFn: ({ id, pinned }: { id: string; pinned: boolean }) =>
      apiFetch<void>(
        `${workspaceEndpoint(workspace.id)}/documents/${id}/pin`,
        { method: pinned ? "DELETE" : "PUT" },
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: queryKeys.now(userId, workspace.id),
      });
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspace.id],
      });
    },
  });

  const pinned = nowQuery.data?.pinned ?? [];
  const recent = nowQuery.data?.recent ?? [];
  const pinnedIds = new Set(pinned.map((doc) => doc.id));
  const pinError = pinMutation.error
    ? pinMutation.error instanceof ApiError
      ? pinMutation.error.problem.detail
      : t("now.pinFailed")
    : null;

  const model: NowModel = {
    userId,
    workspace,
    userName,
    canWrite,
    pinned,
    recent,
    loading: nowQuery.isLoading,
    error: nowQuery.isError,
    pinnedIds,
    togglePin: (id, isPinned) => pinMutation.mutate({ id, pinned: isPinned }),
    pinPending: pinMutation.isPending,
    pinError,
  };

  return (
    <>
      {canWrite ? <OnboardingCard userId={userId} workspace={workspace} /> : null}
      {theme === "spotlight" ? (
        <SpotlightNow model={model} />
      ) : theme === "command-deck" ? (
        <CommandDeckNow model={model} />
      ) : theme === "triage-desk" ? (
        <TriageDeskNow model={model} />
      ) : (
        <QuietRailNow model={model} />
      )}
    </>
  );
}

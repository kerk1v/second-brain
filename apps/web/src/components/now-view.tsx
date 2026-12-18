"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { Pin, PinOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { QuickCapture } from "@/components/quick-capture";
import { ApiError, apiFetch } from "@/lib/api-client";
import { queryKeys, workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { DocumentSummary, NowResponse, Workspace } from "@/lib/types";

interface NowViewProps {
  userId: string;
  workspace: Workspace;
}

export function NowView({ userId, workspace }: NowViewProps) {
  const { t } = useI18n();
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
    },
  });

  const pinnedIds = new Set(nowQuery.data?.pinned.map((d) => d.id) ?? []);

  function renderList(items: DocumentSummary[], kind: "pinned" | "recent") {
    if (items.length === 0) {
      return (
        <p className="text-sm text-muted-foreground">
          {kind === "pinned" ? t("now.noPinned") : t("now.noRecent")}
        </p>
      );
    }
    return (
      <ul className="flex flex-col divide-y divide-border">
        {items.map((doc) => {
          const isPinned = pinnedIds.has(doc.id);
          return (
            <li key={doc.id} className="flex items-center justify-between gap-2">
              <Link
                href={`/app/${workspace.id}/doc/${doc.id}`}
                className="flex-1 rounded-sm px-2 py-3 hover:bg-muted focus-visible:bg-muted"
              >
                <span className="font-medium">
                  {doc.title.trim() || t("docs.untitled")}
                </span>
              </Link>
              {canWrite ? (
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={isPinned ? t("now.unpin") : t("now.pin")}
                  aria-pressed={isPinned}
                  onClick={() =>
                    pinMutation.mutate({ id: doc.id, pinned: isPinned })
                  }
                  disabled={pinMutation.isPending}
                >
                  {isPinned ? (
                    <PinOff aria-hidden="true" className="h-4 w-4" />
                  ) : (
                    <Pin aria-hidden="true" className="h-4 w-4" />
                  )}
                </Button>
              ) : null}
            </li>
          );
        })}
      </ul>
    );
  }

  const pinError = pinMutation.error
    ? pinMutation.error instanceof ApiError
      ? pinMutation.error.problem.detail
      : t("now.pinFailed")
    : null;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("now.title")}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("now.subtitle")}</p>
      </div>

      {canWrite ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("capture.title")}</CardTitle>
          </CardHeader>
          <CardContent>
            <QuickCapture
              workspaceId={workspace.id}
              userId={userId}
              variant="panel"
            />
          </CardContent>
        </Card>
      ) : null}

      {pinError ? (
        <p role="alert" className="text-sm text-destructive">
          {pinError}
        </p>
      ) : null}

      {nowQuery.isLoading ? (
        <p role="status" className="text-sm text-muted-foreground">
          {t("common.loading")}
        </p>
      ) : null}
      {nowQuery.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {t("docs.loadFailed")}
        </p>
      ) : null}

      {nowQuery.data ? (
        <div className="grid gap-6 md:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>{t("now.pinned")}</CardTitle>
            </CardHeader>
            <CardContent>{renderList(nowQuery.data.pinned, "pinned")}</CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>{t("now.recent")}</CardTitle>
            </CardHeader>
            <CardContent>{renderList(nowQuery.data.recent, "recent")}</CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}

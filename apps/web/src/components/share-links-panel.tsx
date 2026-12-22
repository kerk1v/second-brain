"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api-client";
import { documentEndpoint, queryKeys } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { ShareLink, Workspace } from "@/lib/types";

interface ShareLinksPanelProps {
  userId: string;
  workspace: Workspace;
  documentId: string;
}

export function ShareLinksPanel({ userId, workspace, documentId }: ShareLinksPanelProps) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const canWrite = workspace.role !== "viewer";
  const base = `${documentEndpoint(workspace.id, documentId)}/share-links`;
  const queryKey = [...queryKeys.document(userId, workspace.id, documentId), "share-links"];
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<ShareLink | null>(null);
  const [copied, setCopied] = useState(false);

  const linksQuery = useQuery({
    queryKey,
    queryFn: () => apiFetch<{ items: ShareLink[] }>(base),
  });

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey });
  }

  const createMutation = useMutation({
    mutationFn: () => apiFetch<ShareLink>(base, { method: "POST", body: JSON.stringify({}) }),
    onSuccess: async (link) => {
      setCreated(link);
      setCopied(false);
      setError(null);
      await refresh();
    },
    onError: (err) => {
      setError(
        err instanceof ApiError ? err.problem.detail : t("editor.shareLinkFailed"),
      );
    },
  });

  const revokeMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<void>(`${base}/${id}`, { method: "DELETE" }),
    onSuccess: async () => {
      setCreated(null);
      await refresh();
    },
    onError: (err) => {
      setError(
        err instanceof ApiError ? err.problem.detail : t("editor.shareLinkFailed"),
      );
    },
  });

  const shareUrl =
    created?.path && typeof window !== "undefined"
      ? `${window.location.origin}${created.path}`
      : null;

  async function copyLink() {
    if (!shareUrl) return;
    try {
      await navigator.clipboard.writeText(shareUrl);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  const items = (linksQuery.data?.items ?? []).filter((item) => !item.revoked_at);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("editor.shareTitle")}
          <Help helpKey="help.shareLinks" />
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {canWrite ? (
          <Button
            variant="outline"
            size="sm"
            className="w-fit"
            onClick={() => createMutation.mutate()}
            disabled={createMutation.isPending}
          >
            {t("editor.createShareLink")}
          </Button>
        ) : null}
        {created && shareUrl ? (
          <div role="status" className="flex flex-col gap-2 rounded-md border border-border bg-muted p-2 text-xs">
            <span>{t("editor.shareLinkCreated")} {t("editor.shareLinkPrompt")}</span>
            <code className="break-all">{shareUrl}</code>
            <Button
              variant="outline"
              size="sm"
              className="w-fit"
              onClick={() => void copyLink()}
            >
              {copied ? t("editor.shareLinkCreated") : t("share.copyLink")}
            </Button>
          </div>
        ) : null}
        {linksQuery.data && items.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("editor.noShareLinks")}</p>
        ) : null}
        {items.length > 0 ? (
          <ul className="flex flex-col divide-y divide-border">
            {items.map((item) => (
              <li key={item.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                <span className="text-xs text-muted-foreground">
                  {item.expires_at
                    ? t("legal.effectiveDate", { date: item.expires_at })
                    : t("spaces.statusActive")}
                </span>
                {canWrite ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => revokeMutation.mutate(item.id)}
                    disabled={revokeMutation.isPending}
                  >
                    {t("editor.revokeShareLink")}
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        ) : null}
        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}

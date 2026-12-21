"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiError, apiFetch } from "@/lib/api-client";
import { queryKeys, workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { Tag, Workspace } from "@/lib/types";

interface TagsPanelProps {
  userId: string;
  workspace: Workspace;
}

export function TagsPanel({ userId, workspace }: TagsPanelProps) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const canWrite = workspace.role !== "viewer";
  const [name, setName] = useState("");
  const endpoint = `${workspaceEndpoint(workspace.id)}/tags`;

  const tagsQuery = useQuery({
    queryKey: queryKeys.tags(userId, workspace.id),
    queryFn: () => apiFetch<Tag[]>(endpoint),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<Tag>(endpoint, {
        method: "POST",
        body: JSON.stringify({ name }),
      }),
    onSuccess: async () => {
      setName("");
      await queryClient.invalidateQueries({
        queryKey: queryKeys.tags(userId, workspace.id),
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<void>(`${endpoint}/${id}`, { method: "DELETE" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: queryKeys.tags(userId, workspace.id),
      });
    },
  });

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (name.trim()) createMutation.mutate();
  }

  const error = createMutation.error ?? deleteMutation.error;
  const errorMessage = error
    ? error instanceof ApiError
      ? error.problem.detail
      : t("tags.failed")
    : null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("tags.title")}
          <Help helpKey="help.tags" />
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {tagsQuery.isLoading ? (
          <p role="status" className="text-sm text-muted-foreground">
            {t("common.loading")}
          </p>
        ) : null}
        {tagsQuery.data && tagsQuery.data.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("tags.empty")}</p>
        ) : null}
        <ul className="flex flex-col divide-y divide-border">
          {(tagsQuery.data ?? []).map((tag) => (
            <li key={tag.id} className="flex items-center justify-between py-2">
              <span className="text-sm">{tag.name}</span>
              {canWrite ? (
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={t("tags.delete", { name: tag.name })}
                  onClick={() => deleteMutation.mutate(tag.id)}
                  disabled={deleteMutation.isPending}
                >
                  {t("common.delete")}
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
        {errorMessage ? (
          <p role="alert" className="text-sm text-destructive">
            {errorMessage}
          </p>
        ) : null}
        {canWrite ? (
          <form onSubmit={onSubmit} className="flex flex-wrap gap-2">
            <label htmlFor="new-tag-name" className="sr-only">
              {t("tags.newPlaceholder")}
            </label>
            <Input
              id="new-tag-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder={t("tags.newPlaceholder")}
              className="min-w-[10rem] flex-1"
            />
            <Button type="submit" disabled={createMutation.isPending || !name.trim()}>
              {t("tags.create")}
            </Button>
          </form>
        ) : null}
      </CardContent>
    </Card>
  );
}

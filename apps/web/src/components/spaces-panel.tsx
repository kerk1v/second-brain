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
import type { Space, Workspace } from "@/lib/types";

interface SpacesPanelProps {
  userId: string;
  workspace: Workspace;
  selectedSpaceId?: string | null;
  onSelectSpace?: (spaceId: string | null) => void;
}

export function SpacesPanel({
  userId,
  workspace,
  selectedSpaceId = null,
  onSelectSpace,
}: SpacesPanelProps) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const canWrite = workspace.role !== "viewer";
  const [name, setName] = useState("");
  const endpoint = `${workspaceEndpoint(workspace.id)}/spaces`;

  const spacesQuery = useQuery({
    queryKey: queryKeys.spaces(userId, workspace.id),
    queryFn: () => apiFetch<Space[]>(endpoint),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<Space>(endpoint, {
        method: "POST",
        body: JSON.stringify({ name }),
      }),
    onSuccess: async () => {
      setName("");
      await queryClient.invalidateQueries({
        queryKey: queryKeys.spaces(userId, workspace.id),
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<void>(`${endpoint}/${id}`, { method: "DELETE" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: queryKeys.spaces(userId, workspace.id),
      });
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspace.id],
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
      : t("spaces.failed")
    : null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("spaces.title")}
          <Help helpKey="help.spaces" />
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {spacesQuery.isLoading ? (
          <p role="status" className="text-sm text-muted-foreground">
            {t("common.loading")}
          </p>
        ) : null}
        {spacesQuery.data && spacesQuery.data.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("spaces.empty")}</p>
        ) : null}
        {onSelectSpace ? (
          <div className="flex flex-wrap gap-2">
            <Button
              variant={selectedSpaceId === null ? "default" : "outline"}
              size="sm"
              onClick={() => onSelectSpace(null)}
            >
              {t("search.all")}
            </Button>
            {(spacesQuery.data ?? []).map((space) => (
              <Button
                key={space.id}
                variant={selectedSpaceId === space.id ? "default" : "outline"}
                size="sm"
                onClick={() => onSelectSpace(space.id)}
              >
                {space.name}
              </Button>
            ))}
          </div>
        ) : (
          <ul className="flex flex-col divide-y divide-border">
            {(spacesQuery.data ?? []).map((space) => (
              <li key={space.id} className="flex items-center justify-between py-2">
                <span className="text-sm">{space.name}</span>
                {canWrite ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={t("spaces.delete", { name: space.name })}
                    onClick={() => deleteMutation.mutate(space.id)}
                    disabled={deleteMutation.isPending}
                  >
                    {t("common.delete")}
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        {errorMessage ? (
          <p role="alert" className="text-sm text-destructive">
            {errorMessage}
          </p>
        ) : null}
        {canWrite ? (
          <form onSubmit={onSubmit} className="flex flex-wrap gap-2">
            <label htmlFor="new-space-name" className="sr-only">
              {t("spaces.newPlaceholder")}
            </label>
            <Input
              id="new-space-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder={t("spaces.newPlaceholder")}
              className="min-w-[10rem] flex-1"
            />
            <Button type="submit" disabled={createMutation.isPending || !name.trim()}>
              {t("spaces.create")}
            </Button>
          </form>
        ) : null}
      </CardContent>
    </Card>
  );
}

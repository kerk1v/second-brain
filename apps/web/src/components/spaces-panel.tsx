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
import type { MessageKey } from "@/lib/messages/en";
import type { Space, SpaceKind, SpaceStatus, Workspace } from "@/lib/types";

interface SpacesPanelProps {
  userId: string;
  workspace: Workspace;
  selectedSpaceId?: string | null;
  onSelectSpace?: (spaceId: string | null) => void;
  allowCreate?: boolean;
  showArchived?: boolean;
}

const KINDS: Array<{ value: SpaceKind; labelKey: MessageKey }> = [
  { value: "project", labelKey: "spaces.kindProject" },
  { value: "area", labelKey: "spaces.kindArea" },
  { value: "resource", labelKey: "spaces.kindResource" },
  { value: "archive", labelKey: "spaces.kindArchive" },
];

const STATUSES: Array<{ value: SpaceStatus; labelKey: MessageKey }> = [
  { value: "active", labelKey: "spaces.statusActive" },
  { value: "paused", labelKey: "spaces.statusPaused" },
  { value: "completed", labelKey: "spaces.statusCompleted" },
];

export function SpacesPanel({
  userId,
  workspace,
  selectedSpaceId = null,
  onSelectSpace,
  allowCreate = true,
  showArchived = false,
}: SpacesPanelProps) {
  const { t, locale } = useI18n();
  const queryClient = useQueryClient();
  const canWrite = workspace.role !== "viewer";
  const [name, setName] = useState("");
  const [kind, setKind] = useState<SpaceKind>("resource");
  const [status, setStatus] = useState<SpaceStatus>("active");
  const [outcome, setOutcome] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [paraMessage, setParaMessage] = useState<"added" | "existing" | null>(null);
  const [showArchivedSpaces, setShowArchivedSpaces] = useState(showArchived);
  const [confirmingPermanentId, setConfirmingPermanentId] = useState<string | null>(null);
  const endpoint = `${workspaceEndpoint(workspace.id)}/spaces`;

  const spacesQuery = useQuery({
    queryKey: [
      ...queryKeys.spaces(userId, workspace.id),
      showArchivedSpaces ? "all" : "active",
    ],
    queryFn: () =>
      apiFetch<Space[]>(
        showArchivedSpaces ? `${endpoint}?include_archived=true` : endpoint,
      ),
  });

  async function refresh() {
    await queryClient.invalidateQueries({
      queryKey: queryKeys.spaces(userId, workspace.id),
    });
    await queryClient.invalidateQueries({
      queryKey: ["documents", userId, workspace.id],
    });
    await queryClient.invalidateQueries({
      queryKey: ["smart-lists", userId, workspace.id],
    });
  }

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<Space>(endpoint, {
        method: "POST",
        body: JSON.stringify({
          name,
          kind,
          status,
          outcome: outcome.trim() || undefined,
          due_date: dueDate || undefined,
        }),
      }),
    onSuccess: async () => {
      setName("");
      setOutcome("");
      setDueDate("");
      await refresh();
    },
  });

  const paraMutation = useMutation({
    mutationFn: () =>
      apiFetch<Space[]>(`${endpoint}/para?locale=${encodeURIComponent(locale)}`, {
        method: "POST",
      }),
    onSuccess: async (affected) => {
      setParaMessage(affected.length > 0 ? "added" : "existing");
      await refresh();
    },
    onError: () => setParaMessage(null),
  });

  const archiveMutation = useMutation({
    mutationFn: ({ id, archived }: { id: string; archived: boolean }) =>
      apiFetch<Space>(`${endpoint}/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ archived }),
      }),
    onSuccess: refresh,
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<void>(`${endpoint}/${id}`, { method: "DELETE" }),
    onSuccess: refresh,
  });

  const permanentDeleteMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<void>(`${endpoint}/${id}/permanent`, { method: "DELETE" }),
    onSuccess: async (_data, id) => {
      setConfirmingPermanentId(null);
      if (selectedSpaceId === id) onSelectSpace?.(null);
      await refresh();
    },
  });

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (name.trim()) createMutation.mutate();
  }

  const error =
    createMutation.error ??
    deleteMutation.error ??
    permanentDeleteMutation.error ??
    archiveMutation.error ??
    paraMutation.error;
  const errorMessage = error
    ? error instanceof ApiError
      ? error.problem.detail
      : t("spaces.failed")
    : null;

  const spaces = spacesQuery.data ?? [];
  const activeSpaces = spaces.filter((space) => !space.archived_at);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("spaces.title")}
          <Help helpKey="help.paraSpaces" />
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <Button
          variant="outline"
          size="sm"
          className="w-fit"
          aria-pressed={showArchivedSpaces}
          onClick={() => setShowArchivedSpaces((value) => !value)}
        >
          {showArchivedSpaces ? t("spaces.hideArchived") : t("spaces.showArchived")}
        </Button>
        {spacesQuery.isLoading ? (
          <p role="status" className="text-sm text-muted-foreground">
            {t("common.loading")}
          </p>
        ) : null}
        {spacesQuery.data && spaces.length === 0 ? (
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
            {activeSpaces.map((space) => (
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
        ) : null}
        {spaces.length > 0 ? (
          <ul className="flex flex-col divide-y divide-border">
            {spaces.map((space) => {
              const kindLabel = KINDS.find((item) => item.value === space.kind)?.labelKey;
              const statusLabel = STATUSES.find((item) => item.value === space.status)?.labelKey;
              const archived = Boolean(space.archived_at);
              return (
                <li key={space.id} className="flex flex-col gap-1 py-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-medium">{space.name}</span>
                    <span className="flex flex-wrap items-center gap-2">
                      {kindLabel ? (
                        <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">
                          {t(kindLabel)}
                        </span>
                      ) : null}
                      {space.kind === "project" && statusLabel ? (
                        <span className="rounded-full bg-accent px-2 py-0.5 text-[11px] text-accent-foreground">
                          {t(statusLabel)}
                        </span>
                      ) : null}
                      {archived ? (
                        <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">
                          {t("spaces.archivedBadge")}
                        </span>
                      ) : null}
                      {canWrite && (onSelectSpace || archived) ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={
                            archived
                              ? t("spaces.unarchiveNamed", { name: space.name })
                              : t("spaces.archiveNamed", { name: space.name })
                          }
                          onClick={() =>
                            archiveMutation.mutate({ id: space.id, archived: !archived })
                          }
                          disabled={archiveMutation.isPending}
                        >
                          {archived ? t("editor.unarchive") : t("editor.archive")}
                        </Button>
                      ) : null}
                      {canWrite && !onSelectSpace && !archived ? (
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
                      {canWrite && archived ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={t("spaces.deletePermanentNamed", {
                            name: space.name,
                          })}
                          onClick={() => setConfirmingPermanentId(space.id)}
                          disabled={permanentDeleteMutation.isPending}
                        >
                          {t("spaces.deletePermanent")}
                        </Button>
                      ) : null}
                    </span>
                  </div>
                  {confirmingPermanentId === space.id ? (
                    <div
                      role="group"
                      aria-label={t("spaces.deletePermanentNamed", { name: space.name })}
                      className="flex flex-wrap items-center gap-2 rounded-md border border-destructive/40 bg-destructive/5 px-2 py-1.5 text-sm"
                    >
                      <span>{t("spaces.confirmPermanentDelete")}</span>
                      <Button
                        variant="destructive"
                        size="sm"
                        onClick={() => permanentDeleteMutation.mutate(space.id)}
                        disabled={permanentDeleteMutation.isPending}
                      >
                        {permanentDeleteMutation.isPending
                          ? t("common.saving")
                          : t("spaces.deletePermanent")}
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => setConfirmingPermanentId(null)}
                      >
                        {t("common.cancel")}
                      </Button>
                    </div>
                  ) : null}
                  {space.outcome ? (
                    <span className="text-xs text-muted-foreground">{space.outcome}</span>
                  ) : null}
                  {space.kind === "project" && space.due_date ? (
                    <span className="text-xs text-muted-foreground">{space.due_date}</span>
                  ) : null}
                </li>
              );
            })}
          </ul>
        ) : null}
        {errorMessage ? (
          <p role="alert" className="text-sm text-destructive">
            {errorMessage}
          </p>
        ) : null}
        {canWrite && allowCreate ? (
          <>
            {canWrite ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => paraMutation.mutate()}
                disabled={paraMutation.isPending}
                className="w-fit"
              >
                {t("spaces.createPara")}
              </Button>
            ) : null}
            {paraMessage ? (
              <p role="status" className="text-xs text-muted-foreground">
                {t(paraMessage === "added" ? "spaces.paraAdded" : "spaces.paraExisting")}
              </p>
            ) : null}
            <form onSubmit={onSubmit} className="flex flex-col gap-2">
              <div className="flex flex-wrap gap-2">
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
                <select
                  aria-label={t("spaces.kindLabel")}
                  value={kind}
                  onChange={(event) => setKind(event.target.value as SpaceKind)}
                  className="h-10 rounded-md border border-border bg-card px-2 text-sm"
                >
                  {KINDS.map((item) => (
                    <option key={item.value} value={item.value}>
                      {t(item.labelKey)}
                    </option>
                  ))}
                </select>
                <select
                  aria-label={t("spaces.statusLabel")}
                  value={status}
                  onChange={(event) => setStatus(event.target.value as SpaceStatus)}
                  className="h-10 rounded-md border border-border bg-card px-2 text-sm"
                >
                  {STATUSES.map((item) => (
                    <option key={item.value} value={item.value}>
                      {t(item.labelKey)}
                    </option>
                  ))}
                </select>
              </div>
              {kind === "project" ? (
                <div className="flex flex-wrap gap-2">
                  <label htmlFor="new-space-outcome" className="sr-only">
                    {t("spaces.outcomeLabel")}
                  </label>
                  <Input
                    id="new-space-outcome"
                    value={outcome}
                    onChange={(event) => setOutcome(event.target.value)}
                    placeholder={t("spaces.outcomePlaceholder")}
                    className="min-w-[12rem] flex-1"
                  />
                  <label htmlFor="new-space-due" className="sr-only">
                    {t("spaces.dueDateLabel")}
                  </label>
                  <Input
                    id="new-space-due"
                    type="date"
                    value={dueDate}
                    onChange={(event) => setDueDate(event.target.value)}
                    className="w-40"
                  />
                </div>
              ) : null}
              <Button
                type="submit"
                disabled={createMutation.isPending || !name.trim()}
                className="w-fit"
              >
                {t("spaces.create")}
              </Button>
            </form>
          </>
        ) : null}
      </CardContent>
    </Card>
  );
}

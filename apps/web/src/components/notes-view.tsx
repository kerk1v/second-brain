"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { DocumentsPanel } from "@/components/documents-panel";
import { SpacesPanel } from "@/components/spaces-panel";
import { Button } from "@/components/ui/button";
import { apiFetch } from "@/lib/api-client";
import { workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/messages/en";
import type { SpaceKind, SpaceStatus, SmartListItem, Workspace } from "@/lib/types";

type SmartListId = "all" | "projects" | "areas" | "resources" | "distilled" | "archive";

interface SmartListFilter {
  archived: "exclude" | "include" | "only";
  hasSummary: boolean | null;
  spaceKind: SpaceKind | null;
  spaceStatus: SpaceStatus | null;
  labelKey: MessageKey;
}

const SMART_FILTERS: Record<SmartListId, SmartListFilter> = {
  all: {
    archived: "exclude",
    hasSummary: null,
    spaceKind: null,
    spaceStatus: null,
    labelKey: "notes.filterActive",
  },
  projects: {
    archived: "exclude",
    hasSummary: null,
    spaceKind: "project",
    spaceStatus: "active",
    labelKey: "spaces.kindProject",
  },
  areas: {
    archived: "exclude",
    hasSummary: null,
    spaceKind: "area",
    spaceStatus: null,
    labelKey: "spaces.kindArea",
  },
  resources: {
    archived: "exclude",
    hasSummary: null,
    spaceKind: "resource",
    spaceStatus: null,
    labelKey: "spaces.kindResource",
  },
  distilled: {
    archived: "exclude",
    hasSummary: true,
    spaceKind: null,
    spaceStatus: null,
    labelKey: "notes.filterDistilled",
  },
  archive: {
    archived: "only",
    hasSummary: null,
    spaceKind: null,
    spaceStatus: null,
    labelKey: "notes.filterArchived",
  },
};

const SMART_LIST_ORDER: Array<SmartListId | "inbox"> = [
  "all",
  "projects",
  "areas",
  "resources",
  "distilled",
  "archive",
];

export function NotesView({
  userId,
  workspace,
}: {
  userId: string;
  workspace: Workspace;
}) {
  const { t } = useI18n();
  const [spaceId, setSpaceId] = useState<string | null>(null);
  const [smartList, setSmartList] = useState<SmartListId>("all");
  const filter = SMART_FILTERS[smartList];

  const smartListsQuery = useQuery({
    queryKey: ["smart-lists", userId, workspace.id],
    queryFn: () =>
      apiFetch<{ items: SmartListItem[] }>(
        `${workspaceEndpoint(workspace.id)}/smart-lists`,
      ),
  });
  const counts = new Map(
    (smartListsQuery.data?.items ?? []).map((item) => [item.id, item.count]),
  );

  return (
    <div className="flex flex-col gap-6">
      <SpacesPanel
        userId={userId}
        workspace={workspace}
        selectedSpaceId={spaceId}
        onSelectSpace={setSpaceId}
      />
      <div
        role="group"
        aria-label={t("notes.smartLists")}
        className="flex flex-wrap items-center gap-2"
      >
        {SMART_LIST_ORDER.map((id) => {
          if (id === "inbox") return null;
          const item = SMART_FILTERS[id];
          const count = counts.get(id);
          return (
            <Button
              key={id}
              size="sm"
              variant={smartList === id ? "default" : "outline"}
              aria-pressed={smartList === id}
              onClick={() => setSmartList(id)}
            >
              {t(item.labelKey)}
              {typeof count === "number" ? (
                <span className="ml-1 text-xs opacity-70">{count}</span>
              ) : null}
            </Button>
          );
        })}
      </div>
      <DocumentsPanel
        userId={userId}
        workspace={workspace}
        spaceId={spaceId}
        archived={filter.archived}
        hasSummary={filter.hasSummary}
        spaceKind={filter.spaceKind}
        spaceStatus={filter.spaceStatus}
      />
    </div>
  );
}

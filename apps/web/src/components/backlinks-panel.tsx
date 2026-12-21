"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Help } from "@/components/help";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch } from "@/lib/api-client";
import { documentEndpoint, queryKeys, workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { DocumentSummary, Space, Workspace } from "@/lib/types";

interface BacklinksPanelProps {
  userId: string;
  workspace: Workspace;
  documentId: string;
}

export function BacklinksPanel({
  userId,
  workspace,
  documentId,
}: BacklinksPanelProps) {
  const { t } = useI18n();
  const backlinksQuery = useQuery({
    queryKey: queryKeys.backlinks(userId, workspace.id, documentId),
    queryFn: () =>
      apiFetch<{ items: DocumentSummary[] }>(
        `${documentEndpoint(workspace.id, documentId)}/backlinks`,
      ),
  });
  const spacesQuery = useQuery({
    queryKey: queryKeys.spaces(userId, workspace.id),
    queryFn: () => apiFetch<Space[]>(`${workspaceEndpoint(workspace.id)}/spaces`),
  });
  const spaces = Array.isArray(spacesQuery.data) ? spacesQuery.data : [];
  const spaceNames = new Map(spaces.map((space) => [space.id, space.name]));

  function spaceLabel(item: DocumentSummary): string | null {
    if (!item.space_id) return t("noteLink.inbox");
    return spaceNames.get(item.space_id) ?? null;
  }

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2">
            {t("editor.backlinks")}
            <Help helpKey="help.editorBacklinks" />
          </CardTitle>
          <Link
            href={`/app/${workspace.id}/graph?document_id=${encodeURIComponent(documentId)}`}
            className="text-sm text-muted-foreground underline-offset-4 hover:underline"
          >
            {t("graph.openInGraph")}
          </Link>
        </div>
      </CardHeader>
      <CardContent>
        {backlinksQuery.isLoading ? (
          <p role="status" className="text-sm text-muted-foreground">
            {t("common.loading")}
          </p>
        ) : null}
        {backlinksQuery.data && backlinksQuery.data.items.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("editor.noBacklinks")}</p>
        ) : null}
        <ul className="flex flex-col divide-y divide-border">
          {(backlinksQuery.data?.items ?? []).map((item) => {
            const label = spaceLabel(item);
            return (
              <li key={item.id} className="flex items-center justify-between gap-2">
                <Link
                  href={`/app/${workspace.id}/doc/${item.id}`}
                  className="min-w-0 flex-1 rounded-sm px-2 py-2 text-sm hover:bg-muted"
                >
                  {item.title.trim() || t("docs.untitled")}
                </Link>
                {label ? (
                  <span className="shrink-0 text-xs text-muted-foreground">{label}</span>
                ) : null}
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}

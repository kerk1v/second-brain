"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch } from "@/lib/api-client";
import { documentEndpoint, queryKeys } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { DocumentSummary, Workspace } from "@/lib/types";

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

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between gap-2">
          <CardTitle>{t("editor.backlinks")}</CardTitle>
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
          {(backlinksQuery.data?.items ?? []).map((item) => (
            <li key={item.id}>
              <Link
                href={`/app/${workspace.id}/doc/${item.id}`}
                className="block rounded-sm px-2 py-2 text-sm hover:bg-muted"
              >
                {item.title.trim() || t("docs.untitled")}
              </Link>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

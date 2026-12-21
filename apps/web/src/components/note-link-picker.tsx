"use client";

import { useQuery } from "@tanstack/react-query";
import { useState, type KeyboardEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiFetch } from "@/lib/api-client";
import { workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { DocumentListResponse, DocumentSummary, Space } from "@/lib/types";

interface NoteLinkPickerProps {
  workspaceId: string;
  excludeDocumentId?: string;
  onSelect: (document: DocumentSummary) => void;
  onClose: () => void;
}

export function NoteLinkPicker({
  workspaceId,
  excludeDocumentId,
  onSelect,
  onClose,
}: NoteLinkPickerProps) {
  const { t } = useI18n();
  const [query, setQuery] = useState("");
  const [spaceFilter, setSpaceFilter] = useState("");

  const spacesQuery = useQuery({
    queryKey: ["note-link-spaces", workspaceId],
    queryFn: () =>
      apiFetch<Space[]>(`${workspaceEndpoint(workspaceId)}/spaces`),
  });

  const documentsQuery = useQuery({
    queryKey: ["note-link-picker", workspaceId, query, spaceFilter],
    queryFn: () => {
      const params = new URLSearchParams({ limit: "20" });
      if (query.trim()) params.set("q", query.trim());
      if (spaceFilter) params.set("space_id", spaceFilter);
      return apiFetch<DocumentListResponse>(
        `/v1/workspaces/${encodeURIComponent(workspaceId)}/documents?${params.toString()}`,
      );
    },
  });

  const items = (documentsQuery.data?.items ?? []).filter(
    (doc) => doc.id !== excludeDocumentId,
  );
  const spaces = Array.isArray(spacesQuery.data) ? spacesQuery.data : [];
  const spaceNames = new Map(spaces.map((space) => [space.id, space.name]));

  function spaceLabel(doc: DocumentSummary): string | null {
    if (!doc.space_id) return t("noteLink.inbox");
    return spaceNames.get(doc.space_id) ?? null;
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
    }
  }

  return (
    <div
      role="dialog"
      aria-label={t("noteLink.title")}
      onKeyDown={onKeyDown}
      className="flex flex-col gap-2 rounded-md border border-border bg-popover p-3 text-popover-foreground shadow-md"
    >
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">{t("noteLink.title")}</h3>
        <Button type="button" variant="ghost" size="sm" onClick={onClose}>
          {t("noteLink.close")}
        </Button>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Input
          autoFocus
          aria-label={t("noteLink.search")}
          placeholder={t("noteLink.search")}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className="min-w-[10rem] flex-1"
        />
        <label className="flex items-center gap-2 text-sm">
          <span>{t("noteLink.spaceFilter")}</span>
          <select
            value={spaceFilter}
            onChange={(event) => setSpaceFilter(event.target.value)}
            className="h-9 rounded-md border border-border bg-card px-2 text-sm"
          >
            <option value="">{t("noteLink.allSpaces")}</option>
            {spaces.map((space) => (
              <option key={space.id} value={space.id}>
                {space.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      {documentsQuery.isLoading ? (
        <p role="status" className="text-sm text-muted-foreground">
          {t("noteLink.loading")}
        </p>
      ) : null}
      {documentsQuery.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {t("noteLink.failed")}
        </p>
      ) : null}
      {documentsQuery.data && items.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("noteLink.empty")}</p>
      ) : null}
      <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto" role="listbox" aria-label={t("noteLink.title")}>
        {items.map((doc) => {
          const label = spaceLabel(doc);
          return (
            <li
              key={doc.id}
              role="option"
              aria-selected={false}
              className="flex items-center justify-between gap-2"
            >
              <button
                type="button"
                onClick={() => onSelect(doc)}
                className="min-w-0 flex-1 rounded-sm px-2 py-1.5 text-left text-sm hover:bg-muted focus-visible:bg-muted"
              >
                {doc.title.trim() || t("docs.untitled")}
              </button>
              {label ? (
                <span className="shrink-0 text-xs text-muted-foreground">{label}</span>
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

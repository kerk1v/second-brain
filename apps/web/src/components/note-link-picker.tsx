"use client";

import { useQuery } from "@tanstack/react-query";
import { useState, type KeyboardEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiFetch } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { DocumentListResponse, DocumentSummary } from "@/lib/types";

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

  const documentsQuery = useQuery({
    queryKey: ["note-link-picker", workspaceId, query],
    queryFn: () => {
      const params = new URLSearchParams({ limit: "20" });
      if (query.trim()) params.set("q", query.trim());
      return apiFetch<DocumentListResponse>(
        `/v1/workspaces/${encodeURIComponent(workspaceId)}/documents?${params.toString()}`,
      );
    },
  });

  const items = (documentsQuery.data?.items ?? []).filter(
    (doc) => doc.id !== excludeDocumentId,
  );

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
      <Input
        autoFocus
        aria-label={t("noteLink.search")}
        placeholder={t("noteLink.search")}
        value={query}
        onChange={(event) => setQuery(event.target.value)}
      />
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
        {items.map((doc) => (
          <li key={doc.id} role="option" aria-selected={false}>
            <button
              type="button"
              onClick={() => onSelect(doc)}
              className="w-full rounded-sm px-2 py-1.5 text-left text-sm hover:bg-muted focus-visible:bg-muted"
            >
              {doc.title.trim() || t("docs.untitled")}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

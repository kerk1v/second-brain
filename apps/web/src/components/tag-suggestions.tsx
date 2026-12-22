"use client";

import { useMutation } from "@tanstack/react-query";
import { Tag } from "lucide-react";
import { useState } from "react";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
import { ApiError, apiFetch } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { TagSuggestion, TagSuggestionsResponse } from "@/lib/types";

interface TagSuggestionsProps {
  workspaceId: string;
  documentId: string;
  existingTags: string[];
  onAccept: (name: string) => void;
}

export function TagSuggestions({
  workspaceId,
  documentId,
  existingTags,
  onAccept,
}: TagSuggestionsProps) {
  const { t } = useI18n();
  const [suggestions, setSuggestions] = useState<TagSuggestion[] | null>(null);
  const [degraded, setDegraded] = useState(false);

  const mutation = useMutation({
    mutationFn: () =>
      apiFetch<TagSuggestionsResponse>(
        `/v1/workspaces/${encodeURIComponent(workspaceId)}/documents/${encodeURIComponent(documentId)}/tag-suggestions`,
      ),
    onSuccess: (data) => {
      setSuggestions(data.items);
      setDegraded(Boolean(data.degraded));
    },
  });

  const existing = new Set(
    existingTags.map((name) => name.trim().toLowerCase()).filter(Boolean),
  );
  const visible = (suggestions ?? []).filter(
    (item) => !existing.has(item.name.trim().toLowerCase()),
  );

  const errorMessage = mutation.isError
    ? mutation.error instanceof ApiError && mutation.error.problem.detail
      ? mutation.error.problem.detail
      : t("editor.tagSuggestionsFailed")
    : null;

  function accept(item: TagSuggestion) {
    onAccept(item.name);
    setSuggestions((current) => (current ?? []).filter((entry) => entry.id !== item.id));
  }

  function dismiss(id: string) {
    setSuggestions((current) => (current ?? []).filter((entry) => entry.id !== id));
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-1">
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => mutation.mutate()}
          disabled={mutation.isPending}
        >
          <Tag aria-hidden="true" className="h-3.5 w-3.5" />
          {mutation.isPending ? t("editor.suggestingTags") : t("editor.suggestTags")}
        </Button>
        <Help helpKey="help.tagSuggestions" />
      </div>
      {errorMessage ? (
        <p role="alert" className="text-xs text-destructive">
          {errorMessage}
        </p>
      ) : null}
      {degraded ? (
        <p role="status" className="text-xs text-muted-foreground">
          {t("editor.tagSuggestionsUnavailable")}
        </p>
      ) : null}
      {!degraded && suggestions !== null && visible.length === 0 ? (
        <p role="status" className="text-xs text-muted-foreground">
          {t("editor.noTagSuggestions")}
        </p>
      ) : null}
      {visible.length > 0 ? (
        <div role="group" aria-label={t("editor.tagSuggestions")} className="flex flex-col gap-1">
          <span className="text-xs text-muted-foreground">{t("editor.tagSuggestions")}</span>
          <ul className="flex flex-wrap gap-2">
            {visible.map((item) => (
              <li
                key={item.id}
                className="inline-flex items-center rounded-full border border-border bg-card text-xs"
              >
                <button
                  type="button"
                  aria-label={t("editor.tagSuggestionAdd", { name: item.name })}
                  onClick={() => accept(item)}
                  className="inline-flex items-center gap-1 rounded-l-full px-2 py-1 hover:bg-muted focus-visible:bg-muted"
                >
                  <span aria-hidden="true">+</span>
                  {item.name}
                </button>
                <button
                  type="button"
                  aria-label={t("editor.tagSuggestionDismiss", { name: item.name })}
                  onClick={() => dismiss(item.id)}
                  className="rounded-r-full px-1.5 py-1 text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:bg-muted"
                >
                  <span aria-hidden="true">×</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

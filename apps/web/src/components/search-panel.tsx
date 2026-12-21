"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiError, apiFetch } from "@/lib/api-client";
import { queryKeys, workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { SearchResponse, Space, Tag, Workspace } from "@/lib/types";

interface SearchPanelProps {
  userId: string;
  workspace: Workspace;
}

export function SearchPanel({ userId, workspace }: SearchPanelProps) {
  const { t } = useI18n();
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");
  const [tag, setTag] = useState("");
  const [spaceId, setSpaceId] = useState("");

  const tagsQuery = useQuery({
    queryKey: queryKeys.tags(userId, workspace.id),
    queryFn: () => apiFetch<Tag[]>(`${workspaceEndpoint(workspace.id)}/tags`),
  });
  const spacesQuery = useQuery({
    queryKey: queryKeys.spaces(userId, workspace.id),
    queryFn: () => apiFetch<Space[]>(`${workspaceEndpoint(workspace.id)}/spaces`),
  });

  const params = new URLSearchParams();
  if (submitted) {
    params.set("q", submitted);
    if (tag) params.set("tag", tag);
    if (spaceId) params.set("space_id", spaceId);
  }
  const paramsString = params.toString();
  const searchQuery = useQuery({
    queryKey: queryKeys.search(userId, workspace.id, paramsString),
    queryFn: () =>
      apiFetch<SearchResponse>(
        `${workspaceEndpoint(workspace.id)}/search?${paramsString}`,
      ),
    enabled: submitted.length > 0,
  });

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setSubmitted(query.trim());
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center gap-2">
        <h1 className="text-2xl font-semibold">{t("search.title")}</h1>
        <Help helpKey="help.search" />
      </div>
      <Card>
        <CardContent>
          <form onSubmit={onSubmit} className="flex flex-col gap-3">
            <div className="flex flex-wrap gap-2">
              <label htmlFor="search-query" className="sr-only">
                {t("search.placeholder")}
              </label>
              <Input
                id="search-query"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder={t("search.placeholder")}
                className="min-w-[12rem] flex-1"
              />
              <Button type="submit">{t("search.submit")}</Button>
            </div>
            <div className="flex flex-wrap gap-4">
              <label className="flex items-center gap-2 text-sm">
                <span>{t("search.tagFilter")}</span>
                <select
                  value={tag}
                  onChange={(event) => setTag(event.target.value)}
                  className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                >
                  <option value="">{t("search.all")}</option>
                  {(tagsQuery.data ?? []).map((item) => (
                    <option key={item.id} value={item.name}>
                      {item.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex items-center gap-2 text-sm">
                <span>{t("search.spaceFilter")}</span>
                <select
                  value={spaceId}
                  onChange={(event) => setSpaceId(event.target.value)}
                  className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                >
                  <option value="">{t("search.all")}</option>
                  {(spacesQuery.data ?? []).map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </form>
        </CardContent>
      </Card>

      {searchQuery.isLoading ? (
        <p role="status" className="text-sm text-muted-foreground">
          {t("search.loading")}
        </p>
      ) : null}
      {searchQuery.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {searchQuery.error instanceof ApiError
            ? searchQuery.error.problem.detail
            : t("search.failed")}
        </p>
      ) : null}
      {searchQuery.data ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-muted-foreground">
            {t("search.results", { total: searchQuery.data.total })}
            {" · "}
            {searchQuery.data.mode === "hybrid"
              ? t("search.modeHybrid")
              : t("search.modeKeyword")}
            {searchQuery.data.reranked ? ` · ${t("search.reranked")}` : ""}
          </p>
          {searchQuery.data.degraded ? (
            <p role="status" className="text-xs text-muted-foreground">
              {t("search.degraded", {
                reason: searchQuery.data.degraded_reason ?? "unavailable",
              })}
            </p>
          ) : null}
          {searchQuery.data.items.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("search.noResults")}</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {searchQuery.data.items.map((item) => (
                <li key={item.id}>
                  <Link
                    href={`/app/${workspace.id}/doc/${item.id}`}
                    className="block rounded-lg border border-border bg-card p-4 hover:bg-muted focus-visible:bg-muted"
                  >
                    <span className="font-medium">
                      {item.title.trim() || t("docs.untitled")}
                    </span>
                    {item.snippet ? (
                      <p className="mt-1 whitespace-pre-line text-sm text-muted-foreground">
                        {item.snippet}
                      </p>
                    ) : null}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}
    </div>
  );
}

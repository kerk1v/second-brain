"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { Help } from "@/components/help";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiFetch } from "@/lib/api-client";
import { queryKeys } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { MeResponse, Workspace } from "@/lib/types";

const NEW_TARGET = "__new__";

interface DataPanelProps {
  userId: string;
  workspace: Workspace;
}

interface ImportResult {
  workspace_id: string;
  workspace_name: string;
  created_workspace: boolean;
  notes_imported: number;
  attachments_imported: number;
  spaces_created: number;
}

interface ProblemLike {
  detail?: string;
}

export function DataPanel({ userId, workspace }: DataPanelProps) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const canWrite = workspace.role !== "viewer";
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [target, setTarget] = useState(canWrite ? workspace.id : NEW_TARGET);
  const [newWorkspaceName, setNewWorkspaceName] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const meQuery = useQuery({
    queryKey: [...queryKeys.me(), userId],
    queryFn: () => apiFetch<MeResponse>("/v1/me"),
  });
  const writableWorkspaces: Workspace[] = [];
  const seen = new Set<string>();
  for (const item of [workspace, ...(meQuery.data?.workspaces ?? [])]) {
    if (item.role === "viewer" || seen.has(item.id)) continue;
    seen.add(item.id);
    writableWorkspaces.push(item);
  }

  function resetFileInput() {
    setFile(null);
    if (inputRef.current) inputRef.current.value = "";
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setPending(true);
    setMessage(null);
    setError(null);
    const params = new URLSearchParams();
    if (target === NEW_TARGET) {
      const name = newWorkspaceName.trim();
      if (name) params.set("name", name);
    } else {
      params.set("workspace_id", target);
    }
    const query = params.toString();
    try {
      const response = await fetch(
        `/api/backend/v1/import/zip${query ? `?${query}` : ""}`,
        {
          method: "POST",
          headers: { "content-type": "application/zip" },
          body: file,
          cache: "no-store",
        },
      );
      let payload: ImportResult | ProblemLike | null = null;
      try {
        payload = (await response.json()) as ImportResult | ProblemLike;
      } catch {
        payload = null;
      }
      if (!response.ok) {
        const detail =
          payload && "detail" in payload && typeof payload.detail === "string"
            ? payload.detail
            : undefined;
        setError(detail || t("data.importFailed"));
        return;
      }
      const result = payload as ImportResult;
      setMessage(
        t("data.importSuccess", {
          notes: result.notes_imported,
          attachments: result.attachments_imported,
          workspace: result.workspace_name,
        }),
      );
      setNewWorkspaceName("");
      resetFileInput();
      await queryClient.invalidateQueries();
    } catch {
      setError(t("data.importFailed"));
    } finally {
      setPending(false);
    }
  }

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    setFile(event.target.files?.[0] ?? null);
  }

  return (
    <Card id="data">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("data.title")}
          <Help helpKey="help.dataExportImport" />
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <p className="text-sm text-muted-foreground">{t("data.intro")}</p>
        <div className="flex flex-wrap items-center gap-2">
          <a
            href="/api/backend/v1/me/export.zip"
            download
            className={cn(buttonVariants({ variant: "outline", size: "sm" }))}
          >
            {t("data.exportAll")}
          </a>
          {canWrite ? (
            <a
              href={`/api/backend/v1/workspaces/${encodeURIComponent(workspace.id)}/export.zip`}
              download
              className={cn(buttonVariants({ variant: "outline", size: "sm" }))}
            >
              {t("data.exportWorkspace")}
            </a>
          ) : null}
          <span className="text-xs text-muted-foreground">{t("data.exportHint")}</span>
        </div>
        <form onSubmit={(event) => void onSubmit(event)} className="flex flex-col gap-3">
          <h3 className="text-sm font-medium">{t("data.importTitle")}</h3>
          <div className="flex flex-wrap items-end gap-3">
            <label className="flex min-w-[12rem] flex-col gap-1 text-sm">
              <span>{t("data.importTarget")}</span>
              <select
                aria-label={t("data.importTarget")}
                value={target}
                onChange={(event) => setTarget(event.target.value)}
                disabled={pending}
                className="h-9 rounded-md border border-border bg-card px-2 text-sm"
              >
                {writableWorkspaces.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
                <option value={NEW_TARGET}>{t("data.targetNew")}</option>
              </select>
            </label>
            {target === NEW_TARGET ? (
              <label className="flex min-w-[12rem] flex-col gap-1 text-sm">
                <span>{t("data.newWorkspaceName")}</span>
                <Input
                  value={newWorkspaceName}
                  maxLength={80}
                  placeholder={t("data.newWorkspaceNamePlaceholder")}
                  onChange={(event) => setNewWorkspaceName(event.target.value)}
                  disabled={pending}
                />
              </label>
            ) : null}
            <label className="flex min-w-[12rem] flex-col gap-1 text-sm">
              <span>{t("data.chooseFile")}</span>
              <input
                ref={inputRef}
                type="file"
                accept=".zip,application/zip"
                aria-label={t("data.chooseFile")}
                onChange={onFileChange}
                disabled={pending}
                className="text-sm"
              />
            </label>
            <Button type="submit" disabled={!file || pending}>
              {pending ? t("data.importing") : t("data.import")}
            </Button>
          </div>
        </form>
        {message ? (
          <p role="status" className="text-sm text-muted-foreground">
            {message}
          </p>
        ) : null}
        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}

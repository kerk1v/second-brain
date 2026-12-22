"use client";
import { Help } from "@/components/help";

import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, apiFetch } from "@/lib/api-client";
import { workspaceEndpoint } from "@/lib/documents";
import {
  enqueueCapture,
  flushQueue,
  readQueue,
  subscribeQueue,
  type QueuedCapture,
} from "@/lib/offline-queue";
import { useI18n } from "@/lib/i18n";
import type { DocumentDetail, Space } from "@/lib/types";

interface QuickCaptureProps {
  workspaceId: string;
  userId: string;
  variant?: "button" | "panel";
  initialText?: string;
  autoFocus?: boolean;
  onCaptured?: (doc: DocumentDetail) => void;
  onQueued?: () => void;
}

export function QuickCapture({
  workspaceId,
  userId,
  variant = "button",
  initialText = "",
  autoFocus = false,
  onCaptured,
  onQueued,
}: QuickCaptureProps) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(variant === "panel");
  const [text, setText] = useState(initialText);
  const [sourceUrl, setSourceUrl] = useState("");
  const [spaceId, setSpaceId] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [queuedMessage, setQueuedMessage] = useState(false);
  const [queue, setQueue] = useState<QueuedCapture[]>([]);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const spacesQuery = useQuery({
    queryKey: ["capture-spaces", workspaceId],
    queryFn: () => apiFetch<Space[]>(`${workspaceEndpoint(workspaceId)}/spaces`),
    enabled: open && variant === "button" && typeof navigator === "undefined"
      ? true
      : open && variant === "button" && navigator.onLine !== false,
  });
  const spaces = Array.isArray(spacesQuery.data) ? spacesQuery.data : [];

  const refreshQueue = useCallback(() => {
    setQueue(readQueue().filter((item) => item.workspaceId === workspaceId));
  }, [workspaceId]);

  useEffect(() => {
    // Initial read from localStorage (external store) after mount.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    refreshQueue();
    return subscribeQueue(refreshQueue);
  }, [refreshQueue]);

  const flush = useCallback(async () => {
    if (typeof navigator !== "undefined" && navigator.onLine === false) return;
    const result = await flushQueue(workspaceId, userId, async (item) => {
      await apiFetch<DocumentDetail>(
        `/v1/workspaces/${workspaceId}/capture`,
        {
          method: "POST",
          body: JSON.stringify({
            text: item.text,
            title: item.title,
            tag_names: item.tagNames ?? [],
            source_url: item.sourceUrl || undefined,
            space_id: item.spaceId || undefined,
          }),
        },
      );
    });
    if (result.flushed > 0) {
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspaceId],
      });
      await queryClient.invalidateQueries({
        queryKey: ["now", userId, workspaceId],
      });
    }
  }, [queryClient, userId, workspaceId]);

  useEffect(() => {
    const onOnline = () => {
      void flush();
    };
    window.addEventListener("online", onOnline);
    if (queue.length > 0 && (typeof navigator === "undefined" || navigator.onLine !== false)) {
      void flush();
    }
    return () => window.removeEventListener("online", onOnline);
  }, [flush, queue.length]);

  useEffect(() => {
    if (open && variant === "button") {
      textareaRef.current?.focus();
    } else if (variant === "panel" && autoFocus) {
      textareaRef.current?.focus();
    }
  }, [open, variant, autoFocus]);

  useEffect(() => {
    if (variant !== "button") return;
    const onKey = (event: KeyboardEvent) => {
      if (event.altKey && event.key.toLowerCase() === "c") {
        event.preventDefault();
        setOpen(true);
      }
      if (event.key === "Escape") {
        setOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [variant]);

  async function submit() {
    const value = text.trim();
    const cleanUrl = sourceUrl.trim();
    if (!value && !cleanUrl) {
      setError(t("capture.empty"));
      return;
    }
    setError(null);
    setPending(true);
    try {
      if (typeof navigator !== "undefined" && navigator.onLine === false) {
        throw new TypeError("offline");
      }
      const doc = await apiFetch<DocumentDetail>(
        `/v1/workspaces/${workspaceId}/capture`,
        {
          method: "POST",
          body: JSON.stringify({
            text: value,
            source_url: cleanUrl || undefined,
            space_id: spaceId || undefined,
          }),
        },
      );
      setText("");
      setSourceUrl("");
      setSpaceId("");
      setQueuedMessage(false);
      if (variant === "button") setOpen(false);
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspaceId],
      });
      await queryClient.invalidateQueries({
        queryKey: ["now", userId, workspaceId],
      });
      onCaptured?.(doc);
    } catch (err) {
      if (
        err instanceof TypeError ||
        (typeof navigator !== "undefined" && navigator.onLine === false)
      ) {
        enqueueCapture({
          workspaceId,
          userId,
          text: value,
          sourceUrl: cleanUrl || undefined,
          spaceId: spaceId || null,
        });
        setText("");
        setSourceUrl("");
        setSpaceId("");
        setQueuedMessage(true);
        onQueued?.();
      } else {
        setError(
          err instanceof ApiError ? err.problem.detail : t("capture.failed"),
        );
      }
    } finally {
      setPending(false);
    }
  }

  const queuedCount = queue.length;

  const form = (
    <div className="flex flex-col gap-3">
      <div className="flex justify-end">
        <Help helpKey="help.capture" />
      </div>
      <Textarea
        ref={textareaRef}
        aria-label={t("capture.title")}
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder={t("capture.placeholder")}
        rows={variant === "panel" ? 3 : 5}
      />
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor="capture-source-url" className="sr-only">
          {t("capture.sourceUrlLabel")}
        </label>
        <input
          id="capture-source-url"
          type="url"
          value={sourceUrl}
          onChange={(event) => setSourceUrl(event.target.value)}
          placeholder={t("capture.sourceUrlPlaceholder")}
          aria-label={t("capture.sourceUrlLabel")}
          className="h-9 min-w-[12rem] flex-1 rounded-md border border-border bg-card px-2 text-sm"
        />
        <select
          aria-label={t("editor.spaceLabel")}
          value={spaceId}
          onChange={(event) => setSpaceId(event.target.value)}
          className="h-9 rounded-md border border-border bg-card px-2 text-sm"
        >
          <option value="">{t("editor.inboxOption")}</option>
          {spaces.map((space) => (
            <option key={space.id} value={space.id}>
              {space.name}
            </option>
          ))}
        </select>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
      {queuedMessage ? (
        <p role="status" className="text-sm text-muted-foreground">
          {t("capture.queued")}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => void submit()} disabled={pending}>
          {pending ? t("capture.saving") : t("capture.save")}
        </Button>
        {variant === "button" ? (
          <Button variant="outline" onClick={() => setOpen(false)}>
            {t("capture.close")}
          </Button>
        ) : null}
        {queuedCount > 0 ? (
          <span role="status" className="text-xs text-muted-foreground">
            {t("offline.queued", { count: queuedCount })}
          </span>
        ) : null}
      </div>
    </div>
  );

  if (variant === "panel") {
    return form;
  }

  return (
    <>
      <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
        <Plus aria-hidden="true" className="h-4 w-4" />
        {t("capture.open")}
      </Button>
      {open ? (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/30 p-4 pt-24"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setOpen(false);
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label={t("capture.title")}
            className="w-full max-w-lg rounded-lg border border-border bg-card p-4 shadow-lg"
          >
            <h2 className="mb-3 text-lg font-semibold">{t("capture.title")}</h2>
            {form}
          </div>
        </div>
      ) : null}
    </>
  );
}

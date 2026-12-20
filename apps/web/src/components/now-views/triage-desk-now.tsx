"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Clock, Focus, GripVertical, Inbox, Plus } from "lucide-react";
import { QuickCapture } from "@/components/quick-capture";
import { Button } from "@/components/ui/button";
import { apiFetch } from "@/lib/api-client";
import { documentsEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import {
  formatUpdated,
  spaceColor,
  useCreateNote,
  type NowModel,
} from "@/components/now-views/shared";
import type { DocumentListResponse, DocumentSummary } from "@/lib/types";

interface DeskCardProps {
  doc: DocumentSummary;
  workspaceId: string;
  actionLabel?: string;
  actionAriaLabel?: string;
  onAction?: () => void;
  actionDisabled?: boolean;
}

function DeskCard({
  doc,
  workspaceId,
  actionLabel,
  actionAriaLabel,
  onAction,
  actionDisabled,
}: DeskCardProps) {
  const { t, locale } = useI18n();
  const title = doc.title.trim() || t("docs.untitled");
  const href = `/app/${workspaceId}/doc/${doc.id}`;
  return (
    <li className="rounded-xl border border-border bg-card p-3 shadow-sm">
      <div className="flex items-start gap-2">
        <GripVertical
          aria-hidden="true"
          className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground/50"
        />
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-2 text-sm font-semibold">
            <span
              aria-hidden="true"
              className="h-2 w-2 shrink-0 rounded-full"
              style={{ backgroundColor: spaceColor(doc.space_id) }}
            />
            <Link href={href} className="truncate hover:underline">
              {title}
            </Link>
          </p>
          <p className="mt-1 flex items-center gap-1 text-[11px] text-muted-foreground">
            <Clock aria-hidden="true" className="h-3 w-3" />
            {formatUpdated(doc.updated_at, locale)}
          </p>
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
            <Link href={href} className="text-[11px] font-medium text-primary">
              {t("now.openNote")}
            </Link>
            {actionLabel && onAction ? (
              <Button
                variant="outline"
                size="sm"
                aria-label={actionAriaLabel ?? actionLabel}
                onClick={onAction}
                disabled={actionDisabled}
              >
                {actionLabel}
              </Button>
            ) : null}
          </div>
        </div>
      </div>
    </li>
  );
}

export function TriageDeskNow({ model }: { model: NowModel }) {
  const { t } = useI18n();
  const { createNote, creating, createError } = useCreateNote(
    model.userId,
    model.workspace,
  );

  const inboxQuery = useQuery({
    queryKey: ["documents", model.userId, model.workspace.id, "scope=inbox"],
    queryFn: () =>
      apiFetch<DocumentListResponse>(
        `${documentsEndpoint(model.workspace.id)}?scope=inbox&limit=100`,
      ),
    retry: false,
  });

  const doing = model.pinned.slice(0, 3);
  const inboxItems = (inboxQuery.data?.items ?? []).filter(
    (doc) => !model.pinnedIds.has(doc.id),
  );
  const later = model.recent
    .filter((doc) => !model.pinnedIds.has(doc.id) && !doc.inbox)
    .slice(0, 8);
  const limitReached = doing.length >= 3;

  function moveToDoing(doc: DocumentSummary) {
    model.togglePin(doc.id, false);
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-primary">
            {t("now.triageEyebrow")}
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">
            {t("now.triageTitle")}
          </h1>
          <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
            {t("now.triageSubtitle")}
          </p>
        </div>
        {model.canWrite ? (
          <Button onClick={createNote} disabled={creating}>
            <Plus aria-hidden="true" className="h-4 w-4" />
            {creating ? t("docs.creating") : t("docs.newNote")}
          </Button>
        ) : null}
      </div>

      {model.pinError ? (
        <p role="alert" className="text-sm text-destructive">
          {model.pinError}
        </p>
      ) : null}
      {createError ? (
        <p role="alert" className="text-sm text-destructive">
          {createError}
        </p>
      ) : null}
      {model.loading ? (
        <p role="status" className="text-sm text-muted-foreground">
          {t("common.loading")}
        </p>
      ) : null}
      {model.error ? (
        <p role="alert" className="text-sm text-destructive">
          {t("docs.loadFailed")}
        </p>
      ) : null}

      {model.canWrite ? (
        <section
          aria-label={t("capture.title")}
          className="rounded-2xl border border-border bg-card p-3 shadow-sm"
        >
          <div className="flex items-start gap-2">
            <Inbox
              aria-hidden="true"
              className="mt-2.5 h-4 w-4 shrink-0 text-muted-foreground"
            />
            <div className="min-w-0 flex-1">
              <QuickCapture
                workspaceId={model.workspace.id}
                userId={model.userId}
                variant="panel"
              />
            </div>
          </div>
        </section>
      ) : null}

      {!model.loading && !model.error ? (
        <div className="grid gap-4 md:grid-cols-3">
          <section
            aria-labelledby="desk-inbox-heading"
            className="flex flex-col gap-3 rounded-2xl border border-border bg-card/70 p-3"
          >
            <header className="flex items-center justify-between gap-2 px-1 pt-1">
              <h2
                id="desk-inbox-heading"
                className="flex items-center gap-2 text-sm font-semibold"
              >
                <Inbox aria-hidden="true" className="h-4 w-4 text-muted-foreground" />
                {t("nav.inbox")}
              </h2>
              <span className="rounded-full bg-card px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                {t("now.itemsCount", { count: inboxItems.length })}
              </span>
            </header>
            <p className="px-1 text-xs text-muted-foreground">
              {t("now.inboxColumnHint")}
            </p>
            {inboxQuery.isError ? (
              <p role="alert" className="px-1 text-sm text-destructive">
                {t("docs.loadFailed")}
              </p>
            ) : inboxItems.length === 0 ? (
              <p className="px-1 text-sm text-muted-foreground">{t("inbox.empty")}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {inboxItems.map((doc) => {
                  const title = doc.title.trim() || t("docs.untitled");
                  return (
                    <DeskCard
                      key={doc.id}
                      doc={doc}
                      workspaceId={model.workspace.id}
                      actionLabel={t("now.moveToDoing")}
                      actionAriaLabel={t("now.moveToDoingNamed", { title })}
                      onAction={() => moveToDoing(doc)}
                      actionDisabled={!model.canWrite || limitReached || model.pinPending}
                    />
                  );
                })}
              </ul>
            )}
          </section>

          <section
            aria-labelledby="desk-doing-heading"
            className="flex flex-col gap-3 rounded-2xl border border-primary/30 bg-accent/60 p-3"
          >
            <header className="flex items-center justify-between gap-2 px-1 pt-1">
              <h2
                id="desk-doing-heading"
                className="flex items-center gap-2 text-sm font-semibold"
              >
                <Focus aria-hidden="true" className="h-4 w-4 text-primary" />
                {t("now.doingNow")}
              </h2>
              <span className="rounded-full bg-card px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                {t("now.ofThree", { count: doing.length })}
              </span>
            </header>
            <p className="px-1 text-xs text-muted-foreground">{t("now.doingHint")}</p>
            {doing.length === 0 ? (
              <p className="px-1 text-sm text-muted-foreground">{t("now.doingEmpty")}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {doing.map((doc) => (
                  <DeskCard
                    key={doc.id}
                    doc={doc}
                    workspaceId={model.workspace.id}
                    actionLabel={model.canWrite ? t("now.unpin") : undefined}
                    actionAriaLabel={
                      model.canWrite
                        ? `${t("now.unpin")}: ${doc.title.trim() || t("docs.untitled")}`
                        : undefined
                    }
                    onAction={
                      model.canWrite
                        ? () => model.togglePin(doc.id, true)
                        : undefined
                    }
                    actionDisabled={model.pinPending}
                  />
                ))}
              </ul>
            )}
            {doing.length > 0 && doing.length < 3 ? (
              <p className="flex items-center justify-center gap-2 rounded-xl border border-dashed border-primary/40 bg-card/50 px-3 py-4 text-center text-xs font-medium text-muted-foreground">
                <Plus aria-hidden="true" className="h-3.5 w-3.5" />
                {t("now.addAnother")}
              </p>
            ) : null}
          </section>

          <section
            aria-labelledby="desk-later-heading"
            className="flex flex-col gap-3 rounded-2xl border border-border bg-muted/60 p-3"
          >
            <header className="flex items-center justify-between gap-2 px-1 pt-1">
              <h2
                id="desk-later-heading"
                className="flex items-center gap-2 text-sm font-semibold"
              >
                <Clock aria-hidden="true" className="h-4 w-4 text-muted-foreground" />
                {t("now.later")}
              </h2>
              <span className="rounded-full bg-card px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                {t("now.notesCount", { count: later.length })}
              </span>
            </header>
            <p className="px-1 text-xs text-muted-foreground">{t("now.laterHint")}</p>
            {later.length === 0 ? (
              <p className="px-1 text-sm text-muted-foreground">{t("now.laterEmpty")}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {later.map((doc) => {
                  const title = doc.title.trim() || t("docs.untitled");
                  return (
                    <DeskCard
                      key={doc.id}
                      doc={doc}
                      workspaceId={model.workspace.id}
                      actionLabel={t("now.moveToDoing")}
                      actionAriaLabel={t("now.moveToDoingNamed", { title })}
                      onAction={() => moveToDoing(doc)}
                      actionDisabled={!model.canWrite || limitReached || model.pinPending}
                    />
                  );
                })}
              </ul>
            )}
          </section>
        </div>
      ) : null}
    </div>
  );
}

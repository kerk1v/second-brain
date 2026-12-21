"use client";

import Link from "next/link";
import { Help } from "@/components/help";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Clock,
  FileText,
  Focus,
  Network,
  Pin,
  PinOff,
  Plus,
  Search,
  Settings,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { useFocusToggle } from "@/components/workspace-shell";
import { apiFetch } from "@/lib/api-client";
import { documentEndpoint, queryKeys } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import {
  formatUpdated,
  spaceColor,
  useCreateNote,
  useTodayReminders,
  type NowModel,
} from "@/components/now-views/shared";
import type { DocumentDetail } from "@/lib/types";

function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="rounded-md border border-input bg-background px-1.5 py-0.5 font-mono text-[10px] font-medium text-muted-foreground">
      {children}
    </kbd>
  );
}

export function CommandDeckNow({ model }: { model: NowModel }) {
  const { t, locale } = useI18n();
  const toggleFocus = useFocusToggle();
  const { reminders } = useTodayReminders(model.userId, model.workspace.id);
  const { createNote, creating, createError } = useCreateNote(
    model.userId,
    model.workspace,
  );
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const pinned = model.pinned.slice(0, 3);
  const selected =
    pinned.find((doc) => doc.id === selectedId) ??
    model.recent.find((doc) => doc.id === selectedId) ??
    pinned[0] ??
    model.recent[0] ??
    null;
  const selectedDocId = selected?.id ?? null;

  const detailQuery = useQuery({
    queryKey: queryKeys.document(
      model.userId,
      model.workspace.id,
      selectedDocId ?? "none",
    ),
    queryFn: () =>
      apiFetch<DocumentDetail>(
        documentEndpoint(model.workspace.id, selectedDocId as string),
      ),
    enabled: Boolean(selectedDocId),
    retry: false,
  });

  const paragraphs = (detailQuery.data?.plaintext ?? "")
    .split(/\n+/)
    .map((line) => line.trim())
    .filter(Boolean)
    .slice(0, 6);

  return (
    <div className="flex flex-col gap-4">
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

      {!model.loading && !model.error ? (
        <div className="grid min-h-[560px] gap-4 lg:grid-cols-[240px_minmax(0,1fr)] xl:grid-cols-[240px_minmax(0,1fr)_230px]">
          <section
            aria-labelledby="deck-notes-heading"
            className="rounded-xl border border-border bg-card p-2"
          >
            <div className="flex items-center justify-between gap-2 px-2 pb-2 pt-2">
              <h2
                id="deck-notes-heading"
                className="flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground"
              >
                {t("now.pinned")}
                <Help helpKey="help.pinLimit" />
              </h2>
              {model.canWrite ? (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={createNote}
                  disabled={creating}
                >
                  <Plus aria-hidden="true" className="h-3.5 w-3.5" />
                  {creating ? t("docs.creating") : t("docs.newNote")}
                </Button>
              ) : null}
            </div>
            {pinned.length === 0 ? (
              <p className="px-2 py-2 text-sm text-muted-foreground">
                {t("now.noPinned")}
              </p>
            ) : (
              <ul className="flex flex-col gap-1">
                {pinned.map((doc) => {
                  const title = doc.title.trim() || t("docs.untitled");
                  const active = selectedDocId === doc.id;
                  return (
                    <li key={doc.id}>
                      <button
                        type="button"
                        aria-pressed={active}
                        onClick={() => setSelectedId(doc.id)}
                        className={
                          active
                            ? "w-full rounded-xl border border-primary/30 bg-accent px-3 py-2 text-left text-primary"
                            : "w-full rounded-xl px-3 py-2 text-left hover:bg-muted"
                        }
                      >
                        <span className="flex items-center gap-2">
                          <span
                            aria-hidden="true"
                            className="h-2 w-2 rounded-full"
                            style={{ backgroundColor: spaceColor(doc.space_id) }}
                          />
                          <span className="truncate text-sm font-semibold">{title}</span>
                        </span>
                        <span className="mt-0.5 block truncate text-xs text-muted-foreground">
                          {formatUpdated(doc.updated_at, locale)}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}

            <h2 className="px-2 pb-1 pt-4 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              {t("now.recent")}
            </h2>
            {model.recent.length === 0 ? (
              <p className="px-2 py-2 text-sm text-muted-foreground">{t("now.noRecent")}</p>
            ) : (
              <ul className="flex flex-col gap-0.5">
                {model.recent.slice(0, 8).map((doc) => {
                  const title = doc.title.trim() || t("docs.untitled");
                  const isPinned = model.pinnedIds.has(doc.id);
                  const active = selectedDocId === doc.id;
                  return (
                    <li key={doc.id} className="flex items-center gap-1">
                      <button
                        type="button"
                        aria-pressed={active}
                        onClick={() => setSelectedId(doc.id)}
                        className={
                          active
                            ? "flex min-w-0 flex-1 items-center gap-2 rounded-lg bg-accent px-2 py-1.5 text-left text-sm text-primary"
                            : "flex min-w-0 flex-1 items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm text-muted-foreground hover:bg-muted"
                        }
                      >
                        <FileText aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                        <span className="truncate">{title}</span>
                      </button>
                      {model.canWrite ? (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={isPinned ? t("now.unpin") : t("now.pin")}
                          aria-pressed={isPinned}
                          onClick={() => model.togglePin(doc.id, isPinned)}
                          disabled={model.pinPending}
                        >
                          {isPinned ? (
                            <PinOff aria-hidden="true" className="h-4 w-4" />
                          ) : (
                            <Pin aria-hidden="true" className="h-4 w-4" />
                          )}
                        </Button>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          <section
            aria-labelledby="deck-preview-heading"
            className="min-w-0 rounded-xl border border-border bg-card"
          >
            <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-2">
              <h2
                id="deck-preview-heading"
                className="text-xs font-semibold uppercase tracking-wide text-muted-foreground"
              >
                {t("now.preview")}
              </h2>
              {selected ? (
                <span className="text-xs text-muted-foreground">
                  {formatUpdated(selected.updated_at, locale)}
                </span>
              ) : null}
            </div>
            <div className="px-4 py-5 sm:px-6">
              {!selected ? (
                <p className="text-sm text-muted-foreground">{t("now.previewEmpty")}</p>
              ) : (
                <>
                  <h3 className="text-2xl font-semibold tracking-tight">
                    {selected.title.trim() || t("docs.untitled")}
                  </h3>
                  <div className="mt-4 flex flex-col gap-2 text-[15px] leading-relaxed text-muted-foreground">
                    {detailQuery.isLoading ? (
                      <p>{t("now.previewLoading")}</p>
                    ) : detailQuery.isError ? (
                      <p>{t("now.previewFailed")}</p>
                    ) : paragraphs.length > 0 ? (
                      paragraphs.map((line, index) => (
                        <p key={index} className={index === 0 ? "font-medium text-foreground" : undefined}>
                          {line}
                        </p>
                      ))
                    ) : (
                      <p>{t("now.previewEmpty")}</p>
                    )}
                  </div>
                  <div className="mt-6 flex flex-wrap items-center gap-2 border-t border-border pt-4">
                    <Link
                      href={`/app/${model.workspace.id}/doc/${selected.id}`}
                      className="rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-primary"
                    >
                      {t("now.openNote")}
                    </Link>
                    {model.canWrite ? (
                      <Button
                        variant="outline"
                        size="sm"
                        aria-label={
                          model.pinnedIds.has(selected.id)
                            ? t("now.unpin")
                            : t("now.pin")
                        }
                        aria-pressed={model.pinnedIds.has(selected.id)}
                        onClick={() =>
                          model.togglePin(
                            selected.id,
                            model.pinnedIds.has(selected.id),
                          )
                        }
                        disabled={model.pinPending}
                      >
                        {model.pinnedIds.has(selected.id) ? (
                          <PinOff aria-hidden="true" className="h-4 w-4" />
                        ) : (
                          <Pin aria-hidden="true" className="h-4 w-4" />
                        )}
                        {model.pinnedIds.has(selected.id)
                          ? t("now.unpin")
                          : t("now.pin")}
                      </Button>
                    ) : null}
                  </div>
                </>
              )}
            </div>
          </section>

          <aside aria-label={t("now.commandPalette")} className="hidden flex-col gap-4 xl:flex">
            <section className="rounded-xl border border-border bg-card p-3">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                {t("now.commandPalette")}
              </h2>
              <ul className="mt-2 flex flex-col gap-1 text-sm">
                <li>
                  <Link
                    href={`/app/${model.workspace.id}/search`}
                    className="flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                  >
                    <span className="inline-flex items-center gap-2">
                      <Search aria-hidden="true" className="h-4 w-4" />
                      {t("nav.search")}
                    </span>
                    <Kbd>/</Kbd>
                  </Link>
                </li>
                <li>
                  <Link
                    href={`/app/${model.workspace.id}/graph`}
                    className="flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                  >
                    <span className="inline-flex items-center gap-2">
                      <Network aria-hidden="true" className="h-4 w-4" />
                      {t("nav.graph")}
                    </span>
                    <Kbd>G</Kbd>
                  </Link>
                </li>
                <li>
                  <button
                    type="button"
                    onClick={toggleFocus}
                    className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-muted-foreground hover:bg-muted hover:text-foreground"
                  >
                    <span className="inline-flex items-center gap-2">
                      <Focus aria-hidden="true" className="h-4 w-4" />
                      {t("editor.focusMode")}
                    </span>
                    <Kbd>F</Kbd>
                  </button>
                </li>
                <li>
                  <Link
                    href={`/app/${model.workspace.id}/inbox`}
                    className="flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                  >
                    <span className="inline-flex items-center gap-2">
                      <FileText aria-hidden="true" className="h-4 w-4" />
                      {t("nav.inbox")}
                    </span>
                  </Link>
                </li>
                <li>
                  <Link
                    href={`/app/${model.workspace.id}/settings`}
                    className="flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                  >
                    <span className="inline-flex items-center gap-2">
                      <Settings aria-hidden="true" className="h-4 w-4" />
                      {t("nav.settings")}
                    </span>
                  </Link>
                </li>
              </ul>
            </section>

            <section className="rounded-xl border border-border bg-card p-3">
              <h2 className="flex items-center gap-1.5 text-sm font-semibold">
                <Clock aria-hidden="true" className="h-4 w-4 text-muted-foreground" />
                {t("now.today")}
              </h2>
              {reminders.length === 0 ? (
                <p className="mt-1 text-xs text-muted-foreground">{t("now.todayEmpty")}</p>
              ) : (
                <ul className="mt-2 flex flex-col gap-1.5 text-xs text-muted-foreground">
                  {reminders.map((item) => (
                    <li key={item.id} className="flex items-start gap-1.5">
                      <Clock aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      <span>
                        {item.time} {item.message}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </aside>
        </div>
      ) : null}
    </div>
  );
}

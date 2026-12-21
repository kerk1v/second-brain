"use client";

import Link from "next/link";
import { Clock, FileText, Focus, Pin, PinOff } from "lucide-react";
import { Help } from "@/components/help";
import { QuickCapture } from "@/components/quick-capture";
import { Button } from "@/components/ui/button";
import { useFocusToggle } from "@/components/workspace-shell";
import { useI18n } from "@/lib/i18n";
import {
  formatToday,
  formatUpdated,
  greetingKey,
  spaceColor,
  spaceDot,
  useSpaces,
  useTodayReminders,
  type NowModel,
} from "@/components/now-views/shared";

export function QuietRailNow({ model }: { model: NowModel }) {
  const { t, locale } = useI18n();
  const toggleFocus = useFocusToggle();
  const { reminders } = useTodayReminders(model.userId, model.workspace.id);
  const spaces = useSpaces(model.userId, model.workspace.id);
  const greeting = [t(greetingKey()), model.userName].filter(Boolean).join(", ");

  return (
    <div className="flex flex-col gap-6">
      {model.pinError ? (
        <p role="alert" className="text-sm text-destructive">
          {model.pinError}
        </p>
      ) : null}

      <div>
        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
          {formatToday(locale)}
        </p>
        <h1 className="mt-1 text-2xl font-semibold">{greeting}</h1>
      </div>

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
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_270px]">
          <div className="flex min-w-0 flex-col gap-6">
            <section
              aria-labelledby="quiet-now-heading"
              className="rounded-2xl border border-primary/20 bg-gradient-to-br from-accent to-card p-5 sm:p-6"
            >
              <p className="text-xs font-semibold uppercase tracking-wide text-primary">
                {t("now.rightNow")}
              </p>
              <h2
                id="quiet-now-heading"
                className="mt-1 flex items-center gap-2 text-xl font-semibold"
              >
                {t("now.rightNowHeading")}
                <Help helpKey="help.pinLimit" />
              </h2>
              {model.pinned.length === 0 ? (
                <p className="mt-4 text-sm text-muted-foreground">{t("now.noPinned")}</p>
              ) : (
                <ul className="mt-4 grid gap-3 md:grid-cols-2">
                  {model.pinned.slice(0, 3).map((doc) => {
                    const title = doc.title.trim() || t("docs.untitled");
                    const isPinned = model.pinnedIds.has(doc.id);
                    return (
                      <li
                        key={doc.id}
                        className="flex flex-col rounded-xl border border-border bg-card p-4 shadow-sm"
                      >
                        <div className="flex items-center gap-2">
                          <span
                            aria-hidden="true"
                            className="h-2 w-2 rounded-full"
                            style={{ backgroundColor: spaceColor(doc.space_id) }}
                          />
                          <span className="text-xs text-muted-foreground">
                            {t("now.pinned")}
                          </span>
                          <span className="ml-auto text-[11px] text-muted-foreground">
                            {formatUpdated(doc.updated_at, locale)}
                          </span>
                        </div>
                        <h3 className="mt-2 text-base font-semibold">
                          <Link
                            href={`/app/${model.workspace.id}/doc/${doc.id}`}
                            className="hover:underline"
                          >
                            {title}
                          </Link>
                        </h3>
                        <div className="mt-3 flex flex-wrap items-center gap-2">
                          <Link
                            href={`/app/${model.workspace.id}/doc/${doc.id}`}
                            className="inline-flex items-center gap-1 rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-primary"
                          >
                            {t("now.continueWriting")}
                            <span aria-hidden="true">→</span>
                          </Link>
                          {model.canWrite ? (
                            <Button
                              variant="ghost"
                              size="icon"
                              aria-label={t("now.unpin")}
                              aria-pressed={isPinned}
                              onClick={() => model.togglePin(doc.id, isPinned)}
                              disabled={model.pinPending}
                            >
                              <PinOff aria-hidden="true" className="h-4 w-4" />
                            </Button>
                          ) : null}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>

            {model.canWrite ? (
              <section
                aria-labelledby="quiet-capture-heading"
                className="rounded-2xl border border-border bg-card p-5"
              >
                <h2 id="quiet-capture-heading" className="text-sm font-semibold">
                  {t("now.whatsOnYourMind")}
                </h2>
                <div className="mt-2">
                  <QuickCapture
                    workspaceId={model.workspace.id}
                    userId={model.userId}
                    variant="panel"
                  />
                </div>
              </section>
            ) : null}

            <section
              aria-labelledby="quiet-recent-heading"
              className="rounded-2xl border border-border bg-card"
            >
              <div className="flex items-center justify-between px-5 pt-4">
                <h2 id="quiet-recent-heading" className="text-base font-semibold">
                  {t("now.pickUp")}
                </h2>
                <Link
                  href={`/app/${model.workspace.id}/notes`}
                  className="text-xs font-medium text-primary"
                >
                  {t("docs.allNotes")}
                </Link>
              </div>
              {model.recent.length === 0 ? (
                <p className="px-5 py-4 text-sm text-muted-foreground">
                  {t("now.noRecent")}
                </p>
              ) : (
                <ul className="mt-2 divide-y divide-border px-2 pb-2">
                  {model.recent.slice(0, 8).map((doc) => {
                    const title = doc.title.trim() || t("docs.untitled");
                    const isPinned = model.pinnedIds.has(doc.id);
                    return (
                      <li
                        key={doc.id}
                        className="flex items-center gap-3 rounded-lg px-3 py-2.5 hover:bg-muted"
                      >
                        <span
                          aria-hidden="true"
                          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-muted text-primary"
                        >
                          <FileText className="h-4 w-4" />
                        </span>
                        <Link
                          href={`/app/${model.workspace.id}/doc/${doc.id}`}
                          className="min-w-0 flex-1"
                        >
                          <p className="truncate text-sm font-medium">{title}</p>
                          <p className="truncate text-xs text-muted-foreground">
                            {formatUpdated(doc.updated_at, locale)}
                          </p>
                        </Link>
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
          </div>

          <aside aria-label={t("now.dailyRail")} className="flex flex-col gap-4">
            <section className="rounded-2xl border border-border bg-card p-4">
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <Clock aria-hidden="true" className="h-4 w-4 text-muted-foreground" />
                {t("now.today")}
              </h2>
              {reminders.length === 0 ? (
                <p className="mt-2 text-sm text-muted-foreground">{t("now.todayEmpty")}</p>
              ) : (
                <ul className="mt-3 flex flex-col gap-2">
                  {reminders.map((item) => (
                    <li key={item.id} className="flex items-start gap-2 text-sm">
                      <span
                        aria-hidden="true"
                        className="mt-0.5 flex h-4 w-4 items-center justify-center rounded border border-input bg-card"
                      />
                      <span className="flex-1">
                        {item.message}
                        <span className="block text-xs text-muted-foreground">
                          {item.time}
                        </span>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="mt-3 text-xs text-muted-foreground">{t("now.remindersQuiet")}</p>
            </section>

            <section className="rounded-2xl border border-border bg-card p-4">
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <Focus aria-hidden="true" className="h-4 w-4 text-primary" />
                {t("now.focus")}
              </h2>
              <p className="mt-1 text-xs text-muted-foreground">{t("now.focusHint")}</p>
              <Button variant="outline" size="sm" className="mt-3" onClick={toggleFocus}>
                {t("editor.focusMode")}
              </Button>
            </section>

            <section className="rounded-2xl border border-border bg-card p-4">
              <h2 className="text-sm font-semibold">{t("now.spaces")}</h2>
              {spaces.length === 0 ? (
                <p className="mt-2 text-sm text-muted-foreground">{t("now.spacesEmpty")}</p>
              ) : (
                <ul className="mt-2 flex flex-col gap-1.5">
                  {spaces.map((space, index) => (
                    <li
                      key={space.id}
                      className="flex items-center gap-2 text-sm text-muted-foreground"
                    >
                      <span
                        aria-hidden="true"
                        className="h-2.5 w-2.5 rounded-full"
                        style={{ backgroundColor: spaceDot(index) }}
                      />
                      {space.name}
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

"use client";

import Link from "next/link";
import { ArrowRight, Pin, PinOff } from "lucide-react";
import { Help } from "@/components/help";
import { QuickCapture } from "@/components/quick-capture";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/lib/i18n";
import { formatUpdated, spaceColor, type NowModel } from "@/components/now-views/shared";

export function SpotlightNow({ model }: { model: NowModel }) {
  const { t, locale } = useI18n();
  const hero = model.pinned[0] ?? model.recent[0] ?? null;
  const otherPinned = model.pinned.filter((doc) => doc.id !== hero?.id).slice(0, 2);
  const otherRecent = model.recent.filter((doc) => doc.id !== hero?.id).slice(0, 3);
  const heroTitle = hero ? hero.title.trim() || t("docs.untitled") : "";

  return (
    <div className="flex flex-col gap-8">
      {model.pinError ? (
        <p role="alert" className="text-sm text-destructive">
          {model.pinError}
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
        <>
          <section
            aria-labelledby="spotlight-heading"
            className="relative overflow-hidden rounded-[28px] border border-border bg-gradient-to-br from-card via-card to-accent/50 p-6 shadow-sm sm:p-9"
          >
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">
              {t("now.oneThing")}
            </p>
            <h2 id="spotlight-heading" className="mt-3 text-sm font-medium text-muted-foreground">
              {t("now.pickUp")}
            </h2>
            {hero ? (
              <>
                <h3 className="mt-1 text-3xl font-semibold tracking-tight sm:text-4xl">
                  {heroTitle}
                </h3>
                <p className="mt-2 text-sm text-muted-foreground">
                  {t("docs.updated", {
                    when: formatUpdated(hero.updated_at, locale),
                  })}
                </p>
                <div className="mt-6 flex flex-wrap items-center gap-3">
                  <Link
                    href={`/app/${model.workspace.id}/doc/${hero.id}`}
                    className="inline-flex items-center gap-2 rounded-full bg-foreground px-5 py-3 text-sm font-semibold text-background"
                  >
                    {t("now.resumeWriting")}
                    <ArrowRight aria-hidden="true" className="h-4 w-4" />
                  </Link>
                  <Link
                    href={`/app/${model.workspace.id}/notes`}
                    className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-4 py-3 text-sm font-medium"
                  >
                    {t("now.switchNote")}
                  </Link>
                </div>
                <div className="mt-6 flex flex-wrap gap-2">
                  {otherPinned.map((note) => (
                    <Link
                      key={note.id}
                      href={`/app/${model.workspace.id}/doc/${note.id}`}
                      className="inline-flex items-center gap-2 rounded-full border border-border bg-card/80 px-3 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted"
                    >
                      <Pin aria-hidden="true" className="h-3 w-3" />
                      {note.title.trim() || t("docs.untitled")}
                    </Link>
                  ))}
                  <span className="inline-flex items-center gap-1">
                    <span className="inline-flex items-center rounded-full border border-dashed border-border px-3 py-1.5 text-xs text-muted-foreground">
                      {t("now.maxThreePinned")}
                    </span>
                    <Help helpKey="help.pinLimit" />
                  </span>
                </div>
              </>
            ) : (
              <p className="mt-3 text-base text-muted-foreground">{t("now.heroEmpty")}</p>
            )}
          </section>

          {model.canWrite ? (
            <section
              aria-labelledby="spotlight-capture"
              className="rounded-3xl border border-border bg-card p-5 shadow-sm sm:p-6"
            >
              <h2 id="spotlight-capture" className="text-lg font-semibold">
                {t("now.captureThought")}
              </h2>
              <p className="text-sm text-muted-foreground">{t("now.captureSubtitle")}</p>
              <div className="mt-4">
                <QuickCapture
                  workspaceId={model.workspace.id}
                  userId={model.userId}
                  variant="panel"
                />
              </div>
            </section>
          ) : null}

          <section aria-labelledby="spotlight-recent">
            <div className="flex items-end justify-between gap-2">
              <h2 id="spotlight-recent" className="text-lg font-semibold">
                {t("now.recent")}
              </h2>
              <Link
                href={`/app/${model.workspace.id}/notes`}
                className="text-sm font-medium text-primary"
              >
                {t("docs.allNotes")}
              </Link>
            </div>
            {otherRecent.length === 0 ? (
              <p className="mt-3 text-sm text-muted-foreground">{t("now.noRecent")}</p>
            ) : (
              <ul className="mt-3 grid gap-3 sm:grid-cols-3">
                {otherRecent.map((doc) => {
                  const title = doc.title.trim() || t("docs.untitled");
                  const isPinned = model.pinnedIds.has(doc.id);
                  return (
                    <li
                      key={doc.id}
                      className="flex flex-col rounded-2xl border border-border bg-card p-4 shadow-sm"
                    >
                      <span className="flex items-center gap-2 text-xs text-muted-foreground">
                        <span
                          aria-hidden="true"
                          className="h-2 w-2 rounded-full"
                          style={{ backgroundColor: spaceColor(doc.space_id) }}
                        />
                        {formatUpdated(doc.updated_at, locale)}
                      </span>
                      <h3 className="mt-2 text-sm font-semibold">
                        <Link
                          href={`/app/${model.workspace.id}/doc/${doc.id}`}
                          className="hover:underline"
                        >
                          {title}
                        </Link>
                      </h3>
                      <div className="mt-3 flex items-center justify-between gap-2">
                        <Link
                          href={`/app/${model.workspace.id}/doc/${doc.id}`}
                          className="text-xs font-medium text-primary"
                        >
                          {t("now.openNote")}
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
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}

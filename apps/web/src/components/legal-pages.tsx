"use client";

import Link from "next/link";
import { CookieSettingsButton } from "@/components/cookie-consent";
import { LanguageSelect } from "@/components/language-select";
import { useI18n } from "@/lib/i18n";
import {
  interpolateLegal,
  LEGAL_INFO,
  LEGAL_SLUGS,
  type LegalSlug,
} from "@/lib/legal";
import { getLegalContent, getLegalDocument } from "@/lib/legal-content";

export function LegalFooter({ supportHref }: { supportHref?: string }) {
  const { t } = useI18n();
  return (
    <footer
      aria-label={t("legal.footerImprint")}
      className="mt-8 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-border pt-4 text-xs text-muted-foreground"
    >
      <Link href="/legal/imprint" className="underline-offset-4 hover:underline">
        {t("legal.footerImprint")}
      </Link>
      <Link href="/legal/terms" className="underline-offset-4 hover:underline">
        {t("legal.footerTerms")}
      </Link>
      <Link href="/legal/privacy" className="underline-offset-4 hover:underline">
        {t("legal.footerPrivacy")}
      </Link>
      <Link href="/legal/cookies" className="underline-offset-4 hover:underline">
        {t("legal.footerCookies")}
      </Link>
      <Link href="/legal/subprocessors" className="underline-offset-4 hover:underline">
        {t("legal.footerSubprocessors")}
      </Link>
      {supportHref ? (
        <Link href={supportHref} className="underline-offset-4 hover:underline">
          {t("nav.support")}
        </Link>
      ) : null}
      <a
        href={LEGAL_INFO.repositoryUrl}
        target="_blank"
        rel="noreferrer"
        className="underline-offset-4 hover:underline"
      >
        {t("legal.footerSource")}
      </a>
      <CookieSettingsButton />
    </footer>
  );
}

export function LegalIndex() {
  const { t, locale } = useI18n();
  const content = getLegalContent(locale);
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col gap-6 p-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/" className="text-sm font-semibold text-primary underline-offset-4 hover:underline">
          {t("legal.backHome")}
        </Link>
        <LanguageSelect />
      </header>
      <div>
        <h1 className="text-2xl font-semibold">{t("legal.indexTitle")}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("legal.indexSubtitle")}</p>
        <p className="mt-2 text-xs text-muted-foreground">
          {t("legal.effectiveDate", { date: LEGAL_INFO.updated })}
        </p>
      </div>
      <ul className="flex flex-col divide-y divide-border rounded-xl border border-border">
        {LEGAL_SLUGS.map((slug) => (
          <li key={slug} className="flex items-center justify-between gap-3 px-4 py-3 text-sm">
            <span className="font-medium">{content[slug].title}</span>
            <Link
              href={`/legal/${slug}`}
              className="font-medium text-primary underline-offset-4 hover:underline"
            >
              {t("legal.openDocument")}
            </Link>
          </li>
        ))}
      </ul>
      <LegalFooter />
    </main>
  );
}

export function LegalDocumentView({ slug }: { slug: LegalSlug }) {
  const { t, locale } = useI18n();
  const document = getLegalDocument(locale, slug);
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col gap-6 p-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/legal" className="text-sm font-semibold text-primary underline-offset-4 hover:underline">
          {t("legal.indexTitle")}
        </Link>
        <LanguageSelect />
      </header>
      <article itemScope itemType="https://schema.org/TermsOfService">
        <h1 className="text-2xl font-semibold">{document.title}</h1>
        <p className="mt-1 text-xs text-muted-foreground">
          {t("legal.effectiveDate", { date: LEGAL_INFO.updated })}
        </p>
        <div className="mt-4 flex flex-col gap-5 text-sm leading-relaxed">
          {document.sections.map((section) => (
            <section key={section.heading}>
              <h2 className="text-base font-semibold">{section.heading}</h2>
              {section.paragraphs?.map((paragraph) => (
                <p key={paragraph} className="mt-2 text-muted-foreground">
                  {interpolateLegal(paragraph)}
                </p>
              ))}
              {section.items ? (
                <ul className="mt-2 list-disc pl-5 text-muted-foreground">
                  {section.items.map((item) => (
                    <li key={item} className="mt-1">
                      {interpolateLegal(item)}
                    </li>
                  ))}
                </ul>
              ) : null}
            </section>
          ))}
        </div>
        <p className="mt-6 text-xs text-muted-foreground">
          {t("legal.contact", { email: LEGAL_INFO.contactEmail })}
        </p>
      </article>
      <LegalFooter />
    </main>
  );
}

"use client";

import Link from "next/link";
import { LanguageSelect } from "@/components/language-select";
import { I18nProvider, useI18n } from "@/lib/i18n";
import type { SharedDocument } from "@/lib/types";

function renderInline(node: Record<string, unknown>, key: string) {
  const kind = node.type;
  if (kind === "text") {
    let content: React.ReactNode = String(node.text ?? "");
    for (const mark of (node.marks as Array<{ type?: string }> | undefined) ?? []) {
      if (mark.type === "bold") content = <strong>{content}</strong>;
      else if (mark.type === "italic") content = <em>{content}</em>;
      else if (mark.type === "strike") content = <s>{content}</s>;
      else if (mark.type === "code") content = <code>{content}</code>;
      else if (mark.type === "highlight") content = <mark>{content}</mark>;
    }
    return <span key={key}>{content}</span>;
  }
  if (kind === "hardBreak") return <br key={key} />;
  if (kind === "wikiLink") {
    const attrs = (node.attrs as Record<string, unknown> | undefined) ?? {};
    return <span key={key}>[[{String(attrs.title ?? "Untitled")}]]</span>;
  }
  if (kind === "image") {
    const attrs = (node.attrs as Record<string, unknown> | undefined) ?? {};
    return <span key={key}>[{String(attrs.alt ?? attrs.title ?? "image")}]</span>;
  }
  return null;
}

function renderBlock(node: Record<string, unknown>, key: string): React.ReactNode {
  const kind = node.type;
  const children = (node.content as Array<Record<string, unknown>> | undefined) ?? [];
  const inline = () => children.map((child, index) => renderInline(child, `${key}-${index}`));
  if (kind === "paragraph") {
    const align = (node.attrs as { textAlign?: string } | undefined)?.textAlign;
    return (
      <p key={key} style={align ? { textAlign: align as "left" | "center" | "right" } : undefined}>
        {inline()}
      </p>
    );
  }
  if (kind === "heading") {
    const level = Number((node.attrs as { level?: number } | undefined)?.level ?? 1);
    const Tag = (level <= 1 ? "h1" : level === 2 ? "h2" : level === 3 ? "h3" : "h4") as "h1";
    return <Tag key={key}>{inline()}</Tag>;
  }
  if (kind === "blockquote") {
    return <blockquote key={key}>{children.map((child, index) => renderBlock(child, `${key}-${index}`))}</blockquote>;
  }
  if (kind === "codeBlock") {
    return (
      <pre key={key}>
        <code>{children.map((child) => String(child.text ?? "")).join("")}</code>
      </pre>
    );
  }
  if (kind === "horizontalRule") return <hr key={key} />;
  if (kind === "bulletList" || kind === "orderedList" || kind === "taskList") {
    const Tag = kind === "orderedList" ? "ol" : "ul";
    return (
      <Tag key={key}>
        {children.map((item, index) => (
          <li key={`${key}-${index}`}>
            {(((item.content as Array<Record<string, unknown>> | undefined) ?? []).map((child, childIndex) =>
              renderBlock(child, `${key}-${index}-${childIndex}`),
            ))}
          </li>
        ))}
      </Tag>
    );
  }
  if (kind === "listItem" || kind === "taskItem") {
    return <span key={key}>{children.map((child, index) => renderBlock(child, `${key}-${index}`))}</span>;
  }
  return null;
}

function SharedNoteContent({ document }: { document: SharedDocument | null }) {
  const { t } = useI18n();
  if (!document) {
    return (
      <main className="mx-auto flex max-w-2xl flex-col gap-4 p-6">
        <h1 className="text-2xl font-semibold">{t("share.notFoundTitle")}</h1>
        <p className="text-sm text-muted-foreground">{t("share.notFoundBody")}</p>
        <Link href="/" className="text-sm underline">
          {t("legal.backHome")}
        </Link>
      </main>
    );
  }
  const doc = document.content?.doc as unknown as { content?: Array<Record<string, unknown>> } | undefined;
  const blocks = doc?.content ?? [];
  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-4 p-6">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
        <span className="text-xs text-muted-foreground">{t("share.readOnly")}</span>
        <LanguageSelect />
      </header>
      <h1 className="text-3xl font-semibold">{document.title || t("docs.untitled")}</h1>
      {document.summary ? (
        <blockquote className="border-l-4 border-border pl-3 text-sm">
          <strong>{t("editor.summaryLabel")}:</strong> {document.summary}
        </blockquote>
      ) : null}
      {document.source_url ? (
        <p className="text-xs text-muted-foreground">
          {t("editor.sourceUrlLabel")}:{" "}
          <a className="underline" href={document.source_url} rel="noreferrer noopener" target="_blank">
            {document.source_url}
          </a>
        </p>
      ) : null}
      <article className="prose prose-sm flex flex-col gap-3">
        {blocks.map((block, index) => renderBlock(block, `block-${index}`))}
      </article>
    </main>
  );
}

export function SharedNoteView({ document }: { document: SharedDocument | null }) {
  return (
    <I18nProvider>
      <SharedNoteContent document={document} />
    </I18nProvider>
  );
}

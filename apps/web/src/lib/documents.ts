import type { DocumentContent, EditorDoc } from "@/lib/types";

export function emptyEditorDoc(): EditorDoc {
  return { type: "doc", content: [{ type: "paragraph" }] };
}

export function normalizeEditorDoc(doc: unknown): EditorDoc {
  if (doc && typeof doc === "object") {
    const candidate = doc as { type?: unknown; content?: unknown };
    if (candidate.type === "doc") {
      return {
        type: "doc",
        content: Array.isArray(candidate.content)
          ? (candidate.content as EditorDoc["content"])
          : [],
      };
    }
  }
  return emptyEditorDoc();
}

export function contentFromPlainText(text: string): DocumentContent {
  if (text.length === 0) {
    return { schema_version: 2, doc: emptyEditorDoc() };
  }
  return {
    schema_version: 2,
    doc: {
      type: "doc",
      content: text.split("\n").map((line) =>
        line
          ? { type: "paragraph", content: [{ type: "text", text: line }] }
          : { type: "paragraph" },
      ),
    },
  };
}

export const queryKeys = {
  me: () => ["me"] as const,
  documents: (userId: string, tenantId: string) =>
    ["documents", userId, tenantId] as const,
  document: (userId: string, tenantId: string, documentId: string) =>
    ["document", userId, tenantId, documentId] as const,
  versions: (userId: string, tenantId: string, documentId: string) =>
    ["versions", userId, tenantId, documentId] as const,
  backlinks: (userId: string, tenantId: string, documentId: string) =>
    ["backlinks", userId, tenantId, documentId] as const,
  attachments: (userId: string, tenantId: string, documentId: string) =>
    ["attachments", userId, tenantId, documentId] as const,
  now: (userId: string, tenantId: string) =>
    ["now", userId, tenantId] as const,
  trash: (userId: string, tenantId: string) =>
    ["trash", userId, tenantId] as const,
  spaces: (userId: string, tenantId: string) =>
    ["spaces", userId, tenantId] as const,
  tags: (userId: string, tenantId: string) =>
    ["tags", userId, tenantId] as const,
  search: (userId: string, tenantId: string, params: string) =>
    ["search", userId, tenantId, params] as const,
  preferences: (userId: string, tenantId: string) =>
    ["preferences", userId, tenantId] as const,
  reminders: (userId: string, tenantId: string) =>
    ["reminders", userId, tenantId] as const,
  notifications: (userId: string, tenantId: string) =>
    ["notifications", userId, tenantId] as const,
  graph: (
    userId: string,
    tenantId: string,
    scope: string,
    documentId: string,
    depth: number,
  ) => ["graph", userId, tenantId, scope, documentId, depth] as const,
  aiProviders: (userId: string, tenantId: string) =>
    ["ai-providers", userId, tenantId] as const,
  aiCredentials: (userId: string, tenantId: string) =>
    ["ai-credentials", userId, tenantId] as const,
  aiSettings: (userId: string, tenantId: string) =>
    ["ai-settings", userId, tenantId] as const,
  aiUsage: (userId: string, tenantId: string, period: string) =>
    ["ai-usage", userId, tenantId, period] as const,
  aiThreads: (userId: string, tenantId: string) =>
    ["ai-threads", userId, tenantId] as const,
  aiThread: (userId: string, tenantId: string, threadId: string) =>
    ["ai-thread", userId, tenantId, threadId] as const,
};

export function workspaceEndpoint(tenantId: string): string {
  return `/v1/workspaces/${encodeURIComponent(tenantId)}`;
}

export function documentsEndpoint(tenantId: string): string {
  return `${workspaceEndpoint(tenantId)}/documents`;
}

export function documentEndpoint(tenantId: string, documentId: string): string {
  return `${documentsEndpoint(tenantId)}/${encodeURIComponent(documentId)}`;
}

export function titleForDocument(doc: { title: string; plaintext?: string }): string {
  const title = doc.title.trim();
  if (title) return title;
  const firstLine = (doc.plaintext ?? "")
    .split("\n")
    .find((line) => line.trim());
  return firstLine?.trim() || "Untitled note";
}

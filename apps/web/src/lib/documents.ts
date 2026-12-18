import type { DocumentContent, DocumentDetail } from "@/lib/types";

export function contentFromPlainText(text: string): DocumentContent {
  if (text.length === 0) {
    return { schema_version: 1, blocks: [] };
  }
  return {
    schema_version: 1,
    blocks: text.split("\n").map((line) => ({
      type: "paragraph",
      content: line ? [{ type: "text", text: line }] : [],
    })),
  };
}

export const queryKeys = {
  me: () => ["me"] as const,
  documents: (userId: string, tenantId: string) =>
    ["documents", userId, tenantId] as const,
  document: (userId: string, tenantId: string, documentId: string) =>
    ["document", userId, tenantId, documentId] as const,
};

export function documentsEndpoint(tenantId: string): string {
  return `/v1/workspaces/${encodeURIComponent(tenantId)}/documents`;
}

export function documentEndpoint(tenantId: string, documentId: string): string {
  return `${documentsEndpoint(tenantId)}/${encodeURIComponent(documentId)}`;
}

export function titleForDocument(doc: DocumentDetail): string {
  const title = doc.title.trim();
  if (title) return title;
  const firstLine = doc.plaintext.split("\n").find((line) => line.trim());
  return firstLine?.trim() || "Untitled note";
}

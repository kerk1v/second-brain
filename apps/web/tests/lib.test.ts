import { describe, expect, it } from "vitest";
import {
  contentFromPlainText,
  documentEndpoint,
  documentsEndpoint,
  emptyEditorDoc,
  normalizeEditorDoc,
  queryKeys,
  titleForDocument,
} from "@/lib/documents";
import type { DocumentDetail } from "@/lib/types";

describe("contentFromPlainText", () => {
  it("returns an empty v2 document for empty text", () => {
    expect(contentFromPlainText("")).toEqual({
      schema_version: 2,
      doc: { type: "doc", content: [{ type: "paragraph" }] },
    });
  });

  it("maps each line to a paragraph node", () => {
    expect(contentFromPlainText("First line\n\nThird line")).toEqual({
      schema_version: 2,
      doc: {
        type: "doc",
        content: [
          {
            type: "paragraph",
            content: [{ type: "text", text: "First line" }],
          },
          { type: "paragraph" },
          {
            type: "paragraph",
            content: [{ type: "text", text: "Third line" }],
          },
        ],
      },
    });
  });
});

describe("tenant-scoped query keys and endpoints", () => {
  const userA = "user-a";
  const userB = "user-b";
  const tenantA = "tenant-a";
  const tenantB = "tenant-b";

  it("includes user and tenant ids in every key", () => {
    expect(queryKeys.documents(userA, tenantA)).toEqual([
      "documents",
      userA,
      tenantA,
    ]);
    expect(queryKeys.documents(userB, tenantA)).not.toEqual(
      queryKeys.documents(userA, tenantA),
    );
    expect(queryKeys.documents(userA, tenantB)).not.toEqual(
      queryKeys.documents(userA, tenantA),
    );
    expect(queryKeys.document(userA, tenantA, "doc-1")).toEqual([
      "document",
      userA,
      tenantA,
      "doc-1",
    ]);
  });

  it("encodes ids in endpoint URLs", () => {
    expect(documentsEndpoint("a/b")).toBe("/v1/workspaces/a%2Fb/documents");
    expect(documentEndpoint("tenant", "doc id")).toBe(
      "/v1/workspaces/tenant/documents/doc%20id",
    );
  });
});

describe("titleForDocument", () => {
  const base: DocumentDetail = {
    id: "1",
    title: "",
    version: 1,
    content: {
      schema_version: 2,
      doc: { type: "doc", content: [{ type: "paragraph" }] },
    },
    plaintext: "\n  First thought\nSecond",
    created_by: "u",
    updated_by: "u",
    created_at: "2026-12-18T10:00:00Z",
    updated_at: "2026-12-18T10:00:00Z",
    content_hash: "hash",
    tags: [],
    space_id: null,
    inbox: true,
  };

  it("falls back to the first non-empty line, then Untitled note", () => {
    expect(titleForDocument(base)).toBe("First thought");
    expect(titleForDocument({ ...base, plaintext: "  \n" })).toBe(
      "Untitled note",
    );
    expect(titleForDocument({ ...base, title: "  Named  " })).toBe("Named");
  });
});

describe("editor doc helpers", () => {
  it("normalizes editor docs and falls back to an empty doc", () => {
    expect(normalizeEditorDoc({ type: "doc", content: [{ type: "paragraph" }] })).toEqual({
      type: "doc",
      content: [{ type: "paragraph" }],
    });
    expect(normalizeEditorDoc({ type: "doc" })).toEqual({ type: "doc", content: [] });
    expect(normalizeEditorDoc(null)).toEqual(emptyEditorDoc());
    expect(normalizeEditorDoc({ type: "paragraph" })).toEqual(emptyEditorDoc());
  });
});

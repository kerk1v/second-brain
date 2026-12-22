import jwt from "jsonwebtoken";
import { describe, expect, it, vi } from "vitest";
import * as Y from "yjs";
import {
  DOCUMENT_FRAGMENT,
  decodeStateBase64,
  emptyDoc,
  encodeStateBase64,
  loadDocFromApi,
  loadDocumentFromApi,
  parseRoomName,
  seedYDoc,
  signPayload,
  storeDocToApi,
  verifyRealtimeToken,
  yDocToDoc,
} from "../src/core";

const SECRET = "test-secret";
const TENANT = "01a28903-7b13-768f-80c7-2bb7903dc5e3";
const DOC = "01a28915-a8a2-7c66-a05c-2f7e49e22f19";

function token(overrides: Record<string, unknown> = {}) {
  return jwt.sign(
    {
      iss: "second-brain-api",
      aud: "second-brain-realtime",
      sub: "user-1",
      tenant_id: TENANT,
      document_id: DOC,
      room: `tenant:${TENANT}:doc:${DOC}`,
      readonly: false,
      name: "Rita",
      color: "#1d4ed8",
      ...overrides,
    },
    SECRET,
    { algorithm: "HS256", expiresIn: 900 },
  );
}

describe("parseRoomName", () => {
  it("parses tenant and document rooms and rejects malformed names", () => {
    expect(parseRoomName(`tenant:${TENANT}:doc:${DOC}`)).toEqual({
      tenantId: TENANT,
      documentId: DOC,
    });
    expect(parseRoomName("tenant:not-a-uuid:doc:" + DOC)).toBeNull();
    expect(parseRoomName(`doc:${DOC}`)).toBeNull();
    expect(parseRoomName(`tenant:${TENANT}:doc:${DOC}:extra`)).toBeNull();
  });
});

describe("verifyRealtimeToken", () => {
  it("accepts a valid token and rejects bad signature, audience, issuer and missing claims", () => {
    const claims = verifyRealtimeToken(token(), SECRET);
    expect(claims.tenant_id).toBe(TENANT);
    expect(claims.readonly).toBe(false);
    expect(() => verifyRealtimeToken(token(), "wrong-secret")).toThrow();
    expect(() => verifyRealtimeToken(token({ aud: "other" }), SECRET)).toThrow();
    expect(() => verifyRealtimeToken(token({ iss: "evil" }), SECRET)).toThrow();
    expect(() => verifyRealtimeToken(token({ readonly: "yes" }), SECRET)).toThrow();
    expect(() => verifyRealtimeToken(token({ room: "nope" }), SECRET)).toThrow();
    expect(() => verifyRealtimeToken(token({ name: "" }), SECRET)).toThrow();
  });

  it("rejects expired tokens", () => {
    const expired = jwt.sign(
      {
        iss: "second-brain-api",
        aud: "second-brain-realtime",
        sub: "u",
        tenant_id: TENANT,
        document_id: DOC,
        room: `tenant:${TENANT}:doc:${DOC}`,
        readonly: false,
        name: "x",
        color: "#000000",
        exp: Math.floor(Date.now() / 1000) - 10,
      },
      SECRET,
      { algorithm: "HS256" },
    );
    expect(() => verifyRealtimeToken(expired, SECRET)).toThrow();
  });
});

const SAMPLE_DOC = {
  type: "doc" as const,
  content: [
    {
      type: "heading",
      attrs: { level: 2, textAlign: "center" },
      content: [{ type: "text", text: "Hello live" }],
    },
    {
      type: "paragraph",
      attrs: { textAlign: "right" },
      content: [
        { type: "text", text: "bold ", marks: [{ type: "bold" }] },
        { type: "text", text: "Second" },
      ],
    },
    {
      type: "taskList",
      content: [
        {
          type: "taskItem",
          attrs: { checked: true },
          content: [{ type: "paragraph", content: [{ type: "text", text: "done" }] }],
        },
      ],
    },
    {
      type: "paragraph",
      content: [
        {
          type: "image",
          attrs: {
            src: null,
            attachmentId: "att-1",
            alt: "cap",
            title: "cap",
            widthPercent: 50,
            caption: "A caption",
          },
        },
      ],
    },
    {
      type: "paragraph",
      content: [
        { type: "text", text: "See " },
        { type: "wikiLink", attrs: { documentId: "doc-target", title: "Target" } },
        { type: "wikiLink", attrs: { documentId: null, title: "Future" } },
        {
          type: "fileAttachment",
          attrs: {
            attachmentId: "att-9",
            filename: "report.pdf",
            contentType: "application/pdf",
            sizeBytes: 2048,
          },
        },
      ],
    },
  ],
};

describe("ProseMirror Yjs conversion", () => {
  it("seeds a Y.Doc from a ProseMirror doc and converts back with marks and images", () => {
    const ydoc = new Y.Doc();
    seedYDoc(ydoc, SAMPLE_DOC);
    expect(ydoc.getXmlFragment(DOCUMENT_FRAGMENT).length).toBeGreaterThan(0);
    const roundtrip = yDocToDoc(ydoc);
    expect(roundtrip.type).toBe("doc");
    expect(roundtrip.content?.length).toBeGreaterThanOrEqual(4);
    const text = JSON.stringify(roundtrip);
    expect(text).toContain("Hello live");
    expect(text).toContain("Second");
    expect(text).toContain('"type":"bold"');
    expect(text).toContain('"textAlign":"center"');
    expect(text).toContain('"textAlign":"right"');
    expect(text).toContain('"type":"taskList"');
    expect(text).toContain('"checked":true');
    expect(text).toContain('"attachmentId":"att-1"');
    expect(text).toContain('"widthPercent":50');
    expect(text).toContain('"caption":"A caption"');
    expect(text).toContain('"type":"image"');
    expect(text).toContain('"type":"wikiLink"');
    expect(text).toContain('"documentId":"doc-target"');
    expect(text).toContain('"title":"Target"');
    expect(text).toContain('"title":"Future"');
    expect(text).toContain('"type":"fileAttachment"');
    expect(text).toContain('"attachmentId":"att-9"');
    expect(text).toContain('"filename":"report.pdf"');
    expect(text).toContain('"contentType":"application/pdf"');
    expect(text).toContain('"sizeBytes":2048');
  });

  it("does not overwrite an existing Y.Doc and returns an empty doc for an empty fragment", () => {
    const ydoc = new Y.Doc();
    expect(yDocToDoc(ydoc)).toEqual(emptyDoc());
    seedYDoc(ydoc, {
      type: "doc",
      content: [{ type: "paragraph", content: [{ type: "text", text: "First" }] }],
    });
    seedYDoc(ydoc, {
      type: "doc",
      content: [{ type: "paragraph", content: [{ type: "text", text: "Second" }] }],
    });
    expect(JSON.stringify(yDocToDoc(ydoc))).toContain("First");
    expect(JSON.stringify(yDocToDoc(ydoc))).not.toContain("Second");
  });
});

describe("Yjs state encoding", () => {
  it("encodes and decodes binary state round-trip and handles bad input", () => {
    const ydoc = new Y.Doc();
    seedYDoc(ydoc, {
      type: "doc",
      content: [{ type: "paragraph", content: [{ type: "text", text: "state" }] }],
    });
    const encoded = encodeStateBase64(ydoc);
    const decoded = decodeStateBase64(encoded);
    expect(decoded).toBeInstanceOf(Uint8Array);
    const clone = new Y.Doc();
    Y.applyUpdate(clone, decoded as Uint8Array);
    expect(JSON.stringify(yDocToDoc(clone))).toContain("state");
    expect(decodeStateBase64(null)).toBeNull();
    expect(decodeStateBase64(undefined)).toBeNull();
  });
});

describe("API callbacks", () => {
  it("loads a doc with the service token header and treats 404 as empty", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            doc: { type: "doc", content: [{ type: "paragraph" }] },
          }),
          { status: 200, headers: { "content-type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(new Response("", { status: 404 }));
    const room = { tenantId: TENANT, documentId: DOC };
    expect(await loadDocFromApi("http://api", SECRET, room, fetchMock as never)).toEqual({
      type: "doc",
      content: [{ type: "paragraph" }],
    });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`http://api/v1/realtime/documents/${TENANT}/${DOC}`);
    expect((init as RequestInit).headers).toEqual({
      "x-realtime-token": SECRET,
      accept: "application/json",
    });
    expect(await loadDocFromApi("http://api", SECRET, room, fetchMock as never)).toEqual(
      emptyDoc(),
    );
  });

  it("posts signed snapshots with doc payload and raises on failure", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "updated", version: 2 }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    const room = { tenantId: TENANT, documentId: DOC };
    const doc = { type: "doc" as const, content: [{ type: "paragraph" }] };
    const result = await storeDocToApi(
      "http://api",
      SECRET,
      room,
      doc,
      fetchMock as never,
      "snap-1",
    );
    expect(result).toEqual({ status: "updated", version: 2 });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("http://api/v1/realtime/snapshot");
    const body = (init as RequestInit).body as string;
    expect(JSON.parse(body)).toEqual({
      tenant_id: TENANT,
      document_id: DOC,
      snapshot_id: "snap-1",
      doc,
    });
    expect(
      ((init as RequestInit).headers as Record<string, string>)["x-realtime-signature"],
    ).toBe(signPayload(SECRET, body));

    const failing = vi.fn().mockResolvedValue(new Response("boom", { status: 500 }));
    await expect(
      storeDocToApi("http://api", SECRET, room, doc, failing as never),
    ).rejects.toThrow("snapshot failed: 500");
  });
});

describe("document load with state", () => {
  it("returns decoded state and doc when the API provides them", async () => {
    const state = Y.encodeStateAsUpdate(new Y.Doc());
    const doc = { type: "doc", content: [{ type: "paragraph" }] };
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ doc, state: Buffer.from(state).toString("base64") }),
        { status: 200, headers: { "content-type": "application/json" } },
      ),
    );
    const loaded = await loadDocumentFromApi(
      "http://api",
      SECRET,
      { tenantId: TENANT, documentId: DOC },
      fetchMock as never,
    );
    expect(loaded.state).toBeInstanceOf(Uint8Array);
    expect(loaded.doc).toEqual(doc);
  });
});

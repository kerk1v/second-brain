import jwt from "jsonwebtoken";
import { describe, expect, it, vi } from "vitest";
import * as Y from "yjs";
import {
  DOCUMENT_FRAGMENT,
  decodeStateBase64,
  encodeStateBase64,
  loadBlocksFromApi,
  loadDocumentFromApi,
  parseRoomName,
  seedYDoc,
  signPayload,
  storeBlocksToApi,
  verifyRealtimeToken,
  yDocToBlocks,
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

describe("BlockNote Yjs conversion", () => {
  it("seeds a Y.Doc from blocks and converts back", () => {
    const blocks = [
      { type: "paragraph", content: [{ type: "text", text: "Hello live" }] },
      { type: "paragraph", content: [{ type: "text", text: "Second" }] },
    ];
    const ydoc = new Y.Doc();
    seedYDoc(ydoc, blocks);
    expect(ydoc.getXmlFragment(DOCUMENT_FRAGMENT).length).toBeGreaterThan(0);
    const roundtrip = yDocToBlocks(ydoc);
    expect(roundtrip.length).toBe(2);
    const text = JSON.stringify(roundtrip);
    expect(text).toContain("Hello live");
    expect(text).toContain("Second");
  });

  it("does not overwrite an existing Y.Doc and returns empty for an empty doc", () => {
    const ydoc = new Y.Doc();
    expect(yDocToBlocks(ydoc)).toEqual([]);
    seedYDoc(ydoc, [
      { type: "paragraph", content: [{ type: "text", text: "First" }] },
    ]);
    seedYDoc(ydoc, [
      { type: "paragraph", content: [{ type: "text", text: "Second" }] },
    ]);
    expect(JSON.stringify(yDocToBlocks(ydoc))).toContain("First");
    expect(JSON.stringify(yDocToBlocks(ydoc))).not.toContain("Second");
  });
});

describe("Yjs state encoding", () => {
  it("encodes and decodes binary state round-trip and handles bad input", () => {
    const ydoc = new Y.Doc();
    seedYDoc(ydoc, [{ type: "paragraph", content: [{ type: "text", text: "state" }] }]);
    const encoded = encodeStateBase64(ydoc);
    const decoded = decodeStateBase64(encoded);
    expect(decoded).toBeInstanceOf(Uint8Array);
    const clone = new Y.Doc();
    Y.applyUpdate(clone, decoded as Uint8Array);
    expect(JSON.stringify(yDocToBlocks(clone))).toContain("state");
    expect(decodeStateBase64(null)).toBeNull();
    expect(decodeStateBase64(undefined)).toBeNull();
  });
});

describe("API callbacks", () => {
  it("loads blocks with the service token header and treats 404 as empty", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ blocks: [{ type: "paragraph" }] }), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(new Response("", { status: 404 }));
    const room = { tenantId: TENANT, documentId: DOC };
    expect(await loadBlocksFromApi("http://api", SECRET, room, fetchMock as never)).toEqual([
      { type: "paragraph" },
    ]);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`http://api/v1/realtime/documents/${TENANT}/${DOC}`);
    expect((init as RequestInit).headers).toEqual({ "x-realtime-token": SECRET, accept: "application/json" });
    expect(await loadBlocksFromApi("http://api", SECRET, room, fetchMock as never)).toEqual([]);
  });

  it("posts signed snapshots and raises on failure", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "updated", version: 2 }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    const room = { tenantId: TENANT, documentId: DOC };
    const blocks = [{ type: "paragraph" }];
    const result = await storeBlocksToApi(
      "http://api",
      SECRET,
      room,
      blocks,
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
      blocks,
    });
    expect(
      ((init as RequestInit).headers as Record<string, string>)["x-realtime-signature"],
    ).toBe(signPayload(SECRET, body));

    const failing = vi.fn().mockResolvedValue(new Response("boom", { status: 500 }));
    await expect(
      storeBlocksToApi("http://api", SECRET, room, blocks, failing as never),
    ).rejects.toThrow("snapshot failed: 500");
  });
});

describe("document load with state", () => {
  it("returns decoded state when the API provides one", async () => {
    const state = Y.encodeStateAsUpdate(new Y.Doc());
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ blocks: [], state: Buffer.from(state).toString("base64") }),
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
    expect(loaded.blocks).toEqual([]);
  });
});

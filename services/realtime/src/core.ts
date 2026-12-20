import { randomUUID } from "node:crypto";
import { createHmac } from "node:crypto";
import jwt from "jsonwebtoken";
import * as Y from "yjs";
import { prosemirrorJSONToYXmlFragment, yXmlFragmentToProsemirrorJSON } from "@tiptap/y-tiptap";
import { editorSchema } from "./schema";

export const REALTIME_ISSUER = "second-brain-api";
export const REALTIME_AUDIENCE = "second-brain-realtime";
export const DOCUMENT_FRAGMENT = "default";

export type ProseMirrorDoc = { type: "doc"; content?: Array<Record<string, unknown>> };

export function emptyDoc(): ProseMirrorDoc {
  return { type: "doc", content: [{ type: "paragraph" }] };
}

export interface RealtimeClaims {
  sub: string;
  tenant_id: string;
  document_id: string;
  room: string;
  readonly: boolean;
  name: string;
  color: string;
}

export interface ParsedRoom {
  tenantId: string;
  documentId: string;
}

const UUID_RE =
  /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;

export function parseRoomName(room: string): ParsedRoom | null {
  const match = /^tenant:([^:]+):doc:([^:]+)$/.exec(room);
  if (!match) return null;
  const [, tenantId, documentId] = match;
  if (!UUID_RE.test(tenantId) || !UUID_RE.test(documentId)) return null;
  return { tenantId, documentId };
}

export function verifyRealtimeToken(token: string, secret: string): RealtimeClaims {
  const decoded = jwt.verify(token, secret, {
    algorithms: ["HS256"],
    issuer: REALTIME_ISSUER,
    audience: REALTIME_AUDIENCE,
  });
  if (typeof decoded !== "object" || decoded === null) {
    throw new Error("invalid token payload");
  }
  const claims = decoded as Record<string, unknown>;
  const required = ["sub", "tenant_id", "document_id", "room", "name", "color"];
  for (const field of required) {
    if (typeof claims[field] !== "string" || !(claims[field] as string).length) {
      throw new Error(`invalid token claim: ${field}`);
    }
  }
  if (typeof claims.readonly !== "boolean") {
    throw new Error("invalid token claim: readonly");
  }
  if (!parseRoomName(claims.room as string)) {
    throw new Error("invalid room claim");
  }
  return {
    sub: claims.sub as string,
    tenant_id: claims.tenant_id as string,
    document_id: claims.document_id as string,
    room: claims.room as string,
    readonly: claims.readonly as boolean,
    name: claims.name as string,
    color: claims.color as string,
  };
}

export function seedYDoc(ydoc: Y.Doc, doc: ProseMirrorDoc): void {
  if (!doc || doc.type !== "doc") return;
  const fragment = ydoc.getXmlFragment(DOCUMENT_FRAGMENT);
  if (fragment.length > 0) return;
  prosemirrorJSONToYXmlFragment(editorSchema(), doc as never, fragment);
}

export function yDocToDoc(ydoc: Y.Doc): ProseMirrorDoc {
  const fragment = ydoc.getXmlFragment(DOCUMENT_FRAGMENT);
  if (fragment.length === 0) return emptyDoc();
  const doc = yXmlFragmentToProsemirrorJSON(fragment) as unknown as ProseMirrorDoc;
  if (!doc.content || doc.content.length === 0) return emptyDoc();
  return doc;
}

export interface SnapshotPayload {
  tenant_id: string;
  document_id: string;
  snapshot_id: string;
  doc: ProseMirrorDoc;
  state?: string;
}

export interface LoadedDocument {
  doc: ProseMirrorDoc;
  state: Uint8Array | null;
}

export function encodeStateBase64(ydoc: Y.Doc): string {
  return Buffer.from(Y.encodeStateAsUpdate(ydoc)).toString("base64");
}

export function decodeStateBase64(value: string | null | undefined): Uint8Array | null {
  if (!value) return null;
  try {
    return new Uint8Array(Buffer.from(value, "base64"));
  } catch {
    return null;
  }
}

export function serializeSnapshot(payload: SnapshotPayload): string {
  return JSON.stringify(payload);
}

export function signPayload(secret: string, rawBody: string): string {
  return createHmac("sha256", secret).update(rawBody).digest("hex");
}

export async function loadDocumentFromApi(
  apiBaseUrl: string,
  secret: string,
  room: ParsedRoom,
  fetchImpl: typeof fetch = fetch,
): Promise<LoadedDocument> {
  const response = await fetchImpl(
    `${apiBaseUrl}/v1/realtime/documents/${room.tenantId}/${room.documentId}`,
    {
      headers: { "x-realtime-token": secret, accept: "application/json" },
    },
  );
  if (response.status === 404) return { doc: emptyDoc(), state: null };
  if (!response.ok) {
    throw new Error(`load document failed: ${response.status}`);
  }
  const data = (await response.json()) as {
    doc?: ProseMirrorDoc;
    state?: string | null;
  };
  return {
    doc: data.doc && data.doc.type === "doc" ? data.doc : emptyDoc(),
    state: decodeStateBase64(data.state),
  };
}

export async function loadDocFromApi(
  apiBaseUrl: string,
  secret: string,
  room: ParsedRoom,
  fetchImpl: typeof fetch = fetch,
): Promise<ProseMirrorDoc> {
  return (await loadDocumentFromApi(apiBaseUrl, secret, room, fetchImpl)).doc;
}

export async function storeDocToApi(
  apiBaseUrl: string,
  secret: string,
  room: ParsedRoom,
  doc: ProseMirrorDoc,
  fetchImpl: typeof fetch = fetch,
  snapshotId: string = randomUUID(),
  state?: Uint8Array,
): Promise<{ status: string; version?: number }> {
  const payload: SnapshotPayload = {
    tenant_id: room.tenantId,
    document_id: room.documentId,
    snapshot_id: snapshotId,
    doc,
  };
  if (state) {
    payload.state = Buffer.from(state).toString("base64");
  }
  const raw = serializeSnapshot(payload);
  const response = await fetchImpl(`${apiBaseUrl}/v1/realtime/snapshot`, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      "x-realtime-signature": signPayload(secret, raw),
    },
    body: raw,
  });
  if (!response.ok) {
    const text = await response.text().catch(() => "");
    throw new Error(`snapshot failed: ${response.status} ${text}`);
  }
  return (await response.json()) as { status: string; version?: number };
}

import { readFileSync } from "node:fs";
import { Server } from "@hocuspocus/server";
import type {
  onAuthenticatePayload,
  onLoadDocumentPayload,
  onStoreDocumentPayload,
} from "@hocuspocus/server";
import type { RealtimeClaims } from "./core";
import * as Y from "yjs";
import {
  DOCUMENT_FRAGMENT,
  loadDocumentFromApi,
  parseRoomName,
  seedYDoc,
  storeBlocksToApi,
  verifyRealtimeToken,
  yDocToBlocks,
} from "./core";
import type { onStatelessPayload } from "@hocuspocus/server";

const VERSION = "0.1.0";

function env(name: string, fallback?: string): string {
  const value = process.env[name] ?? fallback;
  if (value === undefined || value === "") {
    throw new Error(`missing required environment variable: ${name}`);
  }
  return value;
}

function readSecret(): string {
  const direct = process.env.REALTIME_SECRET;
  if (direct) return direct;
  const file = process.env.REALTIME_SECRET_FILE;
  if (file) return readFileSync(file, "utf8").trim();
  throw new Error("REALTIME_SECRET or REALTIME_SECRET_FILE is required");
}

const port = Number(env("PORT", "1234"));
const apiBaseUrl = env("API_BASE_URL", "http://secondbrain-api:8000").replace(/\/$/, "");
const secret = readSecret();
const debounce = Number(env("REALTIME_DEBOUNCE_MS", "4000"));
const maxDebounce = Number(env("REALTIME_MAX_DEBOUNCE_MS", "10000"));

const server = new Server({
  name: "second-brain-realtime",
  port,
  address: "0.0.0.0",
  debounce,
  maxDebounce,
  async onAuthenticate(data: onAuthenticatePayload) {
    const claims: RealtimeClaims = verifyRealtimeToken(data.token, secret);
    const room = parseRoomName(data.documentName);
    if (!room) {
      throw new Error("invalid room name");
    }
    if (claims.room !== data.documentName) {
      throw new Error("token does not match room");
    }
    if (
      room.tenantId !== claims.tenant_id ||
      room.documentId !== claims.document_id
    ) {
      throw new Error("room tenant mismatch");
    }
    data.connectionConfig.readOnly = claims.readonly;
    return {
      user: {
        id: claims.sub,
        name: claims.name,
        color: claims.color,
      },
      tenantId: claims.tenant_id,
      documentId: claims.document_id,
      readonly: claims.readonly,
    };
  },
  async onLoadDocument(data: onLoadDocumentPayload) {
    const room = parseRoomName(data.documentName);
    if (!room) return;
    const fragment = data.document.getXmlFragment(DOCUMENT_FRAGMENT);
    if (fragment.length > 0) return;
    try {
      const loaded = await loadDocumentFromApi(apiBaseUrl, secret, room);
      if (loaded.state) {
        Y.applyUpdate(data.document, loaded.state);
      } else if (loaded.blocks.length > 0) {
        seedYDoc(data.document, loaded.blocks);
      }
    } catch (error) {
      console.error("load document failed", data.documentName, error);
    }
  },
  async onStoreDocument(data: onStoreDocumentPayload) {
    const room = parseRoomName(data.documentName);
    if (!room) return;
    const blocks = yDocToBlocks(data.document);
    const state = Y.encodeStateAsUpdate(data.document);
    await storeBlocksToApi(apiBaseUrl, secret, room, blocks, fetch, undefined, state);
  },
  async onStateless(data: onStatelessPayload) {
    let message: { type?: string } | null = null;
    try {
      message = JSON.parse(data.payload) as { type?: string };
    } catch {
      return;
    }
    if (!message || message.type !== "snapshot") return;
    const room = parseRoomName(data.documentName);
    if (!room) return;
    if (data.connection.readOnly) {
      data.connection.sendStateless(
        JSON.stringify({ type: "snapshot-ack", status: "forbidden" }),
      );
      return;
    }
    try {
      const blocks = yDocToBlocks(data.document);
      const state = Y.encodeStateAsUpdate(data.document);
      const result = await storeBlocksToApi(
        apiBaseUrl,
        secret,
        room,
        blocks,
        fetch,
        undefined,
        state,
      );
      data.connection.sendStateless(
        JSON.stringify({
          type: "snapshot-ack",
          status: result.status,
          version: result.version,
        }),
      );
    } catch (error) {
      console.error("stateless snapshot failed", data.documentName, error);
      data.connection.sendStateless(
        JSON.stringify({ type: "snapshot-ack", status: "error" }),
      );
    }
  },
});

async function main() {
  await server.listen(port);
  console.log(`second-brain-realtime ${VERSION} listening on :${port}`);
  console.log(
    `realtime configured debounce=${debounce}ms maxDebounce=${maxDebounce}ms api=${apiBaseUrl}`,
  );
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});

import { beforeEach, describe, expect, it, vi } from "vitest";

const calls = vi.hoisted(() => [] as Array<[string, unknown?]>);

vi.mock("@hocuspocus/provider", () => {
  class FakeWebsocketProvider {
    options: Record<string, unknown>;
    constructor(options: Record<string, unknown>) {
      this.options = options;
      calls.push(["websocket", options]);
    }
    connect() {
      calls.push(["websocket.connect"]);
      return Promise.resolve();
    }
    destroy() {
      calls.push(["websocket.destroy"]);
    }
  }
  class FakeProvider {
    options: Record<string, unknown>;
    constructor(options: Record<string, unknown>) {
      this.options = options;
      calls.push(["provider", options]);
    }
    attach() {
      calls.push(["provider.attach"]);
    }
    destroy() {
      calls.push(["provider.destroy"]);
    }
  }
  return {
    HocuspocusProvider: FakeProvider,
    HocuspocusProviderWebsocket: FakeWebsocketProvider,
  };
});

import * as Y from "yjs";
import { createCollaborativeProvider } from "@/lib/collab-provider";

beforeEach(() => {
  calls.length = 0;
});

describe("createCollaborativeProvider", () => {
  it("creates one autoConnect=false websocket, attaches before connecting and connects once", () => {
    const ydoc = new Y.Doc();
    const handlers = {
      onSynced: vi.fn(),
      onStatus: vi.fn(),
      onAuthenticationFailed: vi.fn(),
      onStateless: vi.fn(),
    };
    const { provider } = createCollaborativeProvider({
      url: "wss://example.test/realtime",
      room: "tenant:t:doc:d",
      token: "token",
      document: ydoc,
      ...handlers,
    });

    const names = calls.map((call) => call[0]);
    expect(names).toEqual([
      "websocket",
      "provider",
      "provider.attach",
      "websocket.connect",
    ]);
    const websocketOptions = calls[0][1] as Record<string, unknown>;
    expect(websocketOptions).toEqual({
      url: "wss://example.test/realtime",
      autoConnect: false,
    });
    const providerOptions = calls[1][1] as Record<string, unknown>;
    expect(providerOptions.name).toBe("tenant:t:doc:d");
    expect(providerOptions.document).toBe(ydoc);
    expect(providerOptions.token).toBe("token");
    expect(providerOptions.onSynced).toBe(handlers.onSynced);
    expect(providerOptions.websocketProvider).toBeTruthy();
    expect(names.filter((name) => name === "websocket.connect")).toHaveLength(1);
    expect(provider).toBeTruthy();
  });
});

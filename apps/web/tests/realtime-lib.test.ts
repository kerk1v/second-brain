import { afterEach, describe, expect, it, vi } from "vitest";
import {
  mapSocketStatus,
  realtimeRoomName,
  yjsDatabaseName,
} from "@/lib/realtime";
import {
  listRecentNotes,
  recordRecentNote,
} from "@/lib/offline-cache";
import {
  createOfflineDraft,
  getOfflineDraft,
  listOfflineDrafts,
  removeOfflineDraft,
  syncOfflineDrafts,
  updateOfflineDraft,
} from "@/lib/offline-drafts";

afterEach(() => {
  window.localStorage.clear();
  vi.restoreAllMocks();
});

describe("realtime helpers", () => {
  it("builds tenant/doc room names and deterministic local database names", () => {
    expect(realtimeRoomName("t1", "d1")).toBe("tenant:t1:doc:d1");
    expect(yjsDatabaseName("t1", "d1")).toBe("secondbrain-yjs-v2-t1-d1");
  });

  it("maps socket status to user-facing sync states", () => {
    expect(mapSocketStatus("connected", true)).toBe("synced");
    expect(mapSocketStatus("connected", false)).toBe("connecting");
    expect(mapSocketStatus("connecting", false)).toBe("offline");
    expect(mapSocketStatus("disconnected", false)).toBe("offline");
  });
});

describe("offline recent-note cache", () => {
  it("keeps the most recent 20 notes per user/workspace and evicts older IndexedDB stores", () => {
    const deleted: string[] = [];
    const fakeIndexedDb = {
      deleteDatabase: (name: string) => {
        deleted.push(name);
        return {};
      },
    } as unknown as IDBFactory;
    vi.stubGlobal("indexedDB", fakeIndexedDb);

    for (let i = 0; i < 22; i += 1) {
      recordRecentNote("user-1", "ws-1", `doc-${i}`);
    }
    const recent = listRecentNotes("user-1", "ws-1");
    expect(recent).toHaveLength(20);
    expect(recent[0]).toBe("doc-21");
    expect(recent).not.toContain("doc-0");
    expect(recent).not.toContain("doc-1");
    expect(deleted).toEqual([
      "secondbrain-yjs-v2-ws-1-doc-0",
      "secondbrain-yjs-v2-ws-1-doc-1",
    ]);

    // Re-opening a note moves it to the front without duplicating.
    recordRecentNote("user-1", "ws-1", "doc-5");
    expect(listRecentNotes("user-1", "ws-1")[0]).toBe("doc-5");
    expect(listRecentNotes("user-1", "ws-1")).toHaveLength(20);

    // Different workspace/user has its own list.
    expect(listRecentNotes("user-2", "ws-1")).toEqual([]);
    vi.unstubAllGlobals();
  });
});

describe("offline drafts", () => {
  it("creates, updates, removes and isolates drafts per user/workspace", () => {
    const draft = createOfflineDraft("user-1", "ws-1", { title: "Idea" });
    expect(listOfflineDrafts("user-1", "ws-1")).toHaveLength(1);
    expect(getOfflineDraft("user-1", "ws-1", draft.id)?.title).toBe("Idea");
    expect(listOfflineDrafts("user-2", "ws-1")).toEqual([]);

    const updated = updateOfflineDraft("user-1", "ws-1", draft.id, {
      title: "Better idea",
      text: "Write later",
    });
    expect(updated?.title).toBe("Better idea");
    expect(updated?.text).toBe("Write later");

    removeOfflineDraft("user-1", "ws-1", draft.id);
    expect(listOfflineDrafts("user-1", "ws-1")).toEqual([]);
  });

  it("syncs drafts into server documents, removes succeeded ones and keeps failures", async () => {
    const first = createOfflineDraft("user-1", "ws-1", { title: "One", text: "a" });
    const second = createOfflineDraft("user-1", "ws-1", { title: "Two", text: "b" });
    const createDocument = vi
      .fn()
      .mockResolvedValueOnce({ id: "doc-one" })
      .mockRejectedValueOnce(new Error("offline"));
    const result = await syncOfflineDrafts("user-1", "ws-1", createDocument);
    expect(result.synced).toEqual([{ draftId: first.id, documentId: "doc-one" }]);
    expect(result.failed).toBe(1);
    const remaining = listOfflineDrafts("user-1", "ws-1");
    expect(remaining.map((d) => d.id)).toEqual([second.id]);
    expect(createDocument).toHaveBeenCalledTimes(2);
  });
});

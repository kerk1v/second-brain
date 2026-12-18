export interface OfflineDraft {
  id: string;
  title: string;
  text: string;
  createdAt: string;
  updatedAt: string;
}

const DRAFT_EVENT = "sb-drafts-change";

function draftsKey(userId: string, workspaceId: string): string {
  return `sb_offline_drafts_${userId}_${workspaceId}`;
}

function isClient(): boolean {
  return typeof window !== "undefined";
}

function writeDrafts(
  userId: string,
  workspaceId: string,
  drafts: OfflineDraft[],
): void {
  if (!isClient()) return;
  window.localStorage.setItem(draftsKey(userId, workspaceId), JSON.stringify(drafts));
  window.dispatchEvent(new Event(DRAFT_EVENT));
}

export function listOfflineDrafts(
  userId: string,
  workspaceId: string,
): OfflineDraft[] {
  if (!isClient()) return [];
  try {
    const raw = window.localStorage.getItem(draftsKey(userId, workspaceId));
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (item): item is OfflineDraft =>
        Boolean(item) &&
        typeof item === "object" &&
        typeof (item as OfflineDraft).id === "string" &&
        typeof (item as OfflineDraft).title === "string" &&
        typeof (item as OfflineDraft).text === "string",
    );
  } catch {
    return [];
  }
}

export function createOfflineDraft(
  userId: string,
  workspaceId: string,
  initial: { title?: string; text?: string } = {},
): OfflineDraft {
  const now = new Date().toISOString();
  const draft: OfflineDraft = {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
    title: initial.title ?? "",
    text: initial.text ?? "",
    createdAt: now,
    updatedAt: now,
  };
  writeDrafts(userId, workspaceId, [
    ...listOfflineDrafts(userId, workspaceId),
    draft,
  ]);
  return draft;
}

export function getOfflineDraft(
  userId: string,
  workspaceId: string,
  draftId: string,
): OfflineDraft | null {
  return (
    listOfflineDrafts(userId, workspaceId).find((item) => item.id === draftId) ??
    null
  );
}

export function updateOfflineDraft(
  userId: string,
  workspaceId: string,
  draftId: string,
  patch: { title?: string; text?: string },
): OfflineDraft | null {
  const drafts = listOfflineDrafts(userId, workspaceId);
  let updated: OfflineDraft | null = null;
  const next = drafts.map((draft) => {
    if (draft.id !== draftId) return draft;
    updated = {
      ...draft,
      ...patch,
      updatedAt: new Date().toISOString(),
    };
    return updated;
  });
  if (updated) writeDrafts(userId, workspaceId, next);
  return updated;
}

export function removeOfflineDraft(
  userId: string,
  workspaceId: string,
  draftId: string,
): void {
  writeDrafts(
    userId,
    workspaceId,
    listOfflineDrafts(userId, workspaceId).filter((item) => item.id !== draftId),
  );
}

export function subscribeOfflineDrafts(listener: () => void): () => void {
  if (!isClient()) return () => {};
  const handler = () => listener();
  window.addEventListener(DRAFT_EVENT, handler);
  window.addEventListener("storage", handler);
  return () => {
    window.removeEventListener(DRAFT_EVENT, handler);
    window.removeEventListener("storage", handler);
  };
}

export interface SyncDraftResult {
  draftId: string;
  documentId: string;
}

export async function syncOfflineDrafts(
  userId: string,
  workspaceId: string,
  createDocument: (draft: OfflineDraft) => Promise<{ id: string }>,
): Promise<{ synced: SyncDraftResult[]; failed: number }> {
  const drafts = listOfflineDrafts(userId, workspaceId);
  const synced: SyncDraftResult[] = [];
  let failed = 0;
  for (const draft of drafts) {
    try {
      const created = await createDocument(draft);
      removeOfflineDraft(userId, workspaceId, draft.id);
      synced.push({ draftId: draft.id, documentId: created.id });
    } catch {
      failed += 1;
    }
  }
  return { synced, failed };
}

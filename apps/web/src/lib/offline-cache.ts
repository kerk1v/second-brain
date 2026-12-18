import { yjsDatabaseName } from "@/lib/realtime";

export const MAX_RECENT_OFFLINE_NOTES = 20;

function recentKey(userId: string, workspaceId: string): string {
  return `sb_recent_docs_${userId}_${workspaceId}`;
}

export function listRecentNotes(userId: string, workspaceId: string): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(
      recentKey(userId, workspaceId),
    );
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item): item is string => typeof item === "string");
  } catch {
    return [];
  }
}

function deleteDatabase(name: string): void {
  if (typeof indexedDB === "undefined") return;
  try {
    const request = indexedDB.deleteDatabase(name);
    if (request && typeof request.onblocked === "undefined") {
      // Some test doubles return undefined; nothing else to do.
    }
  } catch {
    // Best-effort cleanup only.
  }
}

export function recordRecentNote(
  userId: string,
  workspaceId: string,
  documentId: string,
): string[] {
  if (typeof window === "undefined") return [];
  const existing = listRecentNotes(userId, workspaceId).filter(
    (id) => id !== documentId,
  );
  const next = [documentId, ...existing];
  const kept = next.slice(0, MAX_RECENT_OFFLINE_NOTES);
  const evicted = next.slice(MAX_RECENT_OFFLINE_NOTES);
  window.localStorage.setItem(
    recentKey(userId, workspaceId),
    JSON.stringify(kept),
  );
  for (const id of evicted) {
    deleteDatabase(yjsDatabaseName(workspaceId, id));
  }
  return evicted;
}

export function isRecentNote(
  userId: string,
  workspaceId: string,
  documentId: string,
): boolean {
  return listRecentNotes(userId, workspaceId).includes(documentId);
}

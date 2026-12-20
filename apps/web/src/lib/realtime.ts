import { ApiError, apiFetch } from "@/lib/api-client";

export interface RealtimeUser {
  id: string;
  name: string;
  color: string;
}

export interface RealtimeToken {
  token: string;
  room: string;
  url: string;
  expires_in: number;
  readonly: boolean;
  user: RealtimeUser;
}

export function realtimeRoomName(tenantId: string, documentId: string): string {
  return `tenant:${tenantId}:doc:${documentId}`;
}

export function yjsDatabaseName(tenantId: string, documentId: string): string {
  return `secondbrain-yjs-v2-${tenantId}-${documentId}`;
}

export function fetchRealtimeToken(
  workspaceId: string,
  documentId: string,
): Promise<RealtimeToken> {
  return apiFetch<RealtimeToken>(
    `/v1/workspaces/${encodeURIComponent(workspaceId)}/documents/${encodeURIComponent(documentId)}/realtime-token`,
    { method: "POST" },
  );
}

export function isRealtimeUnavailable(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    (error.status === 404 || error.status === 503 || error.status === 501)
  );
}

export type SyncStatus = "connecting" | "synced" | "offline" | "error";

export function mapSocketStatus(status: string, synced: boolean): SyncStatus {
  if (!synced) {
    return status === "connected" ? "connecting" : "offline";
  }
  return "synced";
}

"use client";

import "@blocknote/shadcn/style.css";
import { useEffect, useMemo, useRef, useState } from "react";
import * as Y from "yjs";
import { HocuspocusProvider } from "@hocuspocus/provider";
import { IndexeddbPersistence } from "y-indexeddb";
import { withCollaboration } from "@blocknote/core/yjs";
import { useCreateBlockNote } from "@blocknote/react";
import { BlockNoteView } from "@blocknote/shadcn";
import { useI18n } from "@/lib/i18n";
import { recordRecentNote } from "@/lib/offline-cache";
import {
  mapSocketStatus,
  yjsDatabaseName,
  type RealtimeToken,
  type RealtimeUser,
  type SyncStatus,
} from "@/lib/realtime";

export interface SnapshotAck {
  status: string;
  version?: number;
}

export interface CollaborativeHandle {
  snapshot: () => Promise<SnapshotAck>;
}

export interface CollaborativeSurfaceProps {
  tenantId: string;
  documentId: string;
  userId: string;
  realtime: RealtimeToken;
  editable: boolean;
  showPresence: boolean;
  ariaLabel: string;
  onChange: (blocks: Array<Record<string, unknown>>) => void;
  onStatus: (status: SyncStatus) => void;
  onReady?: (handle: CollaborativeHandle | null) => void;
}

interface Bundle {
  ydoc: Y.Doc;
  provider: HocuspocusProvider;
}

function statusKey(status: SyncStatus) {
  switch (status) {
    case "synced":
      return "realtime.synced" as const;
    case "offline":
      return "realtime.offline" as const;
    case "error":
      return "realtime.error" as const;
    default:
      return "realtime.connecting" as const;
  }
}

export default function CollaborativeSurface({
  tenantId,
  documentId,
  userId,
  realtime,
  editable,
  showPresence,
  ariaLabel,
  onChange,
  onStatus,
  onReady,
}: CollaborativeSurfaceProps) {
  const { t } = useI18n();
  const [bundle, setBundle] = useState<Bundle | null>(null);
  const [status, setStatus] = useState<SyncStatus>("connecting");
  const [presence, setPresence] = useState<RealtimeUser[]>([]);
  const statusRef = useRef(onStatus);
  const pending = useRef<{
    resolve: (ack: SnapshotAck) => void;
    reject: (error: Error) => void;
    timer: ReturnType<typeof setTimeout>;
  } | null>(null);

  useEffect(() => {
    statusRef.current = onStatus;
  }, [onStatus]);

  useEffect(() => {
    const initial: SyncStatus =
      typeof navigator !== "undefined" && navigator.onLine === false
        ? "offline"
        : "connecting";
    const ydoc = new Y.Doc();
    const persistence = new IndexeddbPersistence(
      yjsDatabaseName(tenantId, documentId),
      ydoc,
    );
    recordRecentNote(userId, tenantId, documentId);

    const updateStatus = (next: SyncStatus) => {
      setStatus(next);
      statusRef.current(next);
    };

    const provider: HocuspocusProvider = new HocuspocusProvider({
      url: realtime.url,
      name: realtime.room,
      document: ydoc,
      token: realtime.token,
      onSynced: ({ state }) => {
        if (state) updateStatus("synced");
      },
      onStatus: ({ status: socketStatus }) => {
        if (typeof navigator !== "undefined" && navigator.onLine === false) {
          updateStatus("offline");
          return;
        }
        updateStatus(mapSocketStatus(socketStatus, provider.isSynced));
      },
      onAuthenticationFailed: () => updateStatus("error"),
      onStateless: ({ payload }) => {
        try {
          const message = JSON.parse(payload) as {
            type?: string;
            status?: string;
            version?: number;
          };
          if (message.type !== "snapshot-ack") return;
          const current = pending.current;
          if (!current) return;
          clearTimeout(current.timer);
          pending.current = null;
          if (message.status === "error" || message.status === "forbidden") {
            current.reject(new Error(message.status));
          } else {
            current.resolve({
              status: message.status ?? "updated",
              version: message.version,
            });
          }
        } catch {
          // Ignore non-JSON stateless payloads.
        }
      },
    });
    provider.setAwarenessField("user", {
      id: realtime.user.id,
      name: realtime.user.name,
      color: realtime.user.color,
    });

    const updatePresence = () => {
      const states = provider.awareness?.getStates();
      if (!states) return;
      const users: RealtimeUser[] = [];
      const seen = new Set<string>();
      for (const state of states.values()) {
        const user = (state as { user?: Partial<RealtimeUser> }).user;
        if (!user || !user.id || seen.has(user.id)) continue;
        seen.add(user.id);
        users.push({
          id: user.id,
          name: user.name || "Collaborator",
          color: user.color || "#1d4ed8",
        });
      }
      setPresence(users);
    };
    provider.awareness?.on("change", updatePresence);
    updatePresence();

    const onOffline = () => updateStatus("offline");
    const onOnline = () => updateStatus("connecting");
    window.addEventListener("offline", onOffline);
    window.addEventListener("online", onOnline);

    updateStatus(initial);
    setBundle({ ydoc, provider });

    return () => {
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("online", onOnline);
      provider.awareness?.off("change", updatePresence);
      if (pending.current) {
        clearTimeout(pending.current.timer);
        pending.current.reject(new Error("closed"));
        pending.current = null;
      }
      provider.destroy();
      void persistence.destroy();
      ydoc.destroy();
      setBundle(null);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tenantId, documentId, userId, realtime.room, realtime.url, realtime.token]);

  useEffect(() => {
    if (!bundle || !onReady) return;
    const handle: CollaborativeHandle = {
      snapshot: () =>
        new Promise<SnapshotAck>((resolve, reject) => {
          if (pending.current) {
            clearTimeout(pending.current.timer);
            pending.current.reject(new Error("superseded"));
          }
          const timer = setTimeout(() => {
            if (pending.current) {
              pending.current = null;
              reject(new Error("timeout"));
            }
          }, 8000);
          pending.current = { resolve, reject, timer };
          bundle.provider.sendStateless(
            JSON.stringify({ type: "snapshot" }),
          );
        }),
    };
    onReady(handle);
    return () => onReady(null);
  }, [bundle, onReady]);

  const others = presence.filter((user) => user.id !== realtime.user.id);
  const displayUsers = [
    ...presence.filter((user) => user.id === realtime.user.id),
    ...others,
  ];

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
        <span role="status" aria-live="polite">
          {t(statusKey(status))}
        </span>
        {showPresence && displayUsers.length > 0 ? (
          <ul
            aria-label={t("realtime.presence")}
            className="flex flex-wrap items-center gap-2"
          >
            {displayUsers.map((user) => (
              <li key={user.id} className="flex items-center gap-1">
                <span
                  aria-hidden="true"
                  className="inline-block h-2 w-2 rounded-full"
                  style={{ backgroundColor: user.color }}
                />
                <span>
                  {user.name}
                  {user.id === realtime.user.id ? ` (${t("realtime.you")})` : ""}
                </span>
              </li>
            ))}
          </ul>
        ) : null}
      </div>
      {bundle ? (
        <CollaborativeEditor
          bundle={bundle}
          realtime={realtime}
          editable={editable}
          showPresence={showPresence}
          ariaLabel={ariaLabel}
          onChange={onChange}
        />
      ) : (
        <p role="status" className="text-sm text-muted-foreground">
          {t("realtime.connecting")}
        </p>
      )}
    </div>
  );
}

function CollaborativeEditor({
  bundle,
  realtime,
  editable,
  showPresence,
  ariaLabel,
  onChange,
}: {
  bundle: Bundle;
  realtime: RealtimeToken;
  editable: boolean;
  showPresence: boolean;
  ariaLabel: string;
  onChange: (blocks: Array<Record<string, unknown>>) => void;
}) {
  const options = useMemo(
    () =>
      withCollaboration({
        collaboration: {
          fragment: bundle.ydoc.getXmlFragment("document-store"),
          provider: bundle.provider.awareness
            ? { awareness: bundle.provider.awareness }
            : undefined,
          user: {
            id: realtime.user.id,
            name: realtime.user.name,
            color: realtime.user.color,
          } as { name: string; color: string; [key: string]: string },
          renderCursor: showPresence
            ? undefined
            : () => {
                const hidden = window.document.createElement("span");
                hidden.style.display = "none";
                return hidden;
              },
          showCursorLabels: showPresence ? "activity" : undefined,
        },
      }),
    [bundle, realtime.user.id, realtime.user.name, realtime.user.color, showPresence],
  );
  const editor = useCreateBlockNote(options, [bundle]);
  const onChangeRef = useRef(onChange);
  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  return (
    <div aria-label={ariaLabel} className="blocknote-surface">
      <BlockNoteView
        editor={editor}
        editable={editable}
        theme="light"
        onChange={() => {
          onChangeRef.current(
            editor.document as unknown as Array<Record<string, unknown>>,
          );
        }}
      />
    </div>
  );
}

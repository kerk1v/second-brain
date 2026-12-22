"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import * as Y from "yjs";
import type { HocuspocusProvider } from "@hocuspocus/provider";
import { IndexeddbPersistence } from "y-indexeddb";
import { createCollaborativeProvider } from "@/lib/collab-provider";
import { Collaboration } from "@tiptap/extension-collaboration";
import { CollaborationCaret } from "@tiptap/extension-collaboration-caret";
import { EditorContent, useEditor } from "@tiptap/react";
import { defaultSelectionBuilder } from "@tiptap/y-tiptap";
import { EditorToolbar } from "@/components/editor-toolbar";
import { AttachmentPicker } from "@/components/attachment-picker";
import { NoteLinkPicker } from "@/components/note-link-picker";
import { buildEditorExtensions } from "@/components/editor-extensions";
import {
  useEditorAttachmentInsert,
  type InsertedAttachment,
} from "@/components/use-editor-attachment-insert";
import { attachmentEditorNode, attachmentFilesFrom } from "@/lib/attachments";
import { useI18n } from "@/lib/i18n";
import type { EditorDoc } from "@/lib/types";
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
  onChange: (doc: EditorDoc) => void;
  onStatus: (status: SyncStatus) => void;
  onReady?: (handle: CollaborativeHandle | null) => void;
  uploadAttachment: (file: File) => Promise<InsertedAttachment>;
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
  uploadAttachment,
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

    // The provider connects while createCollaborativeProvider runs, so status
    // callbacks can fire before the destructured `provider` binding exists.
    // Reference a mutable ref instead of the const to avoid a TDZ throw that
    // makes the provider retry after delay and seed duplicate content.
    let providerRef: HocuspocusProvider | null = null;
    const { provider, websocketProvider } = createCollaborativeProvider({
      url: realtime.url,
      room: realtime.room,
      token: realtime.token,
      document: ydoc,
      onSynced: ({ state }) => {
        if (state) updateStatus("synced");
      },
      onStatus: ({ status: socketStatus }) => {
        if (typeof navigator !== "undefined" && navigator.onLine === false) {
          updateStatus("offline");
          return;
        }
        updateStatus(mapSocketStatus(socketStatus, providerRef?.isSynced ?? false));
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
    providerRef = provider;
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
      websocketProvider.destroy();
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
          tenantId={tenantId}
          documentId={documentId}
          bundle={bundle}
          realtime={realtime}
          editable={editable}
          showPresence={showPresence}
          ariaLabel={ariaLabel}
          onChange={onChange}
          uploadAttachment={uploadAttachment}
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
  tenantId,
  documentId,
  bundle,
  realtime,
  editable,
  showPresence,
  ariaLabel,
  onChange,
  uploadAttachment,
}: {
  tenantId: string;
  documentId: string;
  bundle: Bundle;
  realtime: RealtimeToken;
  editable: boolean;
  showPresence: boolean;
  ariaLabel: string;
  onChange: (doc: EditorDoc) => void;
  uploadAttachment: (file: File) => Promise<InsertedAttachment>;
}) {
  const { t } = useI18n();
  const [linkPickerOpen, setLinkPickerOpen] = useState(false);
  const [attachmentPickerOpen, setAttachmentPickerOpen] = useState(false);
  const onChangeRef = useRef(onChange);
  const uploadRef = useRef(uploadAttachment);
  useEffect(() => {
    onChangeRef.current = onChange;
    uploadRef.current = uploadAttachment;
  }, [onChange, uploadAttachment]);

  const extensions = useMemo(
    () => [
      ...buildEditorExtensions({
        tenantId,
        collaborative: true,
        placeholder: t("editor.placeholder"),
      }),
      Collaboration.configure({
        document: bundle.ydoc,
        field: "default",
      }),
      CollaborationCaret.configure({
        provider: bundle.provider,
        user: {
          id: realtime.user.id,
          name: realtime.user.name,
          color: realtime.user.color,
        },
        render: (user: { name: string; color: string }) => {
          const cursor = window.document.createElement("span");
          cursor.classList.add("collaboration-carets__caret");
          if (!showPresence) {
            cursor.style.display = "none";
            return cursor;
          }
          cursor.style.borderColor = user.color;
          const label = window.document.createElement("div");
          label.classList.add("collaboration-carets__label");
          label.style.backgroundColor = user.color;
          label.textContent = user.name;
          cursor.appendChild(label);
          return cursor;
        },
        selectionRender: (user: { name: string; color: string }) =>
          showPresence && /^#[0-9a-fA-F]{6}$/.test(user.color)
            ? defaultSelectionBuilder({ name: user.name, color: user.color })
            : {},
      }),
    ],
    [
      bundle,
      realtime.user.id,
      realtime.user.name,
      realtime.user.color,
      tenantId,
      t,
      showPresence,
    ],
  );

  const editor = useEditor({
    extensions,
    editable,
    immediatelyRender: false,
    editorProps: {
      attributes: {
        "aria-label": ariaLabel,
        role: "textbox",
        "aria-multiline": "true",
        class: "tiptap-editor-content",
      },
    },
    onUpdate: ({ editor: current }) => {
      onChangeRef.current(current.getJSON() as unknown as EditorDoc);
    },
  }, [extensions]);

  useEffect(() => {
    editor?.setEditable(editable);
  }, [editor, editable]);

  const { uploading, error, insertFiles } = useEditorAttachmentInsert(editor, (file) =>
    uploadRef.current(file),
  );

  return (
    <div
      className="tiptap-surface flex flex-col gap-2"
      onPaste={(event) => {
        const files = attachmentFilesFrom(event.clipboardData);
        if (files.length > 0) {
          event.preventDefault();
          void insertFiles(files);
        }
      }}
      onDrop={(event) => {
        const files = attachmentFilesFrom(event.dataTransfer);
        if (files.length > 0) {
          event.preventDefault();
          void insertFiles(files);
        }
      }}
      onDragOver={(event) => {
        if (Array.from(event.dataTransfer?.types ?? []).includes("Files")) {
          event.preventDefault();
        }
      }}
    >
      {editor ? (
        <EditorToolbar
          editor={editor}
          editable={editable}
          uploading={uploading}
          onFiles={(files) => {
            void insertFiles(files);
          }}
          onPickNote={() => setLinkPickerOpen(true)}
          onPickAttachment={() => setAttachmentPickerOpen(true)}
        />
      ) : null}
      {linkPickerOpen && editor ? (
        <NoteLinkPicker
          workspaceId={tenantId}
          excludeDocumentId={documentId}
          onClose={() => setLinkPickerOpen(false)}
          onSelect={(doc) => {
            editor
              .chain()
              .focus()
              .insertWikiLink({ documentId: doc.id, title: doc.title.trim() || "Untitled" })
              .run();
            setLinkPickerOpen(false);
          }}
        />
      ) : null}
      {attachmentPickerOpen && editor ? (
        <AttachmentPicker
          workspaceId={tenantId}
          documentId={documentId}
          onClose={() => setAttachmentPickerOpen(false)}
          onSelect={(attachment) => {
            editor
              .chain()
              .focus()
              .insertContent(
                attachmentEditorNode({
                  attachmentId: attachment.id,
                  filename: attachment.filename,
                  contentType: attachment.content_type,
                  sizeBytes: attachment.size_bytes,
                }),
              )
              .run();
            setAttachmentPickerOpen(false);
          }}
        />
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {t("editor.fileUploadFailed")}
        </p>
      ) : null}
      <EditorContent editor={editor} />
    </div>
  );
}

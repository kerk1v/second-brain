"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, apiFetch } from "@/lib/api-client";
import {
  contentFromPlainText,
  documentEndpoint,
  queryKeys,
} from "@/lib/documents";
import type { DocumentDetail, Workspace } from "@/lib/types";

type SaveState = "clean" | "unsaved" | "saving" | "saved" | "failed";

interface DocumentEditorProps {
  userId: string;
  workspace: Workspace;
  documentId: string;
}

export function DocumentEditor({
  userId,
  workspace,
  documentId,
}: DocumentEditorProps) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const detailKey = queryKeys.document(userId, workspace.id, documentId);
  const canWrite = workspace.role !== "viewer";

  const documentQuery = useQuery({
    queryKey: detailKey,
    queryFn: () =>
      apiFetch<DocumentDetail>(documentEndpoint(workspace.id, documentId)),
  });

  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [version, setVersion] = useState(1);
  const [saveState, setSaveState] = useState<SaveState>("clean");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const hydrated = useRef(false);

  useEffect(() => {
    if (documentQuery.data && !hydrated.current) {
      hydrated.current = true;
      setTitle(documentQuery.data.title);
      setBody(documentQuery.data.plaintext);
      setVersion(documentQuery.data.version);
      setSaveState("clean");
    }
  }, [documentQuery.data]);

  const saveMutation = useMutation({
    mutationFn: () =>
      apiFetch<DocumentDetail>(documentEndpoint(workspace.id, documentId), {
        method: "PATCH",
        body: JSON.stringify({
          title,
          content: contentFromPlainText(body),
          expected_version: version,
        }),
      }),
    onMutate: () => {
      setSaveState("saving");
      setErrorMessage(null);
      setConflict(false);
    },
    onSuccess: async (updated) => {
      setVersion(updated.version);
      setSaveState("saved");
      queryClient.setQueryData(detailKey, updated);
      await queryClient.invalidateQueries({
        queryKey: queryKeys.documents(userId, workspace.id),
      });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) {
        setConflict(true);
        setSaveState("failed");
        setErrorMessage(
          "This note was changed somewhere else. Reload the latest version to continue.",
        );
        return;
      }
      setSaveState("failed");
      setErrorMessage(
        error instanceof ApiError
          ? error.problem.detail
          : "Could not save. Your text is still here — try again.",
      );
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () =>
      apiFetch<void>(documentEndpoint(workspace.id, documentId), {
        method: "DELETE",
      }),
    onSuccess: async () => {
      queryClient.removeQueries({ queryKey: detailKey });
      await queryClient.invalidateQueries({
        queryKey: queryKeys.documents(userId, workspace.id),
      });
      router.push(`/app/${workspace.id}`);
    },
    onError: (error) => {
      setErrorMessage(
        error instanceof ApiError
          ? error.problem.detail
          : "Could not delete. Try again.",
      );
    },
  });

  function markDirty() {
    if (saveState !== "saving") {
      setSaveState("unsaved");
    }
  }

  function reloadLatest() {
    hydrated.current = false;
    setConflict(false);
    setErrorMessage(null);
    setSaveState("clean");
    void documentQuery.refetch();
  }

  const statusLabel: Record<SaveState, string> = {
    clean: "No changes",
    unsaved: "Unsaved changes",
    saving: "Saving...",
    saved: "Saved",
    failed: "Save failed",
  };

  if (documentQuery.isLoading) {
    return (
      <p role="status" className="text-sm text-muted-foreground">
        Loading note...
      </p>
    );
  }

  if (documentQuery.isError || !documentQuery.data) {
    return (
      <div className="flex flex-col items-start gap-3">
        <p role="alert" className="text-sm text-destructive">
          {documentQuery.error instanceof ApiError
            ? documentQuery.error.problem.detail
            : "Could not load this note."}
        </p>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => documentQuery.refetch()}>
            Retry
          </Button>
          <Link
            href={`/app/${workspace.id}`}
            className="inline-flex h-10 items-center rounded-md px-4 text-sm font-medium hover:bg-muted"
          >
            Back to notes
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          href={`/app/${workspace.id}`}
          className="text-sm text-muted-foreground hover:text-foreground"
        >
          All notes
        </Link>
        <div className="flex items-center gap-3">
          <span
            role="status"
            aria-live="polite"
            className="text-xs text-muted-foreground"
          >
            {statusLabel[saveState]}
          </span>
          {canWrite ? (
            <Button
              onClick={() => saveMutation.mutate()}
              disabled={saveMutation.isPending || saveState === "saving"}
            >
              {saveMutation.isPending ? "Saving..." : "Save"}
            </Button>
          ) : null}
        </div>
      </div>

      {errorMessage ? (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-3 rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-sm text-destructive"
        >
          <span>{errorMessage}</span>
          {conflict ? (
            <Button size="sm" variant="outline" onClick={reloadLatest}>
              Reload latest
            </Button>
          ) : (
            <Button
              size="sm"
              variant="outline"
              onClick={() => saveMutation.mutate()}
              disabled={saveMutation.isPending}
            >
              Retry
            </Button>
          )}
        </div>
      ) : null}

      <Card>
        <CardContent className="flex flex-col gap-4">
          <div className="flex flex-col gap-2">
            <label htmlFor="doc-title" className="text-sm font-medium">
              Title
            </label>
            <Input
              id="doc-title"
              value={title}
              readOnly={!canWrite}
              onChange={(event) => {
                setTitle(event.target.value);
                markDirty();
              }}
              placeholder="Untitled note"
            />
          </div>
          <div className="flex flex-col gap-2">
            <label htmlFor="doc-body" className="text-sm font-medium">
              Content
            </label>
            <Textarea
              id="doc-body"
              value={body}
              readOnly={!canWrite}
              rows={18}
              onChange={(event) => {
                setBody(event.target.value);
                markDirty();
              }}
              placeholder="Write a thought..."
            />
          </div>
          {!canWrite ? (
            <p className="text-sm text-muted-foreground">
              You have view-only access in this workspace.
            </p>
          ) : null}
        </CardContent>
      </Card>

      {canWrite ? (
        <div className="flex flex-wrap items-center gap-2">
          {confirmingDelete ? (
            <>
              <span className="text-sm">Delete this note?</span>
              <Button
                variant="destructive"
                size="sm"
                onClick={() => deleteMutation.mutate()}
                disabled={deleteMutation.isPending}
              >
                {deleteMutation.isPending ? "Deleting..." : "Delete"}
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setConfirmingDelete(false)}
              >
                Cancel
              </Button>
            </>
          ) : (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setConfirmingDelete(true)}
            >
              Delete note
            </Button>
          )}
        </div>
      ) : null}
    </div>
  );
}

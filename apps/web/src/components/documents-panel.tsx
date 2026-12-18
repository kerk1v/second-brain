"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api-client";
import { documentsEndpoint, queryKeys, titleForDocument } from "@/lib/documents";
import type {
  DocumentDetail,
  DocumentListResponse,
  Workspace,
} from "@/lib/types";

interface DocumentsPanelProps {
  userId: string;
  workspace: Workspace;
}

function formatTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function DocumentsPanel({ userId, workspace }: DocumentsPanelProps) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const canWrite = workspace.role !== "viewer";

  const documentsQuery = useQuery({
    queryKey: queryKeys.documents(userId, workspace.id),
    queryFn: () =>
      apiFetch<DocumentListResponse>(documentsEndpoint(workspace.id)),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<DocumentDetail>(documentsEndpoint(workspace.id), {
        method: "POST",
        body: JSON.stringify({ title: "" }),
      }),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({
        queryKey: queryKeys.documents(userId, workspace.id),
      });
      router.push(`/app/${workspace.id}/doc/${created.id}`);
    },
  });

  const createError = createMutation.error
    ? createMutation.error instanceof ApiError
      ? createMutation.error.problem.detail
      : "Could not create the note. Try again."
    : null;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{workspace.name}</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Notes in this workspace. Start with one thing.
          </p>
        </div>
        <Button
          onClick={() => createMutation.mutate()}
          disabled={!canWrite || createMutation.isPending}
        >
          <Plus aria-hidden="true" className="h-4 w-4" />
          {createMutation.isPending ? "Creating..." : "New note"}
        </Button>
      </div>

      {!canWrite ? (
        <p className="text-sm text-muted-foreground">
          You have view-only access in this workspace.
        </p>
      ) : null}

      {createError ? (
        <p role="alert" className="text-sm text-destructive">
          {createError}
        </p>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Notes</CardTitle>
        </CardHeader>
        <CardContent>
          {documentsQuery.isLoading ? (
            <p className="text-sm text-muted-foreground" role="status">
              Loading notes...
            </p>
          ) : null}

          {documentsQuery.isError ? (
            <div className="flex flex-col items-start gap-3">
              <p role="alert" className="text-sm text-destructive">
                {documentsQuery.error instanceof ApiError
                  ? documentsQuery.error.problem.detail
                  : "Could not load notes."}
              </p>
              <Button
                variant="outline"
                size="sm"
                onClick={() => documentsQuery.refetch()}
              >
                Retry
              </Button>
            </div>
          ) : null}

          {documentsQuery.data && documentsQuery.data.items.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No notes yet. Create the first one.
            </p>
          ) : null}

          {documentsQuery.data && documentsQuery.data.items.length > 0 ? (
            <ul className="flex flex-col divide-y divide-border">
              {documentsQuery.data.items.map((doc) => (
                <li key={doc.id}>
                  <Link
                    href={`/app/${workspace.id}/doc/${doc.id}`}
                    className="flex flex-col gap-1 rounded-sm px-2 py-3 hover:bg-muted focus-visible:bg-muted"
                  >
                    <span className="font-medium">
                      {doc.title.trim() || "Untitled note"}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      Updated {formatTime(doc.updated_at)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}

export { titleForDocument };

"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ApiError, apiFetch } from "@/lib/api-client";
import {
  documentsEndpoint,
  queryKeys,
  workspaceEndpoint,
} from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type {
  DocumentDetail,
  DocumentSummary,
  Reminder,
  Space,
  Workspace,
} from "@/lib/types";

export interface NowModel {
  userId: string;
  workspace: Workspace;
  userName?: string;
  canWrite: boolean;
  pinned: DocumentSummary[];
  recent: DocumentSummary[];
  loading: boolean;
  error: boolean;
  pinnedIds: Set<string>;
  togglePin: (id: string, pinned: boolean) => void;
  pinPending: boolean;
  pinError: string | null;
}

const SPACE_COLORS = ["#1d4ed8", "#0f766e", "#7c3aed", "#b45309", "#0f6b5c", "#be185d"];

export function spaceColor(id: string | null | undefined): string {
  if (!id) return "#1d4ed8";
  let sum = 0;
  for (const char of id) sum += char.charCodeAt(0);
  return SPACE_COLORS[sum % SPACE_COLORS.length];
}

export function spaceDot(index: number): string {
  return SPACE_COLORS[index % SPACE_COLORS.length];
}

export function formatUpdated(value: string, locale: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  try {
    return date.toLocaleString(locale === "es" ? "es-ES" : "en-GB", {
      dateStyle: "medium",
      timeStyle: "short",
    });
  } catch {
    return value;
  }
}

export function formatToday(locale: string): string {
  try {
    return new Date().toLocaleDateString(locale === "es" ? "es-ES" : "en-GB", {
      weekday: "long",
      day: "numeric",
      month: "long",
    });
  } catch {
    return "";
  }
}

export function greetingKey(
  date = new Date(),
): "now.goodMorning" | "now.goodAfternoon" | "now.goodEvening" {
  const hour = date.getHours();
  if (hour < 12) return "now.goodMorning";
  if (hour < 18) return "now.goodAfternoon";
  return "now.goodEvening";
}

function isSameLocalDay(value: string, reference: Date): boolean {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return false;
  return (
    date.getFullYear() === reference.getFullYear() &&
    date.getMonth() === reference.getMonth() &&
    date.getDate() === reference.getDate()
  );
}

export function useTodayReminders(userId: string, workspaceId: string) {
  const { locale } = useI18n();
  const query = useQuery({
    queryKey: queryKeys.reminders(userId, workspaceId),
    queryFn: () => apiFetch<Reminder[]>(`${workspaceEndpoint(workspaceId)}/reminders`),
    retry: false,
  });
  const today = new Date();
  const reminders = (query.data ?? [])
    .filter(
      (reminder) =>
        reminder.status === "scheduled" && isSameLocalDay(reminder.remind_at, today),
    )
    .sort(
      (a, b) => new Date(a.remind_at).getTime() - new Date(b.remind_at).getTime(),
    )
    .map((reminder) => {
      const date = new Date(reminder.remind_at);
      const time = Number.isNaN(date.getTime())
        ? ""
        : date.toLocaleTimeString(locale === "es" ? "es-ES" : "en-GB", {
            hour: "2-digit",
            minute: "2-digit",
          });
      return { id: reminder.id, time, message: reminder.message };
    });
  return { reminders };
}

export function useSpaces(userId: string, workspaceId: string) {
  const query = useQuery({
    queryKey: queryKeys.spaces(userId, workspaceId),
    queryFn: () => apiFetch<Space[]>(`${workspaceEndpoint(workspaceId)}/spaces`),
    retry: false,
  });
  return query.data ?? [];
}

export function useCreateNote(userId: string, workspace: Workspace) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { t } = useI18n();
  const [error, setError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: () =>
      apiFetch<DocumentDetail>(documentsEndpoint(workspace.id), {
        method: "POST",
        body: JSON.stringify({ title: "" }),
      }),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspace.id],
      });
      await queryClient.invalidateQueries({
        queryKey: queryKeys.now(userId, workspace.id),
      });
      router.push(`/app/${workspace.id}/doc/${created.id}`);
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.problem.detail : t("docs.createFailed"));
    },
  });

  return {
    createNote: () => {
      setError(null);
      mutation.mutate();
    },
    creating: mutation.isPending,
    createError: error,
  };
}

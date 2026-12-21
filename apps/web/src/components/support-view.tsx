"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Help } from "@/components/help";
import { LegalFooter } from "@/components/legal-pages";
import { ApiError, apiFetch } from "@/lib/api-client";
import { workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

interface SupportMessage {
  id: string;
  author_role: "user" | "support";
  author_name: string;
  body: string;
  created_at: string;
}

interface SupportTicketSummary {
  id: string;
  subject: string;
  status: "open" | "answered" | "closed";
  created_at: string;
  updated_at: string;
  message_count: number;
}

interface SupportTicketDetail {
  ticket: SupportTicketSummary;
  messages: SupportMessage[];
}

function errorDetail(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.problem.detail || fallback : fallback;
}

function statusKey(status: string): "support.statusOpen" | "support.statusAnswered" | "support.statusClosed" {
  if (status === "answered") return "support.statusAnswered";
  if (status === "closed") return "support.statusClosed";
  return "support.statusOpen";
}

function formatTime(value: string, locale: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  try {
    return date.toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" });
  } catch {
    return value;
  }
}

export function SupportView({ userId, workspace }: { userId: string; workspace: Workspace }) {
  const { t, locale } = useI18n();
  const queryClient = useQueryClient();
  const base = `${workspaceEndpoint(workspace.id)}/support`;
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [reply, setReply] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const ticketsQuery = useQuery({
    queryKey: ["support-tickets", userId, workspace.id],
    queryFn: () => apiFetch<{ items: SupportTicketSummary[] }>(`${base}/tickets`),
  });
  const ticketQuery = useQuery({
    queryKey: ["support-ticket", userId, workspace.id, selectedId ?? "none"],
    queryFn: () => apiFetch<SupportTicketDetail>(`${base}/tickets/${selectedId}`),
    enabled: Boolean(selectedId),
  });

  async function refresh(ticketId?: string) {
    await queryClient.invalidateQueries({
      queryKey: ["support-tickets", userId, workspace.id],
    });
    if (ticketId) {
      await queryClient.invalidateQueries({
        queryKey: ["support-ticket", userId, workspace.id, ticketId],
      });
    }
  }

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<SupportTicketDetail>(`${base}/tickets`, {
        method: "POST",
        body: JSON.stringify({ subject: subject.trim(), body: body.trim() }),
      }),
    onSuccess: async (created) => {
      setError(null);
      setMessage(t("support.sent"));
      setSubject("");
      setBody("");
      setSelectedId(created.ticket.id);
      await refresh(created.ticket.id);
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("support.createFailed")));
    },
  });

  const replyMutation = useMutation({
    mutationFn: (ticketId: string) =>
      apiFetch<SupportTicketDetail>(`${base}/tickets/${ticketId}/messages`, {
        method: "POST",
        body: JSON.stringify({ body: reply.trim() }),
      }),
    onSuccess: async (_data, ticketId) => {
      setError(null);
      setReply("");
      await refresh(ticketId);
    },
    onError: async (err) => {
      setError(errorDetail(err, t("support.createFailed")));
      await refresh(selectedId ?? undefined);
    },
  });

  function onCreate(event: FormEvent) {
    event.preventDefault();
    if (!subject.trim() || !body.trim()) return;
    setError(null);
    setMessage(null);
    createMutation.mutate();
  }

  function onReply(event: FormEvent) {
    event.preventDefault();
    if (!selectedId || !reply.trim()) return;
    setError(null);
    replyMutation.mutate(selectedId);
  }

  const tickets = ticketsQuery.data?.items ?? [];
  const detail = ticketQuery.data;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-semibold">
          {t("support.title")}
          <Help helpKey="support.help" />
        </h1>
        <p className="mt-1 max-w-2xl text-sm text-muted-foreground">{t("support.subtitle")}</p>
      </div>

      {message ? (
        <p role="status" className="text-sm text-muted-foreground">
          {message}
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>{t("support.newTicket")}</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={onCreate} className="flex flex-col gap-3">
            <label className="flex flex-col gap-1 text-sm">
              <span>{t("support.subject")}</span>
              <Input
                aria-label={t("support.subject")}
                required
                maxLength={200}
                placeholder={t("support.subjectPlaceholder")}
                value={subject}
                onChange={(event) => setSubject(event.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span>{t("support.message")}</span>
              <Textarea
                aria-label={t("support.message")}
                required
                rows={4}
                maxLength={10000}
                placeholder={t("support.messagePlaceholder")}
                value={body}
                onChange={(event) => setBody(event.target.value)}
              />
            </label>
            <div>
              <Button type="submit" disabled={createMutation.isPending}>
                {createMutation.isPending ? t("support.sending") : t("support.send")}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[280px_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle>{t("support.myTickets")}</CardTitle>
          </CardHeader>
          <CardContent>
            {ticketsQuery.isLoading ? (
              <p role="status" className="text-sm text-muted-foreground">
                {t("common.loading")}
              </p>
            ) : null}
            {ticketsQuery.isError ? (
              <p role="alert" className="text-sm text-destructive">
                {t("support.loadFailed")}
              </p>
            ) : null}
            {!ticketsQuery.isLoading && tickets.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t("support.empty")}</p>
            ) : null}
            <ul className="flex flex-col gap-1">
              {tickets.map((ticket) => (
                <li key={ticket.id}>
                  <button
                    type="button"
                    aria-pressed={selectedId === ticket.id}
                    onClick={() => setSelectedId(ticket.id)}
                    className={
                      selectedId === ticket.id
                        ? "w-full rounded-md bg-accent px-2 py-1.5 text-left text-sm font-medium text-primary"
                        : "w-full rounded-md px-2 py-1.5 text-left text-sm text-muted-foreground hover:bg-muted"
                    }
                  >
                    <span className="block truncate">{ticket.subject}</span>
                    <span className="block text-xs text-muted-foreground">
                      {t(statusKey(ticket.status))} · {formatTime(ticket.updated_at, locale)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>
              {detail ? detail.ticket.subject : t("support.myTickets")}
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {!selectedId ? (
              <p className="text-sm text-muted-foreground">{t("support.selectTicket")}</p>
            ) : null}
            {selectedId && ticketQuery.isLoading ? (
              <p role="status" className="text-sm text-muted-foreground">
                {t("common.loading")}
              </p>
            ) : null}
            {selectedId && ticketQuery.isError ? (
              <p role="alert" className="text-sm text-destructive">
                {t("support.loadFailed")}
              </p>
            ) : null}
            {detail ? (
              <>
                <ul className="flex flex-col gap-3">
                  {detail.messages.map((item) => (
                    <li
                      key={item.id}
                      className={
                        item.author_role === "user"
                          ? "ml-auto max-w-[85%] rounded-2xl bg-primary px-3 py-2 text-sm text-primary-foreground"
                          : "max-w-[95%] rounded-2xl border border-border bg-card px-3 py-2 text-sm"
                      }
                    >
                      <p className="text-[11px] font-semibold uppercase tracking-wide opacity-70">
                        {item.author_role === "user"
                          ? item.author_name || t("support.you")
                          : `${t("support.supportTeam")}${item.author_name ? ` · ${item.author_name}` : ""}`}
                      </p>
                      <p className="whitespace-pre-wrap">{item.body}</p>
                      <p className="mt-1 text-[11px] opacity-60">
                        {formatTime(item.created_at, locale)}
                      </p>
                    </li>
                  ))}
                </ul>
                {detail.ticket.status === "closed" ? (
                  <p className="text-sm text-muted-foreground">{t("support.threadClosed")}</p>
                ) : (
                  <form onSubmit={onReply} className="flex flex-col gap-2 border-t border-border pt-3">
                    <Textarea
                      aria-label={t("support.reply")}
                      rows={3}
                      placeholder={t("support.replyPlaceholder")}
                      value={reply}
                      onChange={(event) => setReply(event.target.value)}
                    />
                    <div>
                      <Button type="submit" disabled={replyMutation.isPending || !reply.trim()}>
                        {replyMutation.isPending
                          ? t("support.sending")
                          : t("support.replySend")}
                      </Button>
                    </div>
                  </form>
                )}
              </>
            ) : null}
          </CardContent>
        </Card>
      </div>

      <LegalFooter supportHref={`/app/${workspace.id}/support`} />
    </div>
  );
}

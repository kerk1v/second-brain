"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { Help } from "@/components/help";
import { LanguageSelect } from "@/components/language-select";
import { ApiError, apiFetch } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/messages/en";

interface SupportMessage {
  id: string;
  author_role: "user" | "support";
  author_name: string;
  body: string;
  created_at: string;
}

interface AdminTicketSummary {
  id: string;
  subject: string;
  status: "open" | "answered" | "closed";
  created_at: string;
  updated_at: string;
  message_count: number;
  user_email: string | null;
  tenant_id: string | null;
  tenant_name: string | null;
}

interface AdminTicketDetail {
  ticket: AdminTicketSummary;
  messages: SupportMessage[];
}

const FILTERS: Array<{ value: string; key: MessageKey }> = [
  { value: "all", key: "adminSupport.filterAll" },
  { value: "open", key: "support.statusOpen" },
  { value: "answered", key: "support.statusAnswered" },
  { value: "closed", key: "support.statusClosed" },
];

function errorDetail(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.problem.detail || fallback : fallback;
}

function statusKey(status: string): MessageKey {
  if (status === "answered") return "support.statusAnswered";
  if (status === "closed") return "support.statusClosed";
  return "support.statusOpen";
}

export function AdminSupportView() {
  const { t, locale } = useI18n();
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [reply, setReply] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const listQuery = useQuery({
    queryKey: ["admin-support-tickets", filter],
    queryFn: () =>
      apiFetch<{ items: AdminTicketSummary[] }>(
        `/v1/admin/support/tickets?status=${filter}`,
      ),
  });
  const detailQuery = useQuery({
    queryKey: ["admin-support-ticket", selectedId ?? "none"],
    queryFn: () => apiFetch<AdminTicketDetail>(`/v1/admin/support/tickets/${selectedId}`),
    enabled: Boolean(selectedId),
  });

  async function refresh(ticketId?: string) {
    await queryClient.invalidateQueries({ queryKey: ["admin-support-tickets"] });
    if (ticketId) {
      await queryClient.invalidateQueries({
        queryKey: ["admin-support-ticket", ticketId],
      });
    }
  }

  const replyMutation = useMutation({
    mutationFn: (ticketId: string) =>
      apiFetch<AdminTicketDetail>(`/v1/admin/support/tickets/${ticketId}/replies`, {
        method: "POST",
        body: JSON.stringify({ body: reply.trim() }),
      }),
    onSuccess: async (_data, ticketId) => {
      setError(null);
      setReply("");
      setMessage(t("adminSupport.replySent"));
      await refresh(ticketId);
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("adminSupport.loadFailed")));
    },
  });

  const closeMutation = useMutation({
    mutationFn: (ticketId: string) =>
      apiFetch<AdminTicketDetail>(`/v1/admin/support/tickets/${ticketId}/close`, {
        method: "POST",
      }),
    onSuccess: async (_data, ticketId) => {
      setError(null);
      setMessage(t("adminSupport.closed"));
      await refresh(ticketId);
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("adminSupport.loadFailed")));
    },
  });

  function onReply(event: FormEvent) {
    event.preventDefault();
    if (!selectedId || !reply.trim()) return;
    setError(null);
    replyMutation.mutate(selectedId);
  }

  const tickets = listQuery.data?.items ?? [];
  const detail = detailQuery.data;

  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold">
            {t("adminSupport.title")}
            <Help helpKey="adminSupport.help" />
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">{t("adminSupport.subtitle")}</p>
        </div>
        <div className="flex items-center gap-3">
          <LanguageSelect />
          <Link
            href="/admin"
            className="text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            {t("adminSupport.backToAdmin")}
          </Link>
        </div>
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

      <div className="flex flex-wrap items-center gap-2 text-sm">
        <label className="flex items-center gap-2">
          <span className="text-muted-foreground">{t("adminSupport.filter")}</span>
          <select
            aria-label={t("adminSupport.filter")}
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
            className="h-8 rounded-md border border-border bg-card px-2 text-sm"
          >
            {FILTERS.map((item) => (
              <option key={item.value} value={item.value}>
                {t(item.key)}
              </option>
            ))}
          </select>
        </label>
        <span className="text-xs text-muted-foreground">
          {tickets.length} {t("adminSupport.title").toLowerCase()}
        </span>
      </div>

      <div className="grid gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle>{t("adminSupport.title")}</CardTitle>
          </CardHeader>
          <CardContent>
            {listQuery.isLoading ? (
              <p role="status" className="text-sm text-muted-foreground">
                {t("common.loading")}
              </p>
            ) : null}
            {listQuery.isError ? (
              <p role="alert" className="text-sm text-destructive">
                {t("adminSupport.loadFailed")}
              </p>
            ) : null}
            {!listQuery.isLoading && tickets.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t("adminSupport.empty")}</p>
            ) : null}
            <ul className="flex flex-col gap-1">
              {tickets.map((ticket) => (
                <li key={ticket.id}>
                  <button
                    type="button"
                    aria-pressed={selectedId === ticket.id}
                    onClick={() => {
                      setSelectedId(ticket.id);
                      setMessage(null);
                      setError(null);
                    }}
                    className={
                      selectedId === ticket.id
                        ? "w-full rounded-md bg-accent px-2 py-1.5 text-left text-sm text-primary"
                        : "w-full rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted"
                    }
                  >
                    <span className="block truncate font-medium">{ticket.subject}</span>
                    <span className="block truncate text-xs text-muted-foreground">
                      {ticket.user_email} · {ticket.tenant_name} · {t(statusKey(ticket.status))}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{detail ? detail.ticket.subject : t("adminSupport.title")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {!selectedId ? (
              <p className="text-sm text-muted-foreground">{t("support.selectTicket")}</p>
            ) : null}
            {selectedId && detailQuery.isLoading ? (
              <p role="status" className="text-sm text-muted-foreground">
                {t("common.loading")}
              </p>
            ) : null}
            {selectedId && detailQuery.isError ? (
              <p role="alert" className="text-sm text-destructive">
                {t("adminSupport.loadFailed")}
              </p>
            ) : null}
            {detail ? (
              <>
                <p className="text-xs text-muted-foreground">
                  {t("adminSupport.from")}: {detail.ticket.user_email} ·{" "}
                  {t("adminSupport.workspace")}: {detail.ticket.tenant_name} ·{" "}
                  {t(statusKey(detail.ticket.status))}
                </p>
                <ul className="flex flex-col gap-3">
                  {detail.messages.map((item) => (
                    <li
                      key={item.id}
                      className={
                        item.author_role === "support"
                          ? "ml-auto max-w-[85%] rounded-2xl bg-primary px-3 py-2 text-sm text-primary-foreground"
                          : "max-w-[95%] rounded-2xl border border-border bg-card px-3 py-2 text-sm"
                      }
                    >
                      <p className="text-[11px] font-semibold uppercase tracking-wide opacity-70">
                        {item.author_role === "support"
                          ? `${t("support.supportTeam")} · ${item.author_name}`
                          : item.author_name || t("support.you")}
                      </p>
                      <p className="whitespace-pre-wrap">{item.body}</p>
                      <p className="mt-1 text-[11px] opacity-60">
                        {new Date(item.created_at).toLocaleString(locale)}
                      </p>
                    </li>
                  ))}
                </ul>
                {detail.ticket.status === "closed" ? (
                  <p className="text-sm text-muted-foreground">{t("support.threadClosed")}</p>
                ) : (
                  <>
                    <form onSubmit={onReply} className="flex flex-col gap-2 border-t border-border pt-3">
                      <Textarea
                        aria-label={t("adminSupport.reply")}
                        rows={3}
                        placeholder={t("adminSupport.replyPlaceholder")}
                        value={reply}
                        onChange={(event) => setReply(event.target.value)}
                      />
                      <div className="flex flex-wrap items-center gap-2">
                        <Button type="submit" disabled={replyMutation.isPending || !reply.trim()}>
                          {replyMutation.isPending
                            ? t("support.sending")
                            : t("adminSupport.replySend")}
                        </Button>
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => closeMutation.mutate(detail.ticket.id)}
                          disabled={closeMutation.isPending}
                        >
                          {t("adminSupport.closeTicket")}
                        </Button>
                      </div>
                    </form>
                  </>
                )}
              </>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </main>
  );
}

"use client";
import { Help } from "@/components/help";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useMemo, useState, type FormEvent } from "react";
import { Plus, Send, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, apiFetch } from "@/lib/api-client";
import { documentsEndpoint, queryKeys, workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type {
  AIPendingAction,
  AIProvider,
  AIThreadDetail,
  AIThreadListResponse,
  AIThreadSummary,
  AICredential,
  DocumentListResponse,
  UserAISettings,
  Workspace,
  WorkspaceAISettings,
} from "@/lib/types";

type AssistantMode = "ask" | "chat" | "summarize" | "suggest";

interface AssistantViewProps {
  userId: string;
  workspace: Workspace;
}

function errorDetail(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.problem.detail || fallback : fallback;
}

function ActionCard({
  action,
  workspaceId,
  busy,
  onConfirm,
  onCancel,
}: {
  action: AIPendingAction;
  workspaceId: string;
  busy: boolean;
  onConfirm: (id: string) => void;
  onCancel: (id: string) => void;
}) {
  const { t } = useI18n();
  const preview = action.preview as Record<string, unknown>;
  const title =
    typeof preview.document_title === "string"
      ? preview.document_title
      : typeof preview.title === "string"
        ? preview.title
        : t("docs.untitled");
  const label =
    action.action_type === "create_note"
      ? t("assistant.actionsCreate", { title: preview.title ? String(preview.title) : title })
      : action.action_type === "update_note"
        ? t("assistant.actionsUpdate", { title })
        : t("assistant.actionsSuggest", { title });
  const changes = (preview.changes ?? {}) as Record<string, unknown>;
  const titleChange = (preview.title ?? changes.title ?? null) as
    | { from?: string; to?: string }
    | null;
  const tagsAdded = (changes.tags_added ?? []) as string[];
  const links = (changes.links ?? []) as string[];
  const nextSteps = (changes.next_steps ?? []) as string[];

  return (
    <li
      data-testid="assistant-action"
      className="rounded-xl border border-border bg-card p-3 text-sm"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-primary">
          {t("assistant.actions")}
        </span>
        {action.status !== "pending" ? (
          <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">
            {action.status === "applied"
              ? t("assistant.actionApplied")
              : action.status === "cancelled"
                ? t("assistant.actionCancelled")
                : action.status}
          </span>
        ) : null}
      </div>
      <p className="mt-1 font-medium">{label}</p>
      {action.action_type === "create_note" && typeof preview.content_preview === "string" ? (
        <pre className="mt-2 whitespace-pre-wrap rounded-md bg-muted p-2 text-xs text-muted-foreground">
          {preview.content_preview}
        </pre>
      ) : null}
      {titleChange && titleChange.to ? (
        <p className="mt-1 text-xs text-muted-foreground">
          {t("assistant.titleChange", {
            from: titleChange.from ?? "",
            to: titleChange.to,
          })}
        </p>
      ) : null}
      {tagsAdded.length > 0 ? (
        <p className="mt-1 text-xs text-muted-foreground">
          {t("assistant.tagsAdd", { tags: tagsAdded.join(", ") })}
        </p>
      ) : null}
      {links.length > 0 ? (
        <p className="mt-1 text-xs text-muted-foreground">
          {t("assistant.linksOnly", { links: links.join(", ") })}
        </p>
      ) : null}
      {nextSteps.length > 0 ? (
        <p className="mt-1 text-xs text-muted-foreground">
          {t("assistant.nextStepsOnly", { steps: nextSteps.join("; ") })}
        </p>
      ) : null}
      {action.action_type === "update_note" && preview.content_changed ? (
        <div className="mt-2 grid gap-2 md:grid-cols-2">
          <div>
            <p className="text-[11px] font-medium uppercase text-muted-foreground">
              {t("assistant.contentBefore")}
            </p>
            <pre className="mt-1 whitespace-pre-wrap rounded-md bg-muted p-2 text-xs text-muted-foreground">
              {String(preview.content_before_preview ?? "")}
            </pre>
          </div>
          <div>
            <p className="text-[11px] font-medium uppercase text-muted-foreground">
              {t("assistant.contentAfter")}
            </p>
            <pre className="mt-1 whitespace-pre-wrap rounded-md bg-muted p-2 text-xs">
              {String(preview.content_after_preview ?? "")}
            </pre>
          </div>
        </div>
      ) : null}
      {action.status === "pending" ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={() => onConfirm(action.id)} disabled={busy}>
            {busy ? t("assistant.confirming") : t("assistant.confirm")}
          </Button>
          <Button variant="outline" size="sm" onClick={() => onCancel(action.id)} disabled={busy}>
            {t("common.cancel")}
          </Button>
        </div>
      ) : null}
      {action.status === "applied" && action.result_document_id ? (
        <Link
          href={`/app/${workspaceId}/doc/${action.result_document_id}`}
          className="mt-2 inline-block text-xs font-medium text-primary underline-offset-4 hover:underline"
        >
          {t("assistant.openResult")}
        </Link>
      ) : null}
    </li>
  );
}

export function AssistantView({ userId, workspace }: AssistantViewProps) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const base = workspaceEndpoint(workspace.id);
  const canUse = workspace.role !== "viewer";

  const [selectedThreadId, setSelectedThreadId] = useState<string | null>(null);
  const [mode, setMode] = useState<AssistantMode>("ask");
  const [question, setQuestion] = useState("");
  const [documentId, setDocumentId] = useState("");
  const [providerChoice, setProviderChoice] = useState("");
  const [modelChoice, setModelChoice] = useState("");
  const [reasoningChoice, setReasoningChoice] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [streamingText, setStreamingText] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionBusyId, setActionBusyId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [summarySavedId, setSummarySavedId] = useState<string | null>(null);
  const [summaryError, setSummaryError] = useState<string | null>(null);

  const settingsQuery = useQuery({
    queryKey: queryKeys.aiSettings(userId, workspace.id),
    queryFn: () => apiFetch<WorkspaceAISettings>(`${base}/ai/settings`),
    enabled: canUse,
  });
  const userSettingsQuery = useQuery({
    queryKey: ["ai-user-settings", userId, workspace.id],
    queryFn: () => apiFetch<UserAISettings>(`${base}/ai/user-settings`),
    enabled: canUse,
  });
  const providersQuery = useQuery({
    queryKey: queryKeys.aiProviders(userId, workspace.id),
    queryFn: () => apiFetch<{ providers: AIProvider[] }>(`${base}/ai/providers`),
    enabled: canUse,
  });
  const credentialsQuery = useQuery({
    queryKey: queryKeys.aiCredentials(userId, workspace.id),
    queryFn: () => apiFetch<{ items: AICredential[] }>(`${base}/ai/credentials`),
    enabled: canUse,
  });
  const threadsQuery = useQuery({
    queryKey: queryKeys.aiThreads(userId, workspace.id),
    queryFn: () => apiFetch<AIThreadListResponse>(`${base}/ai/threads`),
    enabled: canUse,
  });
  const threadQuery = useQuery({
    queryKey: queryKeys.aiThread(userId, workspace.id, selectedThreadId ?? "none"),
    queryFn: () => apiFetch<AIThreadDetail>(`${base}/ai/threads/${selectedThreadId}`),
    enabled: canUse && Boolean(selectedThreadId),
  });
  const documentsQuery = useQuery({
    queryKey: queryKeys.documents(userId, workspace.id),
    queryFn: () =>
      apiFetch<DocumentListResponse>(`${documentsEndpoint(workspace.id)}?limit=100`),
    enabled: canUse && (mode === "summarize" || mode === "suggest"),
  });

  const chatProviders = useMemo(() => {
    const all = providersQuery.data?.providers ?? [];
    const configured = new Set(
      (credentialsQuery.data?.items ?? [])
        .filter((item) => item.status !== "invalid")
        .map((item) => item.provider),
    );
    return all.filter(
      (provider) =>
        provider.requires_credentials &&
        provider.capabilities.includes("chat") &&
        configured.has(provider.id),
    );
  }, [credentialsQuery.data, providersQuery.data]);

  const effectiveProvider = useMemo(() => {
    if (providerChoice && chatProviders.some((item) => item.id === providerChoice)) {
      return providerChoice;
    }
    const preferred = [
      userSettingsQuery.data?.default_provider,
      settingsQuery.data?.default_provider,
      chatProviders[0]?.id,
    ];
    for (const candidate of preferred) {
      if (candidate && chatProviders.some((item) => item.id === candidate)) return candidate;
    }
    return "";
  }, [
    providerChoice,
    chatProviders,
    settingsQuery.data?.default_provider,
    userSettingsQuery.data?.default_provider,
  ]);

  const providerSpec = chatProviders.find((item) => item.id === effectiveProvider) ?? null;
  const chatModels = useMemo(
    () =>
      (providerSpec?.models ?? []).filter((model) => model.capabilities.includes("chat")),
    [providerSpec],
  );
  const effectiveModel = useMemo(() => {
    const candidates = [
      modelChoice,
      effectiveProvider === userSettingsQuery.data?.default_provider
        ? userSettingsQuery.data?.default_model
        : null,
      effectiveProvider === settingsQuery.data?.default_provider
        ? settingsQuery.data?.default_model
        : null,
      providerSpec?.default_models?.chat,
      chatModels[0]?.model,
    ];
    for (const candidate of candidates) {
      if (candidate && chatModels.some((model) => model.model === candidate)) return candidate;
    }
    return "";
  }, [
    chatModels,
    effectiveProvider,
    modelChoice,
    providerSpec,
    settingsQuery.data?.default_model,
    settingsQuery.data?.default_provider,
    userSettingsQuery.data?.default_model,
    userSettingsQuery.data?.default_provider,
  ]);
  const modelSpec = chatModels.find((model) => model.model === effectiveModel) ?? null;
  const reasoningOptions = useMemo(
    () => modelSpec?.reasoning_efforts ?? [],
    [modelSpec],
  );
  const effectiveReasoning = useMemo(() => {
    const candidates = [
      reasoningChoice,
      effectiveModel && effectiveModel === userSettingsQuery.data?.default_model
        ? userSettingsQuery.data?.default_reasoning_effort
        : null,
      effectiveModel && effectiveModel === settingsQuery.data?.default_model
        ? settingsQuery.data?.default_reasoning_effort
        : null,
    ];
    for (const candidate of candidates) {
      if (candidate && reasoningOptions.includes(candidate)) return candidate;
    }
    return "";
  }, [
    effectiveModel,
    reasoningChoice,
    reasoningOptions,
    settingsQuery.data?.default_model,
    settingsQuery.data?.default_reasoning_effort,
    userSettingsQuery.data?.default_model,
    userSettingsQuery.data?.default_reasoning_effort,
  ]);

  const providerLabel = providerSpec?.label ?? effectiveProvider;

  function resetThread() {
    setSelectedThreadId(null);
    setError(null);
    setActionError(null);
  }

  async function refreshThread(threadId: string | null) {
    await queryClient.invalidateQueries({
      queryKey: queryKeys.aiThreads(userId, workspace.id),
    });
    if (threadId) {
      await queryClient.invalidateQueries({
        queryKey: queryKeys.aiThread(userId, workspace.id, threadId),
      });
    }
    await queryClient.invalidateQueries({
      queryKey: queryKeys.aiUsage(userId, workspace.id, "current"),
    });
  }

  const deleteMutation = useMutation({
    mutationFn: (threadId: string) =>
      apiFetch<void>(`${base}/ai/threads/${threadId}`, { method: "DELETE" }),
    onSuccess: async (_data, threadId) => {
      if (selectedThreadId === threadId) setSelectedThreadId(null);
      await queryClient.invalidateQueries({
        queryKey: queryKeys.aiThreads(userId, workspace.id),
      });
    },
    onError: (err) => setError(errorDetail(err, t("assistant.deleteFailed"))),
  });

  const confirmMutation = useMutation({
    mutationFn: (actionId: string) =>
      apiFetch(`${base}/ai/actions/${actionId}/confirm`, { method: "POST" }),
    onSuccess: async () => {
      setActionError(null);
      await refreshThread(selectedThreadId);
      await queryClient.invalidateQueries({
        queryKey: ["documents", userId, workspace.id],
      });
      await queryClient.invalidateQueries({
        queryKey: queryKeys.now(userId, workspace.id),
      });
    },
    onError: (err) => setActionError(errorDetail(err, t("assistant.actionFailed"))),
    onSettled: () => setActionBusyId(null),
  });

  const cancelMutation = useMutation({
    mutationFn: (actionId: string) =>
      apiFetch(`${base}/ai/actions/${actionId}/cancel`, { method: "POST" }),
    onSuccess: async () => {
      setActionError(null);
      await refreshThread(selectedThreadId);
    },
    onError: (err) => setActionError(errorDetail(err, t("assistant.actionFailed"))),
    onSettled: () => setActionBusyId(null),
  });

  const saveSummaryMutation = useMutation({
    mutationFn: ({ messageId, content }: { messageId: string; content: string }) =>
      apiFetch(`${base}/documents/${encodeURIComponent(documentId)}/summary`, {
        method: "POST",
        body: JSON.stringify({ summary: content }),
      }).then(() => messageId),
    onSuccess: async (messageId) => {
      setSummarySavedId(messageId);
      setSummaryError(null);
      await queryClient.invalidateQueries({
        queryKey: queryKeys.document(userId, workspace.id, documentId),
      });
    },
    onError: (err) => {
      setSummaryError(errorDetail(err, t("assistant.summarySaveFailed")));
    },
  });

  async function send() {
    const trimmed = question.trim();
    if ((mode === "ask" || mode === "chat") && !trimmed) {
      setError(t("assistant.needQuestion"));
      return;
    }
    if ((mode === "summarize" || mode === "suggest") && !documentId) {
      setError(t("assistant.needDocument"));
      return;
    }
    setError(null);
    setStreaming(true);
    setStreamingText("");
    let finalThreadId = selectedThreadId;
    try {
      const payload: Record<string, unknown> = {
        workspace_id: workspace.id,
        mode,
      };
      if (mode === "ask" || mode === "chat") payload.question = trimmed;
      if (selectedThreadId) payload.thread_id = selectedThreadId;
      if (documentId) payload.document_id = documentId;
      if (effectiveProvider) payload.provider = effectiveProvider;
      if (effectiveModel) payload.model = effectiveModel;
      if (effectiveReasoning) payload.reasoning_effort = effectiveReasoning;
      const response = await fetch("/api/assistant", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!response.ok) {
        let detail = t("assistant.failed");
        try {
          const problem = (await response.json()) as { detail?: string };
          if (problem.detail) detail = problem.detail;
        } catch {
          // keep the generic message
        }
        setError(detail);
        return;
      }
      const threadIdHeader = response.headers.get("x-assistant-thread-id");
      if (threadIdHeader) {
        finalThreadId = threadIdHeader;
        setSelectedThreadId(threadIdHeader);
      }
      let accumulated = "";
      const decoder = new TextDecoder();
      if (response.body) {
        const reader = response.body.getReader();
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          accumulated += decoder.decode(value, { stream: true });
          setStreamingText(accumulated);
        }
        accumulated += decoder.decode();
      } else {
        accumulated = await response.text();
      }
      setStreamingText(accumulated);
      setQuestion("");
      await refreshThread(finalThreadId);
    } catch {
      setError(t("assistant.failed"));
    } finally {
      setStreaming(false);
      setStreamingText(null);
      await refreshThread(finalThreadId);
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (streaming) return;
    void send();
  }

  if (workspace.role === "viewer") {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-2xl font-semibold">{t("assistant.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("assistant.membersOnly")}</p>
      </div>
    );
  }

  if (settingsQuery.isLoading) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-2xl font-semibold">{t("assistant.title")}</h1>
        <p role="status" className="text-sm text-muted-foreground">
          {t("common.loading")}
        </p>
      </div>
    );
  }
  if (settingsQuery.isError) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-2xl font-semibold">{t("assistant.title")}</h1>
        <p role="alert" className="text-sm text-destructive">
          {t("assistant.loadFailed")}
        </p>
      </div>
    );
  }
  if (!settingsQuery.data?.assistant_enabled) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-2xl font-semibold">{t("assistant.title")}</h1>
        <Card>
          <CardHeader>
            <CardTitle>{t("assistant.disabledTitle")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3 text-sm text-muted-foreground">
            <p>{t("assistant.disabledBody")}</p>
            <Link
              href={`/app/${workspace.id}/settings#ai`}
              className="w-fit font-medium text-primary underline-offset-4 hover:underline"
            >
              {t("assistant.disabledLink")}
            </Link>
          </CardContent>
        </Card>
      </div>
    );
  }
  if (userSettingsQuery.data?.assistant_opt_out) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-2xl font-semibold">{t("assistant.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("assistant.optedOut")}</p>
        <Link
          href={`/app/${workspace.id}/settings#ai`}
          className="w-fit text-sm font-medium text-primary underline-offset-4 hover:underline"
        >
          {t("assistant.disabledLink")}
        </Link>
      </div>
    );
  }
  if (!providersQuery.isLoading && !credentialsQuery.isLoading && chatProviders.length === 0) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-2xl font-semibold">{t("assistant.title")}</h1>
        <Card>
          <CardContent className="flex flex-col gap-3 pt-6 text-sm text-muted-foreground">
            <p>{t("assistant.noProvider")}</p>
            <Link
              href={`/app/${workspace.id}/settings#ai`}
              className="w-fit font-medium text-primary underline-offset-4 hover:underline"
            >
              {t("assistant.disabledLink")}
            </Link>
          </CardContent>
        </Card>
      </div>
    );
  }

  const threads: AIThreadSummary[] = threadsQuery.data?.items ?? [];
  const detail = threadQuery.data;
  const documents = documentsQuery.data?.items ?? [];

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("assistant.title")}</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted-foreground">{t("assistant.subtitle")}</p>
      </div>

      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
      {actionError ? (
        <p role="alert" className="text-sm text-destructive">
          {actionError}
        </p>
      ) : null}
      {summaryError ? (
        <p role="alert" className="text-sm text-destructive">
          {summaryError}
        </p>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[250px_minmax(0,1fr)]">
        <aside aria-label={t("assistant.threads")} className="flex flex-col gap-3">
          <Button variant="outline" onClick={resetThread} aria-pressed={!selectedThreadId}>
            <Plus aria-hidden="true" className="h-4 w-4" />
            {t("assistant.newThread")}
          </Button>
          {threadsQuery.isLoading ? (
            <p role="status" className="text-xs text-muted-foreground">
              {t("common.loading")}
            </p>
          ) : threads.length === 0 ? (
            <p className="text-xs text-muted-foreground">{t("assistant.noThreads")}</p>
          ) : (
            <ul className="flex flex-col gap-1">
              {threads.map((thread) => {
                const title = thread.title.trim() || t("assistant.untitledThread");
                const active = selectedThreadId === thread.id;
                return (
                  <li key={thread.id} className="flex items-center gap-1">
                    <button
                      type="button"
                      aria-pressed={active}
                      onClick={() => setSelectedThreadId(thread.id)}
                      className={
                        active
                          ? "min-w-0 flex-1 truncate rounded-md bg-accent px-2 py-1.5 text-left text-sm font-medium text-primary"
                          : "min-w-0 flex-1 truncate rounded-md px-2 py-1.5 text-left text-sm text-muted-foreground hover:bg-muted"
                      }
                    >
                      {title}
                    </button>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t("assistant.deleteThreadNamed", { title })}
                      onClick={() => deleteMutation.mutate(thread.id)}
                      disabled={deleteMutation.isPending}
                    >
                      <Trash2 aria-hidden="true" className="h-4 w-4" />
                    </Button>
                  </li>
                );
              })}
            </ul>
          )}
        </aside>

        <section className="flex min-w-0 flex-col gap-4">
          <Card>
            <CardContent className="flex flex-col gap-4 pt-6">
              <div className="flex flex-wrap items-end gap-4">
                <div className="flex flex-col gap-1 text-sm">
                  <span id="assistant-mode-label">{t("assistant.mode")}</span>
                  <div
                    role="group"
                    aria-labelledby="assistant-mode-label"
                    className="flex flex-wrap gap-1"
                  >
                    {(["ask", "chat", "summarize", "suggest"] as const).map((item) => (
                      <Button
                        key={item}
                        variant={mode === item ? "default" : "outline"}
                        size="sm"
                        aria-pressed={mode === item}
                        onClick={() => setMode(item)}
                      >
                        {t(
                          item === "ask"
                            ? "assistant.modeAsk"
                            : item === "chat"
                              ? "assistant.modeChat"
                              : item === "summarize"
                                ? "assistant.modeSummarize"
                                : "assistant.modeSuggest",
                        )}
                      </Button>
                    ))}
                  </div>
                </div>
                <span className="inline-flex items-start gap-1">
<label className="flex flex-col gap-1 text-sm">
                  <span>{t("assistant.provider")}</span>
                  <select
                    aria-label={t("assistant.provider")}
                    value={effectiveProvider}
                    onChange={(event) => {
                      setProviderChoice(event.target.value);
                      setModelChoice("");
                      setReasoningChoice("");
                    }}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    {chatProviders.map((provider) => (
                      <option key={provider.id} value={provider.id}>
                        {provider.label}
                      </option>
                    ))}
                  </select>
                </label>
                <Help helpKey="help.assistantProvider" />
                </span>
                <span className="inline-flex items-start gap-1">
<label className="flex flex-col gap-1 text-sm">
                  <span>{t("assistant.model")}</span>
                  <select
                    aria-label={t("assistant.model")}
                    value={effectiveModel}
                    onChange={(event) => {
                      setModelChoice(event.target.value);
                      setReasoningChoice("");
                    }}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    {chatModels.map((model) => (
                      <option key={model.model} value={model.model}>
                        {model.model}
                      </option>
                    ))}
                  </select>
                </label>
                <Help helpKey="help.assistantModel" />
                </span>
                <span className="inline-flex items-start gap-1">
<label className="flex flex-col gap-1 text-sm">
                  <span>{t("assistant.reasoning")}</span>
                  <select
                    aria-label={t("assistant.reasoning")}
                    value={effectiveReasoning}
                    onChange={(event) => setReasoningChoice(event.target.value)}
                    disabled={reasoningOptions.length === 0}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    <option value="">{t("assistant.reasoningDefault")}</option>
                    {reasoningOptions.map((effort) => (
                      <option key={effort} value={effort}>
                        {effort}
                      </option>
                    ))}
                  </select>
                </label>
                <Help helpKey="help.assistantReasoning" />
                </span>
                {mode === "summarize" || mode === "suggest" ? (
                  <label className="flex flex-col gap-1 text-sm">
                    <span>{t("assistant.note")}</span>
                    <select
                      aria-label={t("assistant.note")}
                      value={documentId}
                      onChange={(event) => setDocumentId(event.target.value)}
                      className="h-9 min-w-[12rem] rounded-md border border-border bg-card px-2 text-sm"
                    >
                      <option value="">{t("assistant.chooseNote")}</option>
                      {documents.map((doc) => (
                        <option key={doc.id} value={doc.id}>
                          {doc.title.trim() || t("docs.untitled")}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}
              </div>
              <p className="text-xs text-muted-foreground">
                {providerLabel
                  ? t("assistant.disclosure", { provider: providerLabel })
                  : t("assistant.disclosureUnknown")}{" "}
                {t("assistant.notice")}
              </p>
            </CardContent>
          </Card>

          {selectedThreadId && threadQuery.isLoading ? (
            <p role="status" className="text-sm text-muted-foreground">
              {t("assistant.loadingThread")}
            </p>
          ) : null}
          {selectedThreadId && threadQuery.isError ? (
            <p role="alert" className="text-sm text-destructive">
              {t("assistant.threadLoadFailed")}
            </p>
          ) : null}
          {detail && detail.messages.length === 0 && streamingText === null ? (
            <p className="text-sm text-muted-foreground">{t("assistant.empty")}</p>
          ) : null}
          {detail && detail.messages.length > 0 ? (
            <ol className="flex flex-col gap-3">
              {detail.messages.map((message) => (
                <li
                  key={message.id}
                  data-testid={`assistant-message-${message.role}`}
                  className={
                    message.role === "user"
                      ? "ml-auto max-w-[85%] rounded-2xl bg-primary px-4 py-2.5 text-sm text-primary-foreground"
                      : "max-w-[95%] rounded-2xl border border-border bg-card px-4 py-3 text-sm"
                  }
                >
                  <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide opacity-70">
                    {message.role === "user" ? t("assistant.you") : t("assistant.assistant")}
                  </p>
                  <p className="whitespace-pre-wrap">{message.content}</p>
                  {message.role === "assistant" && message.citations.length > 0 ? (
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                      <span className="text-muted-foreground">{t("assistant.citations")}:</span>
                      {message.citations.map((citation) => (
                        <Link
                          key={`${message.id}-${citation.index}`}
                          href={`/app/${workspace.id}/doc/${citation.document_id}`}
                          className="rounded-md bg-muted px-2 py-0.5 text-primary underline-offset-4 hover:underline"
                        >
                          [{citation.index}] {citation.title || t("docs.untitled")}
                        </Link>
                      ))}
                    </div>
                  ) : null}
                  {message.role === "assistant" &&
                  message.mode === "summarize" &&
                  documentId &&
                  workspace.role !== "viewer" ? (
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() =>
                          saveSummaryMutation.mutate({
                            messageId: message.id,
                            content: message.content,
                          })
                        }
                        disabled={saveSummaryMutation.isPending}
                      >
                        {t("assistant.saveAsSummary")}
                      </Button>
                      {summarySavedId === message.id ? (
                        <span role="status" className="text-xs text-muted-foreground">
                          {t("assistant.summarySaved")}
                        </span>
                      ) : null}
                    </div>
                  ) : null}
                  {message.role === "assistant" && message.provider && message.model ? (
                    <p className="mt-1 text-[11px] text-muted-foreground">
                      {t("assistant.usedModel", {
                        provider: message.provider,
                        model: message.model,
                      })}
                      {message.reasoning_effort ? ` · ${message.reasoning_effort}` : ""}
                    </p>
                  ) : null}
                </li>
              ))}
            </ol>
          ) : null}

          {streaming || streamingText !== null ? (
            <div
              role="status"
              className="max-w-[95%] rounded-2xl border border-dashed border-border bg-card px-4 py-3 text-sm"
            >
              <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                {streaming ? t("assistant.streaming") : t("assistant.assistant")}
              </p>
              <p className="whitespace-pre-wrap">{streamingText ?? ""}</p>
            </div>
          ) : null}

          {detail && detail.pending_actions.length > 0 ? (
            <section aria-label={t("assistant.actions")} className="flex flex-col gap-2">
              <h2 className="text-sm font-semibold">{t("assistant.actions")}</h2>
              <p className="text-xs text-muted-foreground">{t("assistant.confirmHint")}</p>
              <ul className="flex flex-col gap-2">
                {detail.pending_actions.map((action) => (
                  <ActionCard
                    key={action.id}
                    action={action}
                    workspaceId={workspace.id}
                    busy={actionBusyId === action.id}
                    onConfirm={(id) => {
                      setActionError(null);
                      setActionBusyId(id);
                      confirmMutation.mutate(id);
                    }}
                    onCancel={(id) => {
                      setActionError(null);
                      setActionBusyId(id);
                      cancelMutation.mutate(id);
                    }}
                  />
                ))}
              </ul>
            </section>
          ) : null}

          <Card>
            <CardContent className="pt-6">
              <form onSubmit={onSubmit} className="flex flex-col gap-3">
                {mode === "summarize" || mode === "suggest" ? (
                  <p className="text-sm text-muted-foreground">
                    {mode === "summarize"
                      ? t("assistant.summarizePrompt")
                      : t("assistant.suggestPrompt")}
                  </p>
                ) : (
                  <span className="inline-flex items-start gap-1">
<label className="flex flex-col gap-1 text-sm">
                    <span>{t("assistant.question")}</span>
                    <Textarea
                      aria-label={t("assistant.question")}
                      value={question}
                      onChange={(event) => setQuestion(event.target.value)}
                      placeholder={
                        mode === "chat"
                          ? t("assistant.placeholderChat")
                          : t("assistant.placeholderAsk")
                      }
                      rows={3}
                    />
                  </label>
                  <Help helpKey="help.assistantQuestion" />
                  </span>
                )}
                <div className="flex flex-wrap items-center gap-3">
                  <Button type="submit" disabled={streaming}>
                    <Send aria-hidden="true" className="h-4 w-4" />
                    {streaming
                      ? t("assistant.sending")
                      : mode === "summarize"
                        ? t("assistant.summarizeAction")
                        : mode === "suggest"
                          ? t("assistant.suggestAction")
                          : t("assistant.send")}
                  </Button>
                  <span className="text-xs text-muted-foreground">
                    {t("assistant.setupNotice")}
                  </span>
                </div>
              </form>
            </CardContent>
          </Card>
        </section>
      </div>
    </div>
  );
}

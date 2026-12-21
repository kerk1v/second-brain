"use client";
import { Help } from "@/components/help";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiError, apiFetch } from "@/lib/api-client";
import { queryKeys, workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type {
  AICredential,
  AIProvider,
  AIUsageResponse,
  AIUsageSummary,
  UserAISettings,
  Workspace,
  WorkspaceAISettings,
} from "@/lib/types";

interface AISettingsProps {
  userId: string;
  workspace: Workspace;
}

function formatUsd(value: number, locale: string): string {
  try {
    return new Intl.NumberFormat(locale === "es" ? "es-ES" : "en-US", {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: 6,
    }).format(value);
  } catch {
    return `$${value}`;
  }
}

function errorDetail(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    return error.problem.detail || fallback;
  }
  return fallback;
}

export function AISettings({ userId, workspace }: AISettingsProps) {
  const { t, locale } = useI18n();
  const queryClient = useQueryClient();
  const base = workspaceEndpoint(workspace.id);
  const canAdmin = workspace.role === "owner" || workspace.role === "admin";

  const providersQuery = useQuery({
    queryKey: queryKeys.aiProviders(userId, workspace.id),
    queryFn: () => apiFetch<{ providers: AIProvider[] }>(`${base}/ai/providers`),
  });
  const credentialsQuery = useQuery({
    queryKey: queryKeys.aiCredentials(userId, workspace.id),
    queryFn: () => apiFetch<{ items: AICredential[] }>(`${base}/ai/credentials`),
  });
  const settingsQuery = useQuery({
    queryKey: queryKeys.aiSettings(userId, workspace.id),
    queryFn: () => apiFetch<WorkspaceAISettings>(`${base}/ai/settings`),
  });
  const userSettingsQuery = useQuery({
    queryKey: ["ai-user-settings", userId, workspace.id],
    queryFn: () => apiFetch<UserAISettings>(`${base}/ai/user-settings`),
  });
  const usageQuery = useQuery({
    queryKey: queryKeys.aiUsage(userId, workspace.id, "current"),
    queryFn: () => apiFetch<AIUsageResponse>(`${base}/ai/usage`),
  });

  const providers = useMemo(
    () => providersQuery.data?.providers ?? [],
    [providersQuery.data],
  );
  const providerLabel = useMemo(() => {
    const map = new Map<string, string>();
    for (const provider of providers) map.set(provider.id, provider.label);
    return map;
  }, [providers]);

  const [settingsLoaded, setSettingsLoaded] = useState(false);
  const [semanticEnabled, setSemanticEnabled] = useState(false);
  const [embeddingProvider, setEmbeddingProvider] = useState("local");
  const [embeddingModel, setEmbeddingModel] = useState("");
  const [rerankEnabled, setRerankEnabled] = useState(false);
  const [rerankProvider, setRerankProvider] = useState("local");
  const [rerankModel, setRerankModel] = useState("");
  const [allowPersonal, setAllowPersonal] = useState(true);
  const [assistantEnabled, setAssistantEnabled] = useState(false);
  const [assistantDefaultProvider, setAssistantDefaultProvider] = useState("");
  const [assistantDefaultModel, setAssistantDefaultModel] = useState("");
  const [assistantDefaultReasoning, setAssistantDefaultReasoning] = useState("");
  const [monthlyBudget, setMonthlyBudget] = useState("");
  const [softPercent, setSoftPercent] = useState("80");
  const [settingsMessage, setSettingsMessage] = useState<string | null>(null);
  const [settingsError, setSettingsError] = useState<string | null>(null);

  const [credentialProvider, setCredentialProvider] = useState("openai");
  const [credentialScope, setCredentialScope] = useState<"tenant" | "user">("user");
  const [credentialLabel, setCredentialLabel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [defaultModel, setDefaultModel] = useState("");
  const [reasoningEffort, setReasoningEffort] = useState("");
  const [credentialMessage, setCredentialMessage] = useState<string | null>(null);
  const [credentialError, setCredentialError] = useState<string | null>(null);
  const [personalBudget, setPersonalBudget] = useState("");
  const [budgetMessage, setBudgetMessage] = useState<string | null>(null);
  const [userDefaultsLoaded, setUserDefaultsLoaded] = useState(false);
  const [userDefaultProvider, setUserDefaultProvider] = useState("");
  const [userDefaultModel, setUserDefaultModel] = useState("");
  const [userDefaultReasoning, setUserDefaultReasoning] = useState("");
  const [assistantOptOut, setAssistantOptOut] = useState(false);

  useEffect(() => {
    if (settingsQuery.data && !settingsLoaded) {
      const data = settingsQuery.data;
      // One-time form hydration from the settings query result.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setSemanticEnabled(data.semantic_enabled);
      setEmbeddingProvider(data.embedding_provider ?? "local");
      setEmbeddingModel(data.embedding_model ?? "");
      setRerankEnabled(data.rerank_enabled);
      setRerankProvider(data.rerank_provider ?? "local");
      setRerankModel(data.rerank_model ?? "");
      setAllowPersonal(data.allow_personal_credentials);
      setAssistantEnabled(Boolean(data.assistant_enabled));
      setAssistantDefaultProvider(data.default_provider ?? "");
      setAssistantDefaultModel(data.default_model ?? "");
      setAssistantDefaultReasoning(data.default_reasoning_effort ?? "");
      setMonthlyBudget(
        data.monthly_budget_usd !== null && data.monthly_budget_usd !== undefined
          ? String(data.monthly_budget_usd)
          : "",
      );
      setSoftPercent(String(data.soft_warning_percent));
      setPersonalBudget(
        data.user_monthly_budget_usd !== null && data.user_monthly_budget_usd !== undefined
          ? String(data.user_monthly_budget_usd)
          : "",
      );
      setSettingsLoaded(true);
    }
  }, [settingsQuery.data, settingsLoaded]);

  useEffect(() => {
    if (userSettingsQuery.data && !userDefaultsLoaded) {
      const data = userSettingsQuery.data;
      // One-time form hydration from the user AI settings query result.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setUserDefaultProvider(data.default_provider ?? "");
      setUserDefaultModel(data.default_model ?? "");
      setUserDefaultReasoning(data.default_reasoning_effort ?? "");
      setAssistantOptOut(Boolean(data.assistant_opt_out));
      setUserDefaultsLoaded(true);
    }
  }, [userSettingsQuery.data, userDefaultsLoaded]);

  const credentialedProviders = providers.filter((p) => p.requires_credentials);
  const chatProviders = providers.filter(
    (p) => p.requires_credentials && p.capabilities.includes("chat"),
  );
  const assistantProviderSpec = chatProviders.find(
    (p) => p.id === assistantDefaultProvider,
  );
  const assistantModels =
    assistantProviderSpec?.models.filter((m) => m.capabilities.includes("chat")) ?? [];
  const assistantModelSpec = assistantModels.find(
    (m) => m.model === assistantDefaultModel,
  );
  const userProviderSpec = chatProviders.find((p) => p.id === userDefaultProvider);
  const userModels =
    userProviderSpec?.models.filter((m) => m.capabilities.includes("chat")) ?? [];
  const userModelSpec = userModels.find((m) => m.model === userDefaultModel);
  const embeddingProviders = providers.filter((p) => p.capabilities.includes("embeddings"));
  const rerankProviders = providers.filter((p) => p.capabilities.includes("rerank"));
  const embeddingModels =
    embeddingProviders
      .find((p) => p.id === embeddingProvider)
      ?.models.filter((m) => m.capabilities.includes("embeddings")) ?? [];
  const rerankModels =
    rerankProviders
      .find((p) => p.id === rerankProvider)
      ?.models.filter((m) => m.capabilities.includes("rerank")) ?? [];

  const selectedCredentialProvider = credentialedProviders.find(
    (p) => p.id === credentialProvider,
  );
  const selectedDefaultModel = selectedCredentialProvider?.models.find(
    (m) => m.model === defaultModel,
  );

  function invalidateAI() {
    void queryClient.invalidateQueries({ queryKey: ["ai-settings", userId, workspace.id] });
    void queryClient.invalidateQueries({ queryKey: ["ai-credentials", userId, workspace.id] });
    void queryClient.invalidateQueries({ queryKey: ["ai-usage", userId, workspace.id] });
    void queryClient.invalidateQueries({
      queryKey: ["ai-user-settings", userId, workspace.id],
    });
    void queryClient.invalidateQueries({
      queryKey: ["ai-threads", userId, workspace.id],
    });
  }

  const saveSettingsMutation = useMutation({
    mutationFn: () =>
      apiFetch<WorkspaceAISettings>(`${base}/ai/settings`, {
        method: "PATCH",
        body: JSON.stringify({
          semantic_enabled: semanticEnabled,
          embedding_provider: semanticEnabled ? embeddingProvider : embeddingProvider || null,
          embedding_model: semanticEnabled ? embeddingModel : embeddingModel || null,
          rerank_enabled: rerankEnabled,
          rerank_provider: rerankProvider || null,
          rerank_model: rerankModel || null,
          allow_personal_credentials: allowPersonal,
          assistant_enabled: assistantEnabled,
          default_provider: assistantDefaultProvider || null,
          default_model: assistantDefaultModel || null,
          default_reasoning_effort: assistantDefaultReasoning || null,
          monthly_budget_usd: monthlyBudget.trim() === "" ? null : Number(monthlyBudget),
          soft_warning_percent: Number(softPercent),
        }),
      }),
    onSuccess: () => {
      setSettingsError(null);
      setSettingsMessage(t("ai.settingsSaved"));
      invalidateAI();
      void settingsQuery.refetch();
    },
    onError: (error) => {
      setSettingsMessage(null);
      setSettingsError(errorDetail(error, t("ai.settingsFailed")));
    },
  });

  const backfillMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ status: string }>(`${base}/ai/semantic/backfill`, { method: "POST" }),
    onSuccess: () => {
      setSettingsError(null);
      setSettingsMessage(t("ai.backfillQueued"));
    },
    onError: (error) => {
      setSettingsMessage(null);
      setSettingsError(errorDetail(error, t("ai.settingsFailed")));
    },
  });

  const reindexMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ status: string }>(`${base}/search/reindex`, { method: "POST" }),
    onSuccess: () => {
      setSettingsError(null);
      setSettingsMessage(t("ai.reindexQueued"));
    },
    onError: (error) => {
      setSettingsMessage(null);
      setSettingsError(errorDetail(error, t("ai.settingsFailed")));
    },
  });

  const addCredentialMutation = useMutation({
    mutationFn: () =>
      apiFetch<AICredential>(`${base}/ai/credentials`, {
        method: "POST",
        body: JSON.stringify({
          provider: credentialProvider,
          api_key: apiKey,
          scope: canAdmin ? credentialScope : "user",
          label: credentialLabel,
          default_model: defaultModel || null,
          default_reasoning_effort: reasoningEffort || null,
        }),
      }),
    onSuccess: () => {
      setCredentialError(null);
      setCredentialMessage(t("ai.credentialAdded"));
      setApiKey("");
      setCredentialLabel("");
      invalidateAI();
    },
    onError: (error) => {
      setCredentialMessage(null);
      setCredentialError(errorDetail(error, t("ai.credentialFailed")));
    },
  });

  const verifyMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<{ status: string }>(`${base}/ai/credentials/${id}/verify`, {
        method: "POST",
      }),
    onSuccess: () => {
      setCredentialError(null);
      setCredentialMessage(t("ai.verified"));
      invalidateAI();
    },
    onError: (error) => {
      setCredentialMessage(null);
      setCredentialError(errorDetail(error, t("ai.verifyFailed")));
      invalidateAI();
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<void>(`${base}/ai/credentials/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setCredentialError(null);
      setCredentialMessage(t("ai.credentialDeleted"));
      invalidateAI();
    },
    onError: (error) => {
      setCredentialMessage(null);
      setCredentialError(errorDetail(error, t("ai.credentialFailed")));
    },
  });

  const budgetMutation = useMutation({
    mutationFn: () =>
      apiFetch<UserAISettings>(`${base}/ai/user-settings`, {
        method: "PATCH",
        body: JSON.stringify({
          monthly_budget_usd: personalBudget.trim() === "" ? null : Number(personalBudget),
          default_provider: userDefaultProvider || null,
          default_model: userDefaultModel || null,
          default_reasoning_effort: userDefaultReasoning || null,
          assistant_opt_out: assistantOptOut,
        }),
      }),
    onSuccess: () => {
      setBudgetMessage(t("ai.budgetSaved"));
      invalidateAI();
      void settingsQuery.refetch();
      void userSettingsQuery.refetch();
    },
    onError: (error) => {
      setBudgetMessage(errorDetail(error, t("ai.settingsFailed")));
    },
  });

  function onSaveSettings(event: FormEvent) {
    event.preventDefault();
    saveSettingsMutation.mutate();
  }

  function onAddCredential(event: FormEvent) {
    event.preventDefault();
    addCredentialMutation.mutate();
  }

  function usageBlock(summary: AIUsageSummary, label: string) {
    return (
      <div className="rounded-md border border-border p-3">
        <h3 className="text-sm font-medium">{label}</h3>
        <p className="mt-1 text-sm">
          {t("ai.requests")}: {summary.requests} · {t("ai.tokens")}: {summary.total_tokens} ·{" "}
          {t("ai.cost")}: {formatUsd(summary.estimated_cost, locale)} {summary.currency}
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          {t("ai.budget")}:{" "}
          {summary.budget.monthly_budget_usd !== null
            ? t("ai.spendOf", {
                spent: summary.budget.spent_usd.toFixed(4),
                budget: summary.budget.monthly_budget_usd,
              })
            : t("ai.noBudget")}
        </p>
        {summary.budget.hard_cap_reached ? (
          <p role="alert" className="mt-1 text-xs text-destructive">
            {t("ai.hardCap")}
          </p>
        ) : summary.budget.soft_limit_reached ? (
          <p role="status" className="mt-1 text-xs text-muted-foreground">
            {t("ai.softWarning")}
          </p>
        ) : null}
        {summary.by_model.length > 0 ? (
          <div className="mt-2">
            <p className="text-xs font-medium">{t("ai.byModel")}</p>
            <ul className="text-xs text-muted-foreground">
              {summary.by_model.map((item) => (
                <li key={`${item.provider}-${item.model}`}>
                  {item.provider}/{item.model}: {item.requests} · {item.total_tokens} ·{" "}
                  {formatUsd(item.estimated_cost, locale)}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {summary.by_feature.length > 0 ? (
          <div className="mt-2">
            <p className="text-xs font-medium">{t("ai.byFeature")}</p>
            <ul className="text-xs text-muted-foreground">
              {summary.by_feature.map((item) => (
                <li key={item.feature}>
                  {item.feature}: {item.requests} · {item.total_tokens} ·{" "}
                  {formatUsd(item.estimated_cost, locale)}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>
    );
  }

  if (providersQuery.isLoading || settingsQuery.isLoading || usageQuery.isLoading) {
    return (
      <section aria-labelledby="ai-settings-title" className="flex flex-col gap-4">
        <h2 id="ai-settings-title" className="text-xl font-semibold">
          {t("ai.title")}
        </h2>
        <p role="status" className="text-sm text-muted-foreground">
          {t("ai.loading")}
        </p>
      </section>
    );
  }

  return (
    <section aria-labelledby="ai-settings-title" className="flex flex-col gap-6">
      <div>
        <h2 id="ai-settings-title" className="text-xl font-semibold">
          {t("ai.title")}
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">{t("ai.description")}</p>
      </div>

      {usageQuery.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {t("ai.loadFailed")}
        </p>
      ) : null}
      {usageQuery.data ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("ai.usage")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {usageBlock(usageQuery.data.user, t("ai.usageUser"))}
            {usageQuery.data.workspace
              ? usageBlock(usageQuery.data.workspace, t("ai.usageWorkspace"))
              : null}
            <p className="text-xs text-muted-foreground">{t("ai.estimatedNote")}</p>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
          {t("ai.credentials")}
          <Help helpKey="help.aiProviders" />
        </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <p className="text-xs text-muted-foreground">{t("ai.credentialsNote")}</p>
          {credentialsQuery.data && credentialsQuery.data.items.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("ai.noCredentials")}</p>
          ) : null}
          <ul className="flex flex-col divide-y divide-border">
            {(credentialsQuery.data?.items ?? []).map((credential) => (
              <li
                key={credential.id}
                className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm"
              >
                <div className="flex flex-col">
                  <span>
                    {providerLabel.get(credential.provider) ?? credential.provider}
                    {credential.label ? ` — ${credential.label}` : ""} ·{" "}
                    {credential.scope === "tenant" ? t("ai.scopeTenant") : t("ai.scopeUser")}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {credential.credential_hint} · {credential.status}
                    {credential.last_verified_at ? ` · ${credential.last_verified_at}` : ""}
                  </span>
                </div>
                {credential.scope === "user" || canAdmin ? (
                  <div className="flex gap-2">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => verifyMutation.mutate(credential.id)}
                      disabled={verifyMutation.isPending}
                    >
                      {t("ai.verify")}
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => deleteMutation.mutate(credential.id)}
                      disabled={deleteMutation.isPending}
                    >
                      {t("ai.delete")}
                    </Button>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
          <form onSubmit={onAddCredential} className="flex flex-col gap-3">
            <div className="flex flex-wrap gap-3">
              <label className="flex flex-col gap-1 text-sm">
                <span>{t("ai.provider")}</span>
                <select
                  aria-label={t("ai.provider")}
                  value={credentialProvider}
                  onChange={(event) => {
                    const next = event.target.value;
                    setCredentialProvider(next);
                    const spec = credentialedProviders.find((p) => p.id === next);
                    const preferred =
                      spec?.default_models.chat ??
                      spec?.models[0]?.model ??
                      "";
                    setDefaultModel(preferred);
                    setReasoningEffort("");
                  }}
                  className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                >
                  {credentialedProviders.map((provider) => (
                    <option key={provider.id} value={provider.id}>
                      {provider.label}
                    </option>
                  ))}
                </select>
              </label>
              {canAdmin ? (
                <label className="flex flex-col gap-1 text-sm">
                  <span>{t("ai.scope")}</span>
                  <select
                    aria-label={t("ai.scope")}
                    value={credentialScope}
                    onChange={(event) =>
                      setCredentialScope(event.target.value as "tenant" | "user")
                    }
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    <option value="user">{t("ai.scopeUser")}</option>
                    <option value="tenant">{t("ai.scopeTenant")}</option>
                  </select>
                </label>
              ) : null}
              <label className="flex flex-col gap-1 text-sm">
                <span>{t("ai.label")}</span>
                <Input
                  value={credentialLabel}
                  onChange={(event) => setCredentialLabel(event.target.value)}
                  className="w-40"
                />
              </label>
              <label className="flex flex-col gap-1 text-sm">
                <span>{t("ai.apiKey")}</span>
                <Input
                  type="password"
                  value={apiKey}
                  onChange={(event) => setApiKey(event.target.value)}
                  required
                  minLength={8}
                  autoComplete="off"
                  className="w-56"
                />
              </label>
              <label className="flex flex-col gap-1 text-sm">
                <span>{t("ai.defaultModel")}</span>
                <select
                  aria-label={t("ai.defaultModel")}
                  value={defaultModel}
                  onChange={(event) => {
                    setDefaultModel(event.target.value);
                    setReasoningEffort("");
                  }}
                  className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                >
                  <option value="">{t("ai.none")}</option>
                  {(selectedCredentialProvider?.models ?? []).map((model) => (
                    <option key={model.model} value={model.model}>
                      {model.model}
                    </option>
                  ))}
                </select>
              </label>
              {selectedDefaultModel && selectedDefaultModel.reasoning_efforts.length > 0 ? (
                <label className="flex flex-col gap-1 text-sm">
                  <span>{t("ai.defaultReasoning")}</span>
                  <select
                    aria-label={t("ai.defaultReasoning")}
                    value={reasoningEffort}
                    onChange={(event) => setReasoningEffort(event.target.value)}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    <option value="">{t("ai.none")}</option>
                    {selectedDefaultModel.reasoning_efforts.map((effort) => (
                      <option key={effort} value={effort}>
                        {effort}
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}
            </div>
            <div className="flex items-center gap-3">
              <Button type="submit" disabled={addCredentialMutation.isPending || !apiKey}>
                {t("ai.addCredential")}
              </Button>
            </div>
          </form>
          {credentialMessage ? (
            <p role="status" className="text-sm text-muted-foreground">
              {credentialMessage}
            </p>
          ) : null}
          {credentialError ? (
            <p role="alert" className="text-sm text-destructive">
              {credentialError}
            </p>
          ) : null}
        </CardContent>
      </Card>

      {canAdmin ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("ai.workspaceSettings")}</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={onSaveSettings} className="flex flex-col gap-4">
              <span className="inline-flex items-center gap-1">
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={semanticEnabled}
                    onChange={(event) => setSemanticEnabled(event.target.checked)}
                  />
                  {t("ai.semanticEnabled")}
                </label>
                <Help helpKey="help.semanticSearch" />
              </span>
              {settingsQuery.data?.reembed_status === "pending" ? (
                <p role="status" className="text-sm text-muted-foreground">
                  {t("ai.reembedPending", {
                    model: settingsQuery.data.reembed_target_model ?? "",
                    status: settingsQuery.data.reembed_status,
                  })}
                </p>
              ) : null}
              <p className="text-xs text-muted-foreground">{t("ai.localModelsNote")}</p>
              <div className="flex flex-wrap gap-3">
                <label className="flex flex-col gap-1 text-sm">
                  <span>{t("ai.embeddingProvider")}</span>
                  <select
                    aria-label={t("ai.embeddingProvider")}
                    value={embeddingProvider}
                    onChange={(event) => {
                      const next = event.target.value;
                      setEmbeddingProvider(next);
                      const spec = providers.find((p) => p.id === next);
                      setEmbeddingModel(
                        spec?.default_models.embeddings ??
                          spec?.models.find((m) => m.capabilities.includes("embeddings"))?.model ??
                          "",
                      );
                    }}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    {embeddingProviders.map((provider) => (
                      <option key={provider.id} value={provider.id}>
                        {provider.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  <span>{t("ai.embeddingModel")}</span>
                  <select
                    aria-label={t("ai.embeddingModel")}
                    value={embeddingModel}
                    onChange={(event) => setEmbeddingModel(event.target.value)}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    {embeddingModels.map((model) => (
                      <option key={model.model} value={model.model}>
                        {model.model}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <span className="inline-flex items-center gap-1">
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={rerankEnabled}
                    onChange={(event) => setRerankEnabled(event.target.checked)}
                  />
                  {t("ai.rerankEnabled")}
                </label>
                <Help helpKey="help.aiRerank" />
              </span>
              <div className="flex flex-wrap gap-3">
                <label className="flex flex-col gap-1 text-sm">
                  <span>{t("ai.rerankProvider")}</span>
                  <select
                    aria-label={t("ai.rerankProvider")}
                    value={rerankProvider}
                    onChange={(event) => {
                      const next = event.target.value;
                      setRerankProvider(next);
                      const spec = providers.find((p) => p.id === next);
                      setRerankModel(
                        spec?.default_models.rerank ??
                          spec?.models.find((m) => m.capabilities.includes("rerank"))?.model ??
                          "",
                      );
                    }}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    {rerankProviders.map((provider) => (
                      <option key={provider.id} value={provider.id}>
                        {provider.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  <span>{t("ai.rerankModel")}</span>
                  <select
                    aria-label={t("ai.rerankModel")}
                    value={rerankModel}
                    onChange={(event) => setRerankModel(event.target.value)}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    {rerankModels.map((model) => (
                      <option key={model.model} value={model.model}>
                        {model.model}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <span className="inline-flex items-center gap-1">
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={allowPersonal}
                    onChange={(event) => setAllowPersonal(event.target.checked)}
                  />
                  {t("ai.allowPersonal")}
                </label>
                <Help helpKey="help.aiAllowPersonal" />
              </span>
              <span className="inline-flex items-center gap-1">
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={assistantEnabled}
                    onChange={(event) => setAssistantEnabled(event.target.checked)}
                  />
                  {t("ai.assistantEnabled")}
                </label>
                <Help helpKey="help.aiAssistantEnabled" />
              </span>
              <p className="text-xs text-muted-foreground">{t("ai.assistantNote")}</p>
              <div className="flex flex-wrap gap-3">
                <span className="inline-flex items-start gap-1">
<label className="flex flex-col gap-1 text-sm">
                  <span>{t("ai.assistantDefaultProvider")}</span>
                  <select
                    aria-label={t("ai.assistantDefaultProvider")}
                    value={assistantDefaultProvider}
                    onChange={(event) => {
                      const next = event.target.value;
                      setAssistantDefaultProvider(next);
                      const spec = chatProviders.find((p) => p.id === next);
                      setAssistantDefaultModel(
                        next ? (spec?.default_models.chat ?? "") : "",
                      );
                      setAssistantDefaultReasoning("");
                    }}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    <option value="">{t("ai.none")}</option>
                    {chatProviders.map((provider) => (
                      <option key={provider.id} value={provider.id}>
                        {provider.label}
                      </option>
                    ))}
                  </select>
                </label>
                <Help helpKey="help.assistantDefaults" />
                </span>
                <label className="flex flex-col gap-1 text-sm">
                  <span>{t("ai.defaultModel")}</span>
                  <select
                    aria-label={`Assistant ${t("ai.defaultModel")}`}
                    value={assistantDefaultModel}
                    disabled={!assistantDefaultProvider}
                    onChange={(event) => {
                      setAssistantDefaultModel(event.target.value);
                      setAssistantDefaultReasoning("");
                    }}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    <option value="">{t("ai.providerDefault")}</option>
                    {assistantModels.map((model) => (
                      <option key={model.model} value={model.model}>
                        {model.model}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  <span>{t("ai.defaultReasoning")}</span>
                  <select
                    aria-label={`Assistant ${t("ai.defaultReasoning")}`}
                    value={assistantDefaultReasoning}
                    disabled={!assistantModelSpec || assistantModelSpec.reasoning_efforts.length === 0}
                    onChange={(event) => setAssistantDefaultReasoning(event.target.value)}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    <option value="">{t("ai.none")}</option>
                    {(assistantModelSpec?.reasoning_efforts ?? []).map((effort) => (
                      <option key={effort} value={effort}>
                        {effort}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="flex flex-wrap gap-3">
                <span className="inline-flex items-start gap-1">
<label className="flex flex-col gap-1 text-sm">
                  <span>{t("ai.monthlyBudget")}</span>
                  <Input
                    type="number"
                    min="0"
                    step="0.01"
                    value={monthlyBudget}
                    onChange={(event) => setMonthlyBudget(event.target.value)}
                    className="w-40"
                  />
                </label>
                <Help helpKey="help.budget" />
                </span>
                <span className="inline-flex items-start gap-1">
<label className="flex flex-col gap-1 text-sm">
                  <span>{t("ai.softThreshold")}</span>
                  <Input
                    type="number"
                    min="1"
                    max="100"
                    value={softPercent}
                    onChange={(event) => setSoftPercent(event.target.value)}
                    className="w-28"
                  />
                </label>
                <Help helpKey="help.softWarning" />
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button type="submit" disabled={saveSettingsMutation.isPending}>
                  {saveSettingsMutation.isPending ? t("ai.saving") : t("ai.saveSettings")}
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => backfillMutation.mutate()}
                  disabled={!settingsQuery.data?.semantic_enabled || backfillMutation.isPending}
                >
                  {t("ai.backfill")}
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => reindexMutation.mutate()}
                  disabled={reindexMutation.isPending}
                >
                  {t("ai.reindex")}
                </Button>
              </div>
              {settingsMessage ? (
                <p role="status" className="text-sm text-muted-foreground">
                  {settingsMessage}
                </p>
              ) : null}
              {settingsError ? (
                <p role="alert" className="text-sm text-destructive">
                  {settingsError}
                </p>
              ) : null}
            </form>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>{t("ai.personalSettings")}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <div className="flex flex-wrap items-end gap-3">
            <span className="inline-flex items-start gap-1">
<label className="flex flex-col gap-1 text-sm">
              <span>{t("ai.userDefaultProvider")}</span>
              <select
                aria-label={t("ai.userDefaultProvider")}
                value={userDefaultProvider}
                onChange={(event) => {
                  const next = event.target.value;
                  setUserDefaultProvider(next);
                  const spec = chatProviders.find((p) => p.id === next);
                  setUserDefaultModel(next ? (spec?.default_models.chat ?? "") : "");
                  setUserDefaultReasoning("");
                }}
                className="h-9 rounded-md border border-border bg-card px-2 text-sm"
              >
                <option value="">{t("ai.none")}</option>
                {chatProviders.map((provider) => (
                  <option key={provider.id} value={provider.id}>
                    {provider.label}
                  </option>
                ))}
              </select>
            </label>
            <Help helpKey="help.assistantDefaults" />
            </span>
            <label className="flex flex-col gap-1 text-sm">
              <span>{t("ai.userDefaultModel")}</span>
              <select
                aria-label={t("ai.userDefaultModel")}
                value={userDefaultModel}
                disabled={!userDefaultProvider}
                onChange={(event) => {
                  setUserDefaultModel(event.target.value);
                  setUserDefaultReasoning("");
                }}
                className="h-9 rounded-md border border-border bg-card px-2 text-sm"
              >
                <option value="">{t("ai.providerDefault")}</option>
                {userModels.map((model) => (
                  <option key={model.model} value={model.model}>
                    {model.model}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span>{t("ai.userDefaultReasoning")}</span>
              <select
                aria-label={t("ai.userDefaultReasoning")}
                value={userDefaultReasoning}
                disabled={!userModelSpec || userModelSpec.reasoning_efforts.length === 0}
                onChange={(event) => setUserDefaultReasoning(event.target.value)}
                className="h-9 rounded-md border border-border bg-card px-2 text-sm"
              >
                <option value="">{t("ai.none")}</option>
                {(userModelSpec?.reasoning_efforts ?? []).map((effort) => (
                  <option key={effort} value={effort}>
                    {effort}
                  </option>
                ))}
              </select>
            </label>
            <span className="inline-flex items-start gap-1">
<label className="flex flex-col gap-1 text-sm">
              <span>{t("ai.personalBudget")}</span>
              <Input
                type="number"
                min="0"
                step="0.01"
                value={personalBudget}
                onChange={(event) => setPersonalBudget(event.target.value)}
                className="w-40"
              />
            </label>
            <Help helpKey="help.personalBudget" />
            </span>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={assistantOptOut}
              onChange={(event) => setAssistantOptOut(event.target.checked)}
            />
            {t("ai.assistantOptOut")}
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="button"
              onClick={() => budgetMutation.mutate()}
              disabled={budgetMutation.isPending}
            >
              {t("ai.saveBudget")}
            </Button>
            {budgetMessage ? (
              <p role="status" className="text-sm text-muted-foreground">
                {budgetMessage}
              </p>
            ) : null}
          </div>
        </CardContent>
      </Card>
    </section>
  );
}

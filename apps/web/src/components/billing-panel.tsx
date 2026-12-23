"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api-client";
import { workspaceEndpoint } from "@/lib/documents";
import { Help } from "@/components/help";
import { useI18n } from "@/lib/i18n";
import { planDescription, planLabel } from "@/lib/plans";
import type { BillingStatus, PublicPlan, Workspace } from "@/lib/types";

interface BillingPanelProps {
  userId: string;
  workspace: Workspace;
  onNavigate?: (url: string) => void;
}

function errorDetail(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.problem.detail || fallback : fallback;
}

function formatBytes(value: number): string {
  const gb = value / (1024 * 1024 * 1024);
  if (gb >= 1) return `${Number(gb.toFixed(gb % 1 === 0 ? 0 : 1))} GB`;
  return `${Math.round(value / (1024 * 1024))} MB`;
}

function formatDate(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  try {
    return date.toLocaleDateString(undefined, { dateStyle: "medium" });
  } catch {
    return value;
  }
}

function money(value: number): string {
  return value.toFixed(2);
}

export function BillingPanel({ userId, workspace, onNavigate }: BillingPanelProps) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const base = workspaceEndpoint(workspace.id);
  const navigate = onNavigate ?? ((url: string) => window.location.assign(url));
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Read the return notice left by Stripe Checkout redirects.
    const params = new URLSearchParams(window.location.search);
    const result = params.get("billing");
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (result === "success") setMessage(t("billing.checkoutSuccess"));
    else if (result === "cancelled") setMessage(t("billing.checkoutCancelled"));
  }, [t]);

  const statusQuery = useQuery({
    queryKey: ["billing-status", userId, workspace.id],
    queryFn: () => apiFetch<BillingStatus>(`${base}/billing`),
  });
  const plansQuery = useQuery({
    queryKey: ["billing-plans", userId],
    queryFn: () => apiFetch<{ items: PublicPlan[] }>("/v1/billing/plans"),
  });

  const checkoutMutation = useMutation({
    mutationFn: ({ plan, interval }: { plan: string; interval: "month" | "year" }) =>
      apiFetch<{ url: string }>(`${base}/billing/checkout`, {
        method: "POST",
        body: JSON.stringify({ plan, interval }),
      }),
    onSuccess: async (data) => {
      setError(null);
      await queryClient.invalidateQueries({
        queryKey: ["billing-status", userId, workspace.id],
      });
      navigate(data.url);
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("billing.checkoutFailed")));
    },
  });

  const activateMutation = useMutation({
    mutationFn: (plan: string) =>
      apiFetch<{ plan: string; status: string }>(`${base}/billing/activate`, {
        method: "POST",
        body: JSON.stringify({ plan }),
      }),
    onSuccess: async () => {
      setError(null);
      setMessage(t("billing.activated"));
      await queryClient.invalidateQueries({
        queryKey: ["billing-status", userId, workspace.id],
      });
      await queryClient.invalidateQueries({ queryKey: ["billing-plans", userId] });
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("billing.activateFailed")));
    },
  });

  const portalMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ url: string }>(`${base}/billing/portal`, { method: "POST" }),
    onSuccess: (data) => {
      setError(null);
      navigate(data.url);
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("billing.portalFailed")));
    },
  });

  if (statusQuery.isLoading) {
    return (
      <Card id="billing">
        <CardHeader>
          <CardTitle>{t("billing.title")}</CardTitle>
        </CardHeader>
        <CardContent>
          <p role="status" className="text-sm text-muted-foreground">
            {t("common.loading")}
          </p>
        </CardContent>
      </Card>
    );
  }
  if (statusQuery.isError || !statusQuery.data) {
    return (
      <Card id="billing">
        <CardHeader>
          <CardTitle>{t("billing.title")}</CardTitle>
        </CardHeader>
        <CardContent>
          <p role="alert" className="text-sm text-destructive">
            {t("billing.loadFailed")}
          </p>
        </CardContent>
      </Card>
    );
  }

  const status = statusQuery.data;
  const plans = plansQuery.data?.items ?? [];
  const visiblePlans = plans.filter((plan) => {
    if (plan.access_policy === "admin_only") return false;
    if (plan.access_policy === "granted" && plan.eligible === false) return false;
    return (
      plan.monthly_price_usd > 0 ||
      plan.yearly_price_usd > 0 ||
      plan.access_policy === "granted"
    );
  });
  const busy =
    checkoutMutation.isPending ||
    portalMutation.isPending ||
    activateMutation.isPending;

  return (
    <Card id="billing">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("billing.title")}
          <Help helpKey="help.billing" />
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="rounded-xl border border-border bg-muted/40 p-3 text-sm">
          <p className="flex flex-wrap items-center gap-2 font-medium">
            {t("billing.currentPlan", {
              plan: planLabel(t, status.plan, status.plan_label),
            })}
            {status.access_policy === "granted" || status.access_policy === "admin_only" ? (
              <span className="rounded-full border border-border px-2 py-0.5 text-[11px] font-normal text-muted-foreground">
                {t(
                  status.access_policy === "granted"
                    ? "billing.grantedBadge"
                    : "admin.planPolicyAdminOnly",
                )}
              </span>
            ) : null}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            {t("billing.statusLine", {
              status: status.subscription_status,
              interval: status.billing_interval
                ? t(
                    status.billing_interval === "year"
                      ? "billing.intervalYear"
                      : "billing.intervalMonth",
                  )
                : t("billing.intervalNone"),
            })}
            {status.monthly_price_usd > 0
              ? ` · ${t("billing.priceLine", {
                  monthly: money(status.monthly_price_usd),
                  yearly: money(status.yearly_price_usd),
                })}`
              : ""}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            {t("billing.accountLimitsLine", {
              members: status.max_members,
              documents: status.max_documents,
              storage: formatBytes(status.storage_bytes),
            })}
          </p>
          {status.owner_email ? (
            <p
              data-testid="billing-owner"
              className="mt-1 text-xs text-muted-foreground"
            >
              {t("billing.ownerLine", {
                name: status.owner_name || status.owner_email,
                email: status.owner_email,
              })}
            </p>
          ) : null}
          <p data-testid="billing-scope" className="mt-1 text-xs text-muted-foreground">
            {t("billing.scopeLine", { count: status.owned_workspaces })}
          </p>
          <p
            data-testid="billing-usage"
            className="mt-1 text-xs text-muted-foreground"
          >
            {t("billing.usageLine", {
              members: status.usage.members,
              documents: status.usage.documents,
              storage: formatBytes(status.usage.storage_bytes),
            })}
          </p>
          {status.trial_ends_at ? (
            <p className="mt-1 text-xs text-muted-foreground">
              {t("billing.trialEnds", { date: formatDate(status.trial_ends_at) })}
            </p>
          ) : null}
          {status.current_period_end ? (
            <p className="mt-1 text-xs text-muted-foreground">
              {t("billing.periodEnds", { date: formatDate(status.current_period_end) })}
            </p>
          ) : null}
        </div>

        {!status.billing_configured ? (
          <p className="text-xs text-muted-foreground">{t("billing.notConfigured")}</p>
        ) : null}

        {statusQuery.data && plansQuery.data ? (
          <ul className="grid gap-3 md:grid-cols-2">
            {visiblePlans.map((plan) => {
              const current = status.plan === plan.id;
              const label = planLabel(t, plan.id, plan.label);
              const description = planDescription(t, plan.id, plan.description);
              return (
                <li
                  key={plan.id}
                  data-testid={`billing-plan-${plan.id}`}
                  className={
                    current
                      ? "flex flex-col gap-2 rounded-xl border border-primary bg-accent/40 p-3 text-sm"
                      : "flex flex-col gap-2 rounded-xl border border-border p-3 text-sm"
                  }
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{label}</span>
                    {current ? (
                      <span className="rounded-full bg-primary px-2 py-0.5 text-[11px] text-primary-foreground">
                        {t("billing.currentBadge")}
                      </span>
                    ) : null}
                    {plan.access_policy === "granted" ? (
                      <span className="rounded-full border border-border px-2 py-0.5 text-[11px] text-muted-foreground">
                        {t("billing.grantedBadge")}
                      </span>
                    ) : null}
                    {plan.yearly_savings_percent && plan.yearly_savings_percent > 0 ? (
                      <span className="rounded-full border border-border px-2 py-0.5 text-[11px] text-muted-foreground">
                        {t("billing.savings", { percent: plan.yearly_savings_percent })}
                      </span>
                    ) : null}
                  </div>
                  <p className="text-xs text-muted-foreground">{description}</p>
                  <p className="text-xs text-muted-foreground">
                    {t("billing.limitsLine", {
                      members: plan.max_members,
                      documents: plan.max_documents,
                      storage: formatBytes(plan.storage_bytes),
                    })}
                    {plan.trial_days > 0
                      ? ` · ${t("billing.trialDays", { count: plan.trial_days })}`
                      : ""}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {plan.monthly_price_usd <= 0 && plan.yearly_price_usd <= 0 ? (
                      <Button
                        size="sm"
                        variant={current ? "outline" : "default"}
                        disabled={!status.can_manage || busy}
                        onClick={() => activateMutation.mutate(plan.id)}
                        aria-label={t("billing.activateNamed", { plan: label })}
                      >
                        {t("billing.activate")}
                      </Button>
                    ) : (
                      <>
                        <Button
                          size="sm"
                          variant={current && status.billing_interval === "month" ? "outline" : "default"}
                          disabled={!status.can_manage || !status.billing_configured || busy}
                          onClick={() =>
                            checkoutMutation.mutate({ plan: plan.id, interval: "month" })
                          }
                          aria-label={t("billing.chooseMonthlyNamed", { plan: label })}
                        >
                          {t("billing.chooseMonthly", { price: money(plan.monthly_price_usd) })}
                        </Button>
                        <Button
                          size="sm"
                          variant={current && status.billing_interval === "year" ? "outline" : "default"}
                          disabled={!status.can_manage || !status.billing_configured || busy}
                          onClick={() =>
                            checkoutMutation.mutate({ plan: plan.id, interval: "year" })
                          }
                          aria-label={t("billing.chooseYearlyNamed", { plan: label })}
                        >
                          {t("billing.chooseYearly", { price: money(plan.yearly_price_usd) })}
                        </Button>
                      </>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        ) : null}

        <div className="flex flex-wrap items-center gap-3">
          {status.can_manage && status.has_stripe_customer ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() => portalMutation.mutate()}
              disabled={!status.billing_configured || busy}
            >
              {t("billing.manage")}
            </Button>
          ) : null}
          {!status.can_manage ? (
            <p className="text-xs text-muted-foreground">{t("billing.ownersOnly")}</p>
          ) : null}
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
      </CardContent>
    </Card>
  );
}

"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api-client";
import { AdminPlans } from "@/components/admin-plans";
import {
  BreakGlassForm,
  BreakGlassGrants,
} from "@/components/break-glass-admin";
import { LanguageSelect } from "@/components/language-select";
import { useI18n } from "@/lib/i18n";
import type { AdminAuditEvent, AdminPlan, AdminTenant, AdminUser } from "@/lib/types";

function errorDetail(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.problem.detail || fallback : fallback;
}

export function AdminConsole() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [grantTenantId, setGrantTenantId] = useState<string | null>(null);

  const tenantsQuery = useQuery({
    queryKey: ["admin-tenants"],
    queryFn: () => apiFetch<{ items: AdminTenant[] }>("/v1/admin/tenants"),
  });
  const usersQuery = useQuery({
    queryKey: ["admin-users"],
    queryFn: () => apiFetch<{ items: AdminUser[] }>("/v1/admin/users"),
  });
  const auditQuery = useQuery({
    queryKey: ["admin-audit"],
    queryFn: () => apiFetch<{ items: AdminAuditEvent[] }>("/v1/admin/audit?limit=50"),
  });
  const plansQuery = useQuery({
    queryKey: ["admin-plans"],
    queryFn: () => apiFetch<{ items: AdminPlan[] }>("/v1/admin/plans"),
  });

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["admin-tenants"] });
    await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    await queryClient.invalidateQueries({ queryKey: ["admin-audit"] });
  }

  const tenantMutation = useMutation({
    mutationFn: ({ id, plan }: { id: string; plan: string }) =>
      apiFetch<AdminTenant>(`/v1/admin/tenants/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ plan }),
      }),
    onSuccess: async () => {
      setError(null);
      setMessage(t("admin.tenantUpdated"));
      await refresh();
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("admin.updateFailed")));
    },
  });

  const userMutation = useMutation({
    mutationFn: ({
      id,
      changes,
    }: {
      id: string;
      changes: { disabled?: boolean; is_operator?: boolean };
    }) =>
      apiFetch<AdminUser>(`/v1/admin/users/${id}`, {
        method: "PATCH",
        body: JSON.stringify(changes),
      }),
    onSuccess: async () => {
      setError(null);
      setMessage(t("admin.userUpdated"));
      await refresh();
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("admin.updateFailed")));
    },
  });

  const tenants = tenantsQuery.data?.items ?? [];
  const users = usersQuery.data?.items ?? [];
  const audit = auditQuery.data?.items ?? [];
  const plans = plansQuery.data?.items ?? [];
  const planOptions = plans.filter((plan) => plan.is_active || plan.id === "free");
  const planLabel = new Map(plans.map((plan) => [plan.id, plan.label]));

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{t("admin.title")}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{t("admin.subtitle")}</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Link
            href="/admin/support"
            className="text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            {t("admin.supportInbox")}
          </Link>
          <LanguageSelect />
          <Link href="/app" className="text-sm font-medium text-primary underline-offset-4 hover:underline">
            {t("admin.backToApp")}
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

      <AdminPlans
        onMessage={(value) => {
          setError(null);
          setMessage(value);
          void refresh();
        }}
        onError={(value) => {
          setMessage(null);
          setError(value);
        }}
      />

      <Card>
        <CardHeader>
          <CardTitle>{t("admin.tenants")}</CardTitle>
        </CardHeader>
        <CardContent>
          {tenantsQuery.isLoading ? (
            <p role="status" className="text-sm text-muted-foreground">
              {t("common.loading")}
            </p>
          ) : null}
          {tenantsQuery.isError ? (
            <p role="alert" className="text-sm text-destructive">
              {t("admin.loadFailed")}
            </p>
          ) : null}
          <ul className="flex flex-col divide-y divide-border">
            {tenants.map((tenant) => (
              <li key={tenant.id} className="flex flex-col py-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span className="flex min-w-0 flex-col">
                    <span className="font-medium">{tenant.name}</span>
                    <span className="text-xs text-muted-foreground">
                      {tenant.slug}
                      {tenant.owner_name
                        ? ` · ${t("admin.ownerName", { name: tenant.owner_name })}`
                        : ""}{" "}
                      · {planLabel.get(tenant.plan) ?? tenant.plan_label} ·{" "}
                      {tenant.subscription_status} ·{" "}
                      {t("admin.usageLine", {
                        members: tenant.usage.members,
                        maxMembers: tenant.entitlements.max_members,
                        documents: tenant.usage.documents,
                        maxDocuments: tenant.entitlements.max_documents,
                      })}
                    </span>
                  </span>
                  <span className="flex flex-wrap items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={`${t("breakglass.title")}: ${tenant.name}`}
                      aria-expanded={grantTenantId === tenant.id}
                      onClick={() =>
                        setGrantTenantId((current) =>
                          current === tenant.id ? null : tenant.id,
                        )
                      }
                    >
                      {t("breakglass.title")}
                    </Button>
                    <label className="flex items-center gap-2 text-xs text-muted-foreground">
                      <span>{t("admin.plan")}</span>
                      <select
                        aria-label={t("admin.planNamed", { name: tenant.name })}
                        value={tenant.plan}
                        disabled={tenantMutation.isPending}
                        onChange={(event) =>
                          tenantMutation.mutate({ id: tenant.id, plan: event.target.value })
                        }
                        className="h-8 rounded-md border border-border bg-card px-2 text-sm"
                      >
                        {!planOptions.some((plan) => plan.id === tenant.plan) ? (
                          <option value={tenant.plan}>{tenant.plan}</option>
                        ) : null}
                        {planOptions.map((plan) => (
                          <option key={plan.id} value={plan.id}>
                            {plan.label}
                            {plan.access_policy && plan.access_policy !== "public"
                              ? ` (${t(
                                  plan.access_policy === "granted"
                                    ? "admin.planPolicyGranted"
                                    : "admin.planPolicyAdminOnly",
                                )})`
                              : ""}
                          </option>
                        ))}
                      </select>
                    </label>
                  </span>
                </div>
                {grantTenantId === tenant.id ? (
                  <BreakGlassForm
                    tenantId={tenant.id}
                    onClose={() => setGrantTenantId(null)}
                    onCreated={(value) => {
                      setError(null);
                      setMessage(value);
                    }}
                  />
                ) : null}
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>

      <BreakGlassGrants />

      <Card>
        <CardHeader>
          <CardTitle>{t("admin.users")}</CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="flex flex-col divide-y divide-border">
            {users.map((user) => {
              const disabled = user.deleted_at !== null;
              return (
                <li key={user.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                  <span className="flex min-w-0 flex-col">
                    <span className="font-medium">
                      {user.email}
                      {user.is_operator ? ` · ${t("admin.operator")}` : ""}
                      {disabled ? ` · ${t("admin.disabled")}` : ""}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {user.display_name} · {t("admin.workspacesCount", { count: user.workspaces })}
                    </span>
                  </span>
                  <span className="flex flex-wrap items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() =>
                        userMutation.mutate({
                          id: user.id,
                          changes: { is_operator: !user.is_operator },
                        })
                      }
                      disabled={userMutation.isPending}
                    >
                      {user.is_operator ? t("admin.removeOperator") : t("admin.makeOperator")}
                    </Button>
                    <Button
                      variant={disabled ? "outline" : "ghost"}
                      size="sm"
                      onClick={() =>
                        userMutation.mutate({ id: user.id, changes: { disabled: !disabled } })
                      }
                      disabled={userMutation.isPending}
                    >
                      {disabled ? t("admin.enableUser") : t("admin.disableUser")}
                    </Button>
                  </span>
                </li>
              );
            })}
          </ul>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            {t("admin.audit")}
            <Help helpKey="help.adminAudit" />
          </CardTitle>
        </CardHeader>
        <CardContent>
          {audit.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("admin.noAudit")}</p>
          ) : (
            <ul className="flex flex-col divide-y divide-border text-sm">
              {audit.map((event) => (
                <li key={event.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <span>
                    <span className="font-medium">{event.action}</span>{" "}
                    <span className="text-muted-foreground">
                      ({event.target_type}
                      {event.target_id ? ` ${event.target_id}` : ""})
                    </span>
                  </span>
                  <span className="text-xs text-muted-foreground">{event.created_at}</span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, apiFetch } from "@/lib/api-client";
import { AdminPlans } from "@/components/admin-plans";
import { Input } from "@/components/ui/input";
import {
  BreakGlassForm,
  BreakGlassGrants,
} from "@/components/break-glass-admin";
import { LanguageSelect } from "@/components/language-select";
import { useI18n } from "@/lib/i18n";
import type { AdminPlan, AdminTenant, AdminUser } from "@/lib/types";

const USERS_PAGE_SIZE = 10;

interface AdminUserListResponse {
  items: AdminUser[];
  total?: number;
  limit?: number;
  offset?: number;
}

function errorDetail(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.problem.detail || fallback : fallback;
}

function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${Math.round(value / 1024)} KB`;
  if (value < 1024 * 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`;
  return `${(value / (1024 * 1024 * 1024)).toFixed(1)} GB`;
}

function planOptionLabel(
  plan: AdminPlan,
  t: (key: "admin.planPolicyGranted" | "admin.planPolicyAdminOnly") => string,
): string {
  if (!plan.access_policy || plan.access_policy === "public") return plan.label;
  const key =
    plan.access_policy === "granted"
      ? "admin.planPolicyGranted"
      : "admin.planPolicyAdminOnly";
  return `${plan.label} (${t(key)})`;
}

export function AdminConsole() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [grantTenantId, setGrantTenantId] = useState<string | null>(null);
  const [userSearch, setUserSearch] = useState("");
  const [userOffset, setUserOffset] = useState(0);
  const [ownerFilter, setOwnerFilter] = useState("");

  const tenantsQuery = useQuery({
    queryKey: ["admin-tenants"],
    queryFn: () => apiFetch<{ items: AdminTenant[] }>("/v1/admin/tenants"),
  });
  const usersQuery = useQuery({
    queryKey: ["admin-users", userSearch, userOffset],
    queryFn: () => {
      const params = new URLSearchParams({
        limit: String(USERS_PAGE_SIZE),
        offset: String(userOffset),
      });
      if (userSearch.trim()) params.set("q", userSearch.trim());
      return apiFetch<AdminUserListResponse>(`/v1/admin/users?${params.toString()}`);
    },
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

  const userMutation = useMutation({
    mutationFn: ({
      id,
      changes,
    }: {
      id: string;
      changes: { disabled?: boolean; is_operator?: boolean; plan?: string };
    }) =>
      apiFetch<AdminUser>(`/v1/admin/users/${id}`, {
        method: "PATCH",
        body: JSON.stringify(changes),
      }),
    onSuccess: async (_data, variables) => {
      setError(null);
      setMessage(
        variables.changes.plan !== undefined
          ? t("admin.userPlanUpdated")
          : t("admin.userUpdated"),
      );
      await refresh();
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("admin.updateFailed")));
    },
  });

  const tenants = tenantsQuery.data?.items ?? [];
  const owners = Array.from(
    new Map(
      tenants
        .filter((tenant) => tenant.owner_id)
        .map((tenant) => [
          tenant.owner_id as string,
          {
            id: tenant.owner_id as string,
            name: tenant.owner_name || tenant.owner_email || (tenant.owner_id as string),
            email: tenant.owner_email ?? "",
          },
        ]),
    ).values(),
  ).sort((a, b) => a.name.localeCompare(b.name));
  const visibleTenants = ownerFilter
    ? tenants.filter((tenant) => tenant.owner_id === ownerFilter)
    : tenants;
  const users = usersQuery.data?.items ?? [];
  const usersTotal =
    usersQuery.data?.total ??
    (usersQuery.data ? users.length : 0);
  const usersFrom = usersTotal === 0 ? 0 : userOffset + 1;
  const usersTo = Math.min(userOffset + USERS_PAGE_SIZE, usersTotal);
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
            href="/admin/audit"
            className="text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            {t("admin.audit")}
          </Link>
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
          <label className="mb-3 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <span>{t("admin.ownerFilter")}</span>
            <select
              aria-label={t("admin.ownerFilter")}
              value={ownerFilter}
              onChange={(event) => setOwnerFilter(event.target.value)}
              className="h-8 rounded-md border border-border bg-card px-2 text-sm"
            >
              <option value="">{t("admin.allOwners")}</option>
              {owners.map((owner) => (
                <option key={owner.id} value={owner.id}>
                  {owner.email ? `${owner.name} · ${owner.email}` : owner.name}
                </option>
              ))}
            </select>
          </label>
          {visibleTenants.length === 0 && tenants.length > 0 ? (
            <p className="text-sm text-muted-foreground">{t("admin.noWorkspacesForOwner")}</p>
          ) : null}
          <ul className="flex flex-col divide-y divide-border">
            {visibleTenants.map((tenant) => (
              <li key={tenant.id} className="flex flex-col py-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span className="flex min-w-0 flex-col">
                    <span className="font-medium">{tenant.name}</span>
                    <span className="text-xs text-muted-foreground">
                      {tenant.slug}
                      {tenant.owner_name
                        ? ` · ${
                            tenant.owner_email
                              ? t("admin.ownerWithEmail", {
                                  name: tenant.owner_name,
                                  email: tenant.owner_email,
                                })
                              : t("admin.ownerName", { name: tenant.owner_name })
                          }`
                        : ""}{" "}
                      ·{" "}
                      {t("admin.workspacePlanLabel", {
                        plan: planLabel.get(tenant.plan) ?? tenant.plan_label,
                      })}{" "}
                      · {tenant.subscription_status} ·{" "}
                      {t("admin.workspaceUsageLine", {
                        members: tenant.usage.members,
                        documents: tenant.usage.documents,
                        storage: formatBytes(tenant.usage.storage_bytes),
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
        <CardContent className="flex flex-col gap-3">
          <div className="flex flex-wrap items-end justify-between gap-2">
            <label className="flex min-w-[12rem] flex-1 flex-col gap-1 text-xs text-muted-foreground">
              <span>{t("admin.userSearchLabel")}</span>
              <Input
                type="search"
                value={userSearch}
                placeholder={t("admin.userSearchPlaceholder")}
                onChange={(event) => {
                  setUserSearch(event.target.value);
                  setUserOffset(0);
                }}
              />
            </label>
            {usersTotal > 0 ? (
              <span className="pb-2 text-xs text-muted-foreground">
                {t("admin.usersPageInfo", {
                  from: usersFrom,
                  to: usersTo,
                  total: usersTotal,
                })}
              </span>
            ) : null}
          </div>
          {usersQuery.isLoading ? (
            <p role="status" className="text-sm text-muted-foreground">
              {t("common.loading")}
            </p>
          ) : null}
          {usersQuery.isError ? (
            <p role="alert" className="text-sm text-destructive">
              {t("admin.loadFailed")}
            </p>
          ) : null}
          {!usersQuery.isLoading && !usersQuery.isError && users.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("admin.usersEmpty")}</p>
          ) : null}
          <ul
            tabIndex={0}
            aria-label={t("admin.users")}
            className="flex max-h-[26rem] flex-col divide-y divide-border overflow-y-auto rounded-md border border-border"
          >
            {users.map((user) => {
              const disabled = user.deleted_at !== null;
              return (
                <li
                  key={user.id}
                  className="flex shrink-0 flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm"
                >
                  <span className="flex min-w-0 flex-col">
                    <span className="font-medium">
                      {user.email}
                      {user.is_operator ? ` · ${t("admin.operator")}` : ""}
                      {disabled ? ` · ${t("admin.disabled")}` : ""}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {user.display_name} ·{" "}
                      {t("admin.ownedWorkspacesCount", {
                        count: user.owned_workspaces ?? user.workspaces,
                      })}
                      {user.usage && user.entitlements ? (
                        <>
                          {" · "}
                          {t("admin.userUsageLine", {
                            members: user.usage.members,
                            maxMembers: user.entitlements.max_members ?? 0,
                            documents: user.usage.documents,
                            maxDocuments: user.entitlements.max_documents ?? 0,
                            storage: formatBytes(user.usage.storage_bytes),
                            maxStorage: formatBytes(
                              Number(user.entitlements.storage_bytes ?? 0),
                            ),
                          })}
                        </>
                      ) : null}
                    </span>
                  </span>
                  <span className="flex flex-wrap items-center gap-2">
                    <label className="flex items-center gap-2 text-xs text-muted-foreground">
                      <span>{t("admin.plan")}</span>
                      <select
                        aria-label={t("admin.userPlanNamed", { email: user.email })}
                        value={user.plan ?? "free"}
                        disabled={userMutation.isPending}
                        onChange={(event) =>
                          userMutation.mutate({
                            id: user.id,
                            changes: { plan: event.target.value },
                          })
                        }
                        className="h-8 rounded-md border border-border bg-card px-2 text-sm"
                      >
                        {!planOptions.some((plan) => plan.id === (user.plan ?? "free")) ? (
                          <option value={user.plan ?? "free"}>
                            {user.plan_label ?? user.plan ?? "free"}
                          </option>
                        ) : null}
                        {planOptions.map((plan) => (
                          <option key={plan.id} value={plan.id}>
                            {planOptionLabel(plan, t)}
                          </option>
                        ))}
                      </select>
                    </label>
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
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setUserOffset((value) => Math.max(0, value - USERS_PAGE_SIZE))}
              disabled={userOffset <= 0 || usersQuery.isFetching}
            >
              {t("admin.prevPage")}
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setUserOffset((value) => value + USERS_PAGE_SIZE)}
              disabled={
                usersQuery.isFetching ||
                usersTotal === 0 ||
                userOffset + USERS_PAGE_SIZE >= usersTotal
              }
            >
              {t("admin.nextPage")}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

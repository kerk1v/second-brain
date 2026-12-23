"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LanguageSelect } from "@/components/language-select";
import { apiFetch } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { AdminPlan, AdminTenant } from "@/lib/types";

function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${Math.round(value / 1024)} KB`;
  if (value < 1024 * 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`;
  return `${(value / (1024 * 1024 * 1024)).toFixed(1)} GB`;
}

export function AdminWorkspacesView() {
  const { t } = useI18n();
  const [ownerFilter, setOwnerFilter] = useState("");

  const tenantsQuery = useQuery({
    queryKey: ["admin-tenants"],
    queryFn: () => apiFetch<{ items: AdminTenant[] }>("/v1/admin/tenants"),
  });
  const plansQuery = useQuery({
    queryKey: ["admin-plans"],
    queryFn: () => apiFetch<{ items: AdminPlan[] }>("/v1/admin/plans"),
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
  const planLabel = new Map(
    (plansQuery.data?.items ?? []).map((plan) => [plan.id, plan.label]),
  );

  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{t("admin.tenants")}</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {t("admin.workspacesSubtitle")}
          </p>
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
            <p className="text-sm text-muted-foreground">
              {t("admin.noWorkspacesForOwner")}
            </p>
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
                </div>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </main>
  );
}

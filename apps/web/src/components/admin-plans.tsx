"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiError, apiFetch } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { AdminPlan } from "@/lib/types";

const MB = 1024 * 1024;

function errorDetail(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.problem.detail || fallback : fallback;
}

function bytesToMb(value: number): string {
  const mb = value / MB;
  return Number.isInteger(mb) ? String(mb) : String(Number(mb.toFixed(2)));
}

function money(value: number): string {
  return value.toFixed(2);
}

function PlanEditor({
  plan,
  onMessage,
  onError,
}: {
  plan: AdminPlan;
  onMessage: (message: string) => void;
  onError: (message: string) => void;
}) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [label, setLabel] = useState(plan.label);
  const [description, setDescription] = useState(plan.description);
  const [maxMembers, setMaxMembers] = useState(String(plan.max_members));
  const [maxDocuments, setMaxDocuments] = useState(String(plan.max_documents));
  const [storageMb, setStorageMb] = useState(bytesToMb(plan.storage_bytes));
  const [monthly, setMonthly] = useState(money(plan.monthly_price_usd));
  const [yearly, setYearly] = useState(money(plan.yearly_price_usd));
  const [trialDays, setTrialDays] = useState(String(plan.trial_days));
  const [active, setActive] = useState(plan.is_active);

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["admin-plans"] });
    await queryClient.invalidateQueries({ queryKey: ["admin-tenants"] });
  }

  const saveMutation = useMutation({
    mutationFn: () =>
      apiFetch<AdminPlan>(`/v1/admin/plans/${plan.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          label: label.trim(),
          description: description.trim(),
          max_members: Number(maxMembers),
          max_documents: Number(maxDocuments),
          storage_bytes: Math.round(Number(storageMb) * MB),
          monthly_price_usd: Number(monthly),
          yearly_price_usd: Number(yearly),
          trial_days: Number(trialDays),
          is_active: active,
        }),
      }),
    onSuccess: async () => {
      onMessage(t("admin.planSaved", { name: label.trim() || plan.id }));
      await refresh();
    },
    onError: (err) => onError(errorDetail(err, t("admin.updateFailed"))),
  });

  const deleteMutation = useMutation({
    mutationFn: () => apiFetch<void>(`/v1/admin/plans/${plan.id}`, { method: "DELETE" }),
    onSuccess: async () => {
      onMessage(t("admin.planDeleted", { name: plan.label }));
      await refresh();
    },
    onError: (err) => onError(errorDetail(err, t("admin.updateFailed"))),
  });

  const saving = plan.yearly_savings_percent;

  return (
    <li
      data-testid={`admin-plan-${plan.id}`}
      className="flex flex-col gap-3 rounded-xl border border-border p-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex flex-wrap items-center gap-2 text-sm font-semibold">
          {plan.id}
          <span className="rounded-full border border-border px-2 py-0.5 text-[11px] text-muted-foreground">
            {t("admin.planAssigned", { count: plan.assigned_tenants })}
          </span>
          {!plan.is_active ? (
            <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">
              {t("admin.planInactive")}
            </span>
          ) : null}
          {saving !== null && saving > 0 ? (
            <span className="rounded-full bg-accent px-2 py-0.5 text-[11px] text-accent-foreground">
              {t("admin.planYearlySaving", { percent: saving })}
            </span>
          ) : null}
        </span>
        <span className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <span>
            {t("admin.planPrices", {
              monthly: money(plan.monthly_price_usd),
              yearly: money(plan.yearly_price_usd),
            })}
          </span>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => deleteMutation.mutate()}
            disabled={deleteMutation.isPending || plan.assigned_tenants > 0}
            aria-label={t("admin.deletePlanNamed", { name: plan.label })}
          >
            {t("admin.deletePlan")}
          </Button>
        </span>
      </div>

      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          <span>{t("admin.planFieldLabel")}</span>
          <Input value={label} onChange={(event) => setLabel(event.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted-foreground sm:col-span-2 lg:col-span-3">
          <span>{t("admin.planFieldDescription")}</span>
          <Input
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          <span>{t("admin.planFieldMaxMembers")}</span>
          <Input
            type="number"
            min={0}
            value={maxMembers}
            onChange={(event) => setMaxMembers(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          <span>{t("admin.planFieldMaxDocuments")}</span>
          <Input
            type="number"
            min={0}
            value={maxDocuments}
            onChange={(event) => setMaxDocuments(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          <span>{t("admin.planFieldStorageMb")}</span>
          <Input
            type="number"
            min={0}
            step="0.01"
            value={storageMb}
            onChange={(event) => setStorageMb(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          <span>{t("admin.planFieldMonthly")}</span>
          <Input
            type="number"
            min={0}
            step="0.01"
            value={monthly}
            onChange={(event) => setMonthly(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          <span>{t("admin.planFieldYearly")}</span>
          <Input
            type="number"
            min={0}
            step="0.01"
            value={yearly}
            onChange={(event) => setYearly(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          <span>{t("admin.planFieldTrialDays")}</span>
          <Input
            type="number"
            min={0}
            value={trialDays}
            onChange={(event) => setTrialDays(event.target.value)}
          />
        </label>
        <label className="flex items-end gap-2 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-2 pb-2">
            <input
              type="checkbox"
              checked={active}
              onChange={(event) => setActive(event.target.checked)}
            />
            {t("admin.planFieldActive")}
          </span>
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          onClick={() => saveMutation.mutate()}
          disabled={saveMutation.isPending}
          aria-label={t("admin.savePlanNamed", { name: plan.label })}
        >
          {saveMutation.isPending ? t("common.saving") : t("admin.savePlan")}
        </Button>
      </div>
    </li>
  );
}

export function AdminPlans({
  onMessage,
  onError,
}: {
  onMessage: (message: string) => void;
  onError: (message: string) => void;
}) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [newId, setNewId] = useState("");
  const [newLabel, setNewLabel] = useState("");
  const [newMaxMembers, setNewMaxMembers] = useState("1");
  const [newMaxDocuments, setNewMaxDocuments] = useState("1000");
  const [newStorageMb, setNewStorageMb] = useState("1024");
  const [newMonthly, setNewMonthly] = useState("0");
  const [newYearly, setNewYearly] = useState("0");
  const [newTrialDays, setNewTrialDays] = useState("0");

  const plansQuery = useQuery({
    queryKey: ["admin-plans"],
    queryFn: () => apiFetch<{ items: AdminPlan[] }>("/v1/admin/plans"),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<AdminPlan>("/v1/admin/plans", {
        method: "POST",
        body: JSON.stringify({
          id: newId.trim().toLowerCase(),
          label: newLabel.trim(),
          max_members: Number(newMaxMembers),
          max_documents: Number(newMaxDocuments),
          storage_bytes: Math.round(Number(newStorageMb) * MB),
          monthly_price_usd: Number(newMonthly),
          yearly_price_usd: Number(newYearly),
          trial_days: Number(newTrialDays),
        }),
      }),
    onSuccess: async (created) => {
      onMessage(t("admin.planCreated", { name: created.label }));
      setNewId("");
      setNewLabel("");
      await queryClient.invalidateQueries({ queryKey: ["admin-plans"] });
    },
    onError: (err) => onError(errorDetail(err, t("admin.updateFailed"))),
  });

  function onCreate(event: FormEvent) {
    event.preventDefault();
    createMutation.mutate();
  }

  const plans = plansQuery.data?.items ?? [];

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("admin.plans")}
          <Help helpKey="help.adminPlans" />
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <p className="text-sm text-muted-foreground">{t("admin.plansSubtitle")}</p>
        {plansQuery.isLoading ? (
          <p role="status" className="text-sm text-muted-foreground">
            {t("common.loading")}
          </p>
        ) : null}
        {plansQuery.isError ? (
          <p role="alert" className="text-sm text-destructive">
            {t("admin.loadFailed")}
          </p>
        ) : null}
        <ul className="flex flex-col gap-3">
          {plans.map((plan) => (
            <PlanEditor key={plan.id} plan={plan} onMessage={onMessage} onError={onError} />
          ))}
        </ul>

        <form onSubmit={onCreate} className="flex flex-col gap-3 rounded-xl border border-dashed border-border p-3">
          <h3 className="text-sm font-semibold">{t("admin.newPlan")}</h3>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <label className="flex flex-col gap-1 text-xs text-muted-foreground">
              <span>{t("admin.planFieldId")}</span>
              <Input
                aria-label={t("admin.planFieldId")}
                required
                pattern="[a-z0-9][a-z0-9-]{1,39}"
                placeholder="starter"
                value={newId}
                onChange={(event) => setNewId(event.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted-foreground">
              <span>{t("admin.planFieldLabel")}</span>
              <Input
                aria-label={`${t("admin.newPlan")} ${t("admin.planFieldLabel")}`}
                required
                value={newLabel}
                onChange={(event) => setNewLabel(event.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted-foreground">
              <span>{t("admin.planFieldMaxMembers")}</span>
              <Input
                type="number"
                min={0}
                value={newMaxMembers}
                onChange={(event) => setNewMaxMembers(event.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted-foreground">
              <span>{t("admin.planFieldMaxDocuments")}</span>
              <Input
                type="number"
                min={0}
                value={newMaxDocuments}
                onChange={(event) => setNewMaxDocuments(event.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted-foreground">
              <span>{t("admin.planFieldStorageMb")}</span>
              <Input
                type="number"
                min={0}
                step="0.01"
                value={newStorageMb}
                onChange={(event) => setNewStorageMb(event.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted-foreground">
              <span>{t("admin.planFieldMonthly")}</span>
              <Input
                type="number"
                min={0}
                step="0.01"
                value={newMonthly}
                onChange={(event) => setNewMonthly(event.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted-foreground">
              <span>{t("admin.planFieldYearly")}</span>
              <Input
                type="number"
                min={0}
                step="0.01"
                value={newYearly}
                onChange={(event) => setNewYearly(event.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-muted-foreground">
              <span>{t("admin.planFieldTrialDays")}</span>
              <Input
                type="number"
                min={0}
                value={newTrialDays}
                onChange={(event) => setNewTrialDays(event.target.value)}
              />
            </label>
          </div>
          <div>
            <Button type="submit" disabled={createMutation.isPending}>
              {createMutation.isPending ? t("common.saving") : t("admin.createPlan")}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

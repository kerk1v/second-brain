"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Help } from "@/components/help";
import { ApiError, apiFetch } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";

interface Grant {
  id: string;
  user_id: string;
  user_email: string;
  user_name: string;
  operator_email: string;
  reason: string;
  created_at: string;
  expires_at: string;
  revoked_at: string | null;
  last_used_at: string | null;
  active: boolean;
}

export function isGrantActive(grant: Grant): boolean {
  return grant.active && !grant.revoked_at && new Date(grant.expires_at).getTime() > Date.now();
}

function errorDetail(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.problem.detail || fallback : fallback;
}

export function BreakGlassForm({
  userId,
  onClose,
  onCreated,
}: {
  userId: string;
  onClose: () => void;
  onCreated: (message: string) => void;
}) {
  const { t, locale } = useI18n();
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const [minutes, setMinutes] = useState("60");
  const [error, setError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: () =>
      apiFetch<Grant>("/v1/admin/break-glass", {
        method: "POST",
        body: JSON.stringify({
          user_id: userId,
          reason: reason.trim(),
          minutes: Number(minutes),
        }),
      }),
    onSuccess: async (grant) => {
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["admin-break-glass"] });
      onCreated(
        t("breakglass.grantCreated", {
          date: new Date(grant.expires_at).toLocaleString(locale, {
            dateStyle: "short",
            timeStyle: "short",
          }),
        }),
      );
      onClose();
    },
    onError: (err) => setError(errorDetail(err, t("breakglass.createFailed"))),
  });

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    mutation.mutate();
  }

  return (
    <form
      onSubmit={onSubmit}
      className="mt-2 flex flex-col gap-2 rounded-lg border border-dashed border-border p-3 text-sm"
    >
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-1 flex-col gap-1 text-xs text-muted-foreground">
          <span>{t("breakglass.reason")}</span>
          <Input
            aria-label={t("breakglass.reason")}
            required
            minLength={10}
            maxLength={1000}
            placeholder={t("breakglass.reasonPlaceholder")}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
          <span>{t("breakglass.minutes")}</span>
          <Input
            aria-label={t("breakglass.minutes")}
            type="number"
            min={5}
            max={240}
            value={minutes}
            onChange={(event) => setMinutes(event.target.value)}
            className="w-24"
          />
        </label>
        <Button type="submit" size="sm" disabled={mutation.isPending}>
          {mutation.isPending ? t("breakglass.creating") : t("breakglass.create")}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onClose}>
          {t("common.cancel")}
        </Button>
      </div>
      {error ? (
        <p role="alert" className="text-xs text-destructive">
          {error}
        </p>
      ) : null}
    </form>
  );
}

export function BreakGlassGrants() {
  const { t, locale } = useI18n();
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);

  const grantsQuery = useQuery({
    queryKey: ["admin-break-glass"],
    queryFn: () => apiFetch<{ items: Grant[] }>("/v1/admin/break-glass"),
  });

  const revokeMutation = useMutation({
    mutationFn: (grantId: string) =>
      apiFetch<Grant>(`/v1/admin/break-glass/${grantId}/revoke`, { method: "POST" }),
    onSuccess: async () => {
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["admin-break-glass"] });
    },
    onError: (err) => setError(errorDetail(err, t("breakglass.revokeFailed"))),
  });

  const grants = grantsQuery.data?.items ?? [];

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("breakglass.title")}
          <Help helpKey="help.adminBreakGlass" />
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <p className="text-sm text-muted-foreground">{t("breakglass.subtitle")}</p>
        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}
        {grantsQuery.isLoading ? (
          <p role="status" className="text-sm text-muted-foreground">
            {t("common.loading")}
          </p>
        ) : null}
        {grantsQuery.isError ? (
          <p role="alert" className="text-sm text-destructive">
            {t("breakglass.loadFailed")}
          </p>
        ) : null}
        {!grantsQuery.isLoading && grants.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("breakglass.noActive")}</p>
        ) : null}
        <ul className="flex flex-col divide-y divide-border">
          {grants.map((grant) => {
            const active = isGrantActive(grant);
            const status = active
              ? t("breakglass.active")
              : grant.revoked_at
                ? t("breakglass.revoked")
                : t("breakglass.expired");
            return (
              <li
                key={grant.id}
                data-testid={`break-glass-grant-${grant.id}`}
                className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm"
              >
                <span className="flex min-w-0 flex-col">
                  <span className="font-medium">
                    {grant.user_email} · {status}
                  </span>
                  {grant.user_name ? (
                    <span className="text-xs text-muted-foreground">{grant.user_name}</span>
                  ) : null}
                  <span className="text-xs text-muted-foreground">{grant.reason}</span>
                  <span className="text-xs text-muted-foreground">
                    {t("breakglass.expires", {
                      date: new Date(grant.expires_at).toLocaleString(locale, {
                        dateStyle: "short",
                        timeStyle: "short",
                      }),
                    })}
                  </span>
                </span>
                <span className="flex flex-wrap items-center gap-2">
                  {active ? (
                    <>
                      <Link
                        href={`/admin/break-glass/${grant.id}`}
                        className="rounded-md border border-border px-2 py-1 text-xs font-medium text-primary underline-offset-4 hover:underline"
                      >
                        {t("breakglass.view")}
                      </Link>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => revokeMutation.mutate(grant.id)}
                        disabled={revokeMutation.isPending}
                      >
                        {t("breakglass.revoke")}
                      </Button>
                    </>
                  ) : null}
                </span>
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}

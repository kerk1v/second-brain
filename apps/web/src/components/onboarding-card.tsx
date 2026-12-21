"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Circle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Help } from "@/components/help";
import { apiFetch } from "@/lib/api-client";
import { queryKeys, workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

interface OnboardingStatus {
  has_document: boolean;
  has_pinned: boolean;
  member_count: number;
  ai_configured: boolean;
  dismissed: boolean;
}

export function OnboardingCard({
  userId,
  workspace,
}: {
  userId: string;
  workspace: Workspace;
}) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const base = workspaceEndpoint(workspace.id);

  const query = useQuery({
    queryKey: ["onboarding", userId, workspace.id],
    queryFn: () => apiFetch<OnboardingStatus>(`${base}/onboarding`),
    retry: false,
  });

  const dismissMutation = useMutation({
    mutationFn: () =>
      apiFetch<unknown>(`${base}/preferences`, {
        method: "PUT",
        body: JSON.stringify({ onboarding_dismissed: true }),
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["onboarding", userId, workspace.id],
      });
      await queryClient.invalidateQueries({
        queryKey: queryKeys.preferences(userId, workspace.id),
      });
    },
  });

  const status = query.data;
  if (!status || status.dismissed) return null;

  const steps = [
    {
      key: "onboarding.stepNote" as const,
      done: status.has_document,
      href: `/app/${workspace.id}/notes`,
      action: "onboarding.newNote" as const,
    },
    {
      key: "onboarding.stepPin" as const,
      done: status.has_pinned,
      href: `/app/${workspace.id}`,
      action: null,
    },
    {
      key: "onboarding.stepExplore" as const,
      done: false,
      href: `/app/${workspace.id}/search`,
      action: "onboarding.openSearch" as const,
    },
    {
      key: "onboarding.stepInvite" as const,
      done: status.member_count > 1,
      href: `/app/${workspace.id}/settings#members`,
      action: "onboarding.openMembers" as const,
    },
  ];
  const doneCount = steps.filter((step) => step.done).length;

  return (
    <Card data-testid="onboarding-card">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("onboarding.title")}
          <Help helpKey="help.onboarding" />
          <span className="ml-auto text-xs font-normal text-muted-foreground">
            {t("onboarding.progress", { done: doneCount, total: steps.length })}
          </span>
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <p className="text-sm text-muted-foreground">{t("onboarding.subtitle")}</p>
        <ul className="flex flex-col gap-2">
          {steps.map((step) => (
            <li key={step.key} className="flex flex-wrap items-center gap-2 text-sm">
              {step.done ? (
                <CheckCircle2 aria-hidden="true" className="h-4 w-4 text-primary" />
              ) : (
                <Circle aria-hidden="true" className="h-4 w-4 text-muted-foreground" />
              )}
              <span className={step.done ? "text-muted-foreground line-through" : undefined}>
                {t(step.key)}
              </span>
              {step.done ? (
                <span className="text-xs text-muted-foreground">{t("onboarding.done")}</span>
              ) : null}
              {step.action ? (
                <Link
                  href={step.href}
                  className="ml-auto text-xs font-medium text-primary underline-offset-4 hover:underline"
                >
                  {t(step.action)}
                </Link>
              ) : null}
            </li>
          ))}
        </ul>
        <div>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => dismissMutation.mutate()}
            disabled={dismissMutation.isPending}
          >
            {t("onboarding.dismiss")}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Help } from "@/components/help";
import { ApiError, apiFetch } from "@/lib/api-client";
import { workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type {
  BillingStatus,
  Workspace,
  WorkspaceInvitation,
  WorkspaceMember,
} from "@/lib/types";

interface MembersPanelProps {
  userId: string;
  workspace: Workspace;
}

const ROLES = ["owner", "admin", "member", "viewer"] as const;
const INVITE_ROLES = ["admin", "member", "viewer"] as const;

function errorDetail(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.problem.detail || fallback : fallback;
}

export function MembersPanel({ userId, workspace }: MembersPanelProps) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const base = workspaceEndpoint(workspace.id);
  const canManage = workspace.role === "owner" || workspace.role === "admin";
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<(typeof INVITE_ROLES)[number]>("member");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const membersQuery = useQuery({
    queryKey: ["members", userId, workspace.id],
    queryFn: () => apiFetch<WorkspaceMember[]>(`${base}/members`),
  });
  const invitationsQuery = useQuery({
    queryKey: ["invitations", userId, workspace.id],
    queryFn: () =>
      apiFetch<{ items: WorkspaceInvitation[] }>(`${base}/invitations`),
    enabled: canManage,
  });
  const billingQuery = useQuery({
    queryKey: ["billing-status", userId, workspace.id],
    queryFn: () => apiFetch<BillingStatus>(`${base}/billing`),
    enabled: canManage,
  });

  async function invalidate() {
    await queryClient.invalidateQueries({ queryKey: ["members", userId, workspace.id] });
    await queryClient.invalidateQueries({
      queryKey: ["invitations", userId, workspace.id],
    });
    await queryClient.invalidateQueries({
      queryKey: ["billing-status", userId, workspace.id],
    });
  }

  const inviteMutation = useMutation({
    mutationFn: () =>
      apiFetch<WorkspaceInvitation>(`${base}/invitations`, {
        method: "POST",
        body: JSON.stringify({ email: inviteEmail.trim(), role: inviteRole }),
      }),
    onSuccess: async () => {
      setError(null);
      setMessage(t("members.invited", { email: inviteEmail.trim() }));
      setInviteEmail("");
      await invalidate();
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("members.inviteFailed")));
      void queryClient.invalidateQueries({
        queryKey: ["billing-status", userId, workspace.id],
      });
    },
  });

  const roleMutation = useMutation({
    mutationFn: ({ memberId, role }: { memberId: string; role: string }) =>
      apiFetch<WorkspaceMember>(`${base}/members/${memberId}`, {
        method: "PATCH",
        body: JSON.stringify({ role }),
      }),
    onSuccess: async () => {
      setError(null);
      setMessage(t("members.updated"));
      await invalidate();
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("members.updateFailed")));
      void invalidate();
    },
  });

  const removeMutation = useMutation({
    mutationFn: (memberId: string) =>
      apiFetch<void>(`${base}/members/${memberId}`, { method: "DELETE" }),
    onSuccess: async () => {
      setError(null);
      setMessage(t("members.removed"));
      await invalidate();
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("members.removeFailed")));
    },
  });

  const revokeMutation = useMutation({
    mutationFn: (invitationId: string) =>
      apiFetch<void>(`${base}/invitations/${invitationId}`, { method: "DELETE" }),
    onSuccess: async () => {
      setError(null);
      setMessage(t("members.revoked"));
      await invalidate();
    },
    onError: (err) => {
      setMessage(null);
      setError(errorDetail(err, t("members.revokeFailed")));
    },
  });

  function onInvite(event: FormEvent) {
    event.preventDefault();
    if (!inviteEmail.trim()) return;
    setError(null);
    setMessage(null);
    inviteMutation.mutate();
  }

  const members = membersQuery.data ?? [];
  const invitations = invitationsQuery.data?.items ?? [];
  const canInvite = Boolean(canManage && billingQuery.data?.can_add_members);

  return (
    <Card id="members">
      <CardHeader>
        <CardTitle>{t("members.title")}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <p className="text-sm text-muted-foreground">{t("members.subtitle")}</p>
        {membersQuery.isLoading ? (
          <p role="status" className="text-sm text-muted-foreground">
            {t("common.loading")}
          </p>
        ) : null}
        {membersQuery.isError ? (
          <p role="alert" className="text-sm text-destructive">
            {t("members.loadFailed")}
          </p>
        ) : null}
        {members.length > 0 ? (
          <ul className="flex flex-col divide-y divide-border">
            {members.map((member) => {
              const name = member.display_name || member.email;
              const lockedOwner =
                member.role === "owner" && workspace.role !== "owner";
              return (
                <li
                  key={member.user_id}
                  className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm"
                >
                  <span className="flex min-w-0 flex-col">
                    <span className="font-medium">{name}</span>
                    <span className="truncate text-xs text-muted-foreground">
                      {member.email}
                    </span>
                  </span>
                  {canManage ? (
                    <span className="flex flex-wrap items-center gap-2">
                      <select
                        aria-label={t("members.roleNamed", { name })}
                        value={member.role}
                        disabled={lockedOwner || roleMutation.isPending}
                        onChange={(event) =>
                          roleMutation.mutate({
                            memberId: member.user_id,
                            role: event.target.value,
                          })
                        }
                        className="h-8 rounded-md border border-border bg-card px-2 text-xs"
                      >
                        {ROLES.map((role) => (
                          <option
                            key={role}
                            value={role}
                            disabled={role === "owner" && workspace.role !== "owner"}
                          >
                            {role}
                          </option>
                        ))}
                      </select>
                      {member.user_id !== userId ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={t("members.removeNamed", { name })}
                          onClick={() => removeMutation.mutate(member.user_id)}
                          disabled={removeMutation.isPending}
                        >
                          {t("members.remove")}
                        </Button>
                      ) : null}
                    </span>
                  ) : (
                    <span className="text-xs text-muted-foreground">{member.role}</span>
                  )}
                </li>
              );
            })}
          </ul>
        ) : null}

        {canManage ? (
          <>
            {invitations.length > 0 ? (
              <div className="flex flex-col gap-2">
                <h3 className="text-sm font-medium">{t("members.pending")}</h3>
                <ul className="flex flex-col divide-y divide-border">
                  {invitations.map((invitation) => (
                    <li
                      key={invitation.id}
                      className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm"
                    >
                      <span className="flex flex-col">
                        <span>{invitation.email}</span>
                        <span className="text-xs text-muted-foreground">
                          {invitation.role}
                        </span>
                      </span>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={t("members.revokeNamed", { email: invitation.email })}
                        onClick={() => revokeMutation.mutate(invitation.id)}
                        disabled={revokeMutation.isPending}
                      >
                        {t("members.revoke")}
                      </Button>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            {billingQuery.data && !billingQuery.data.can_add_members ? (
              <p data-testid="member-limit-note" className="text-sm text-muted-foreground">
                {t("members.planLimitReached")}
              </p>
            ) : null}
            {canInvite ? (
            <form onSubmit={onInvite} className="flex flex-wrap items-end gap-3">
              <span className="inline-flex items-start gap-1">
<label className="flex flex-col gap-1 text-sm">
                <span>{t("members.inviteEmail")}</span>
                <Input
                  type="email"
                  required
                  value={inviteEmail}
                  onChange={(event) => setInviteEmail(event.target.value)}
                  className="w-64"
                />
              </label>
              <Help helpKey="help.membersInvite" />
              </span>
              <span className="inline-flex items-start gap-1">
                <label className="flex flex-col gap-1 text-sm">
                  <span>{t("members.inviteRole")}</span>
                  <select
                    aria-label={t("members.inviteRole")}
                    value={inviteRole}
                    onChange={(event) =>
                      setInviteRole(event.target.value as (typeof INVITE_ROLES)[number])
                    }
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    {INVITE_ROLES.map((role) => (
                      <option key={role} value={role}>
                        {role}
                      </option>
                    ))}
                  </select>
                </label>
                <Help helpKey="help.membersRole" />
              </span>
              <Button type="submit" disabled={inviteMutation.isPending}>
                {inviteMutation.isPending ? t("common.loading") : t("members.sendInvite")}
              </Button>
            </form>
            ) : null}
          </>
        ) : null}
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

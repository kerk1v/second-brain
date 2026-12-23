"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { AISettings } from "@/components/ai-settings";
import { PasswordPanel } from "@/components/password-panel";
import { DataPanel } from "@/components/data-panel";
import { ThemePicker } from "@/components/theme-picker";
import { MembersPanel } from "@/components/members-panel";
import { BillingPanel } from "@/components/billing-panel";
import { LegalFooter } from "@/components/legal-pages";
import { SpacesPanel } from "@/components/spaces-panel";
import { TagsPanel } from "@/components/tags-panel";
import { ApiError, apiFetch } from "@/lib/api-client";
import { queryKeys, workspaceEndpoint } from "@/lib/documents";
import { LanguageSelect } from "@/components/language-select";
import { Help } from "@/components/help";
import { useI18n } from "@/lib/i18n";
import type {
  NotificationList,
  Preferences,
  Reminder,
  Workspace,
} from "@/lib/types";

interface SettingsViewProps {
  userId: string;
  workspace: Workspace;
  minPasswordLength?: number;
}

function formatDateTime(value: string, locale: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  try {
    return date.toLocaleString(locale === "es" ? "es-ES" : "en-GB", {
      dateStyle: "medium",
      timeStyle: "short",
    });
  } catch {
    return value;
  }
}

export function SettingsView({
  userId,
  workspace,
  minPasswordLength = 10,
}: SettingsViewProps) {
  const { t, locale } = useI18n();
  const router = useRouter();
  const queryClient = useQueryClient();
  const base = workspaceEndpoint(workspace.id);
  const canWrite = workspace.role !== "viewer";
  const [quietEnabled, setQuietEnabled] = useState(true);
  const [quietStart, setQuietStart] = useState("22:00");
  const [quietEnd, setQuietEnd] = useState("08:00");
  const [timezone, setTimezone] = useState("UTC");
  const [prefsLoaded, setPrefsLoaded] = useState(false);
  const [prefsMessage, setPrefsMessage] = useState<string | null>(null);
  const [reminderMessage, setReminderMessage] = useState("");
  const [reminderWhen, setReminderWhen] = useState("");
  const [reminderMessageStatus, setReminderMessageStatus] = useState<string | null>(null);
  const [workspaceName, setWorkspaceName] = useState(workspace.name);
  const [workspaceMessage, setWorkspaceMessage] = useState<string | null>(null);
  const [workspaceError, setWorkspaceError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [renaming, setRenaming] = useState(false);

  async function renameWorkspace(event: FormEvent) {
    event.preventDefault();
    const trimmed = workspaceName.trim();
    if (!trimmed || trimmed === workspace.name) return;
    setRenaming(true);
    setWorkspaceMessage(null);
    setWorkspaceError(null);
    try {
      const updated = await apiFetch<Workspace>(`/v1/workspaces/${workspace.id}`, {
        method: "PATCH",
        body: JSON.stringify({ name: trimmed }),
      });
      setWorkspaceName(updated.name);
      setWorkspaceMessage(t("workspace.renamed"));
      router.refresh();
    } catch (err) {
      setWorkspaceError(
        err instanceof ApiError ? err.problem.detail : t("workspace.renameFailed"),
      );
    } finally {
      setRenaming(false);
    }
  }

  async function deleteWorkspace() {
    setDeleting(true);
    setWorkspaceError(null);
    try {
      await apiFetch<void>(`/v1/workspaces/${workspace.id}`, { method: "DELETE" });
      router.push("/app");
      router.refresh();
    } catch (err) {
      setWorkspaceError(
        err instanceof ApiError ? err.problem.detail : t("workspace.deleteFailed"),
      );
      setConfirmDelete(false);
      setDeleting(false);
    }
  }

  const prefsQuery = useQuery({
    queryKey: queryKeys.preferences(userId, workspace.id),
    queryFn: () => apiFetch<Preferences>(`${base}/preferences`),
  });
  const notificationsQuery = useQuery({
    queryKey: queryKeys.notifications(userId, workspace.id),
    queryFn: () => apiFetch<NotificationList>(`${base}/notifications`),
  });
  const remindersQuery = useQuery({
    queryKey: queryKeys.reminders(userId, workspace.id),
    queryFn: () => apiFetch<Reminder[]>(`${base}/reminders`),
  });

  useEffect(() => {
    if (prefsQuery.data && !prefsLoaded) {
      // One-time form hydration from the preferences query result.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setQuietEnabled(prefsQuery.data.quiet_hours_enabled);
      setQuietStart(prefsQuery.data.quiet_hours_start);
      setQuietEnd(prefsQuery.data.quiet_hours_end);
      setTimezone(prefsQuery.data.timezone);
      setPrefsLoaded(true);
    }
  }, [prefsQuery.data, prefsLoaded]);

  const prefsMutation = useMutation({
    mutationFn: () =>
      apiFetch<Preferences>(`${base}/preferences`, {
        method: "PUT",
        body: JSON.stringify({
          quiet_hours_enabled: quietEnabled,
          quiet_hours_start: quietStart,
          quiet_hours_end: quietEnd,
          timezone,
        }),
      }),
    onSuccess: async () => {
      setPrefsMessage(t("settings.preferencesSaved"));
      await queryClient.invalidateQueries({
        queryKey: queryKeys.preferences(userId, workspace.id),
      });
    },
  });

  const readMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`${base}/notifications/${id}/read`, { method: "POST" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: queryKeys.notifications(userId, workspace.id),
      });
    },
  });

  const reminderCreateMutation = useMutation({
    mutationFn: () =>
      apiFetch<Reminder>(`${base}/reminders`, {
        method: "POST",
        body: JSON.stringify({
          message: reminderMessage,
          remind_at: new Date(reminderWhen).toISOString(),
          timezone:
            typeof Intl !== "undefined"
              ? Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"
              : "UTC",
        }),
      }),
    onSuccess: async () => {
      setReminderMessage("");
      setReminderWhen("");
      setReminderMessageStatus(t("settings.reminderCreated"));
      await queryClient.invalidateQueries({
        queryKey: queryKeys.reminders(userId, workspace.id),
      });
    },
    onError: () => setReminderMessageStatus(t("settings.reminderFailed")),
  });

  const cancelReminderMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<void>(`${base}/reminders/${id}`, { method: "DELETE" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: queryKeys.reminders(userId, workspace.id),
      });
    },
  });

  function savePrefs(event: FormEvent) {
    event.preventDefault();
    setPrefsMessage(null);
    prefsMutation.mutate();
  }

  function createReminder(event: FormEvent) {
    event.preventDefault();
    if (!reminderWhen) return;
    setReminderMessageStatus(null);
    reminderCreateMutation.mutate();
  }

  const prefsError = prefsMutation.error
    ? prefsMutation.error instanceof ApiError
      ? prefsMutation.error.problem.detail
      : t("settings.preferencesFailed")
    : null;

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold">{t("settings.title")}</h1>

      {prefsQuery.isLoading ? (
        <p role="status" className="text-sm text-muted-foreground">
          {t("settings.loading")}
        </p>
      ) : null}
      {prefsQuery.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {t("settings.loadFailed")}
        </p>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>{t("settings.preferences")}</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={savePrefs} className="flex flex-col gap-4">
            <span className="flex items-center gap-2">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={quietEnabled}
                  onChange={(event) => setQuietEnabled(event.target.checked)}
                />
                {t("settings.quietHours")}
              </label>
              <Help helpKey="help.quietHours" />
            </span>
            <div className="flex flex-wrap gap-4">
              <label className="flex flex-col gap-1 text-sm">
                <span>{t("settings.quietStart")}</span>
                <Input
                  type="time"
                  value={quietStart}
                  onChange={(event) => setQuietStart(event.target.value)}
                  className="w-32"
                />
              </label>
              <label className="flex flex-col gap-1 text-sm">
                <span>{t("settings.quietEnd")}</span>
                <Input
                  type="time"
                  value={quietEnd}
                  onChange={(event) => setQuietEnd(event.target.value)}
                  className="w-32"
                />
              </label>
              <span className="inline-flex items-start gap-1">
<label className="flex flex-col gap-1 text-sm">
                <span>{t("settings.timezone")}</span>
                <Input
                  value={timezone}
                  onChange={(event) => setTimezone(event.target.value)}
                  className="w-48"
                />
              </label>
              <Help helpKey="help.timezone" />
              </span>
            </div>
            <div className="flex items-center gap-3">
              <Button type="submit" disabled={prefsMutation.isPending}>
                {prefsMutation.isPending
                  ? t("settings.savingPreferences")
                  : t("settings.savePreferences")}
              </Button>
              {prefsMessage ? (
                <span role="status" className="text-sm text-muted-foreground">
                  {prefsMessage}
                </span>
              ) : null}
            </div>
            {prefsError ? (
              <p role="alert" className="text-sm text-destructive">
                {prefsError}
              </p>
            ) : null}
            <div className="flex items-center gap-2 text-sm">
              <span>{t("settings.language")}</span>
              <span id="settings-language">
                <LanguageSelect />
              </span>
              <Help helpKey="help.language" />
            </div>
          </form>
        </CardContent>
      </Card>

      <Card id="appearance">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            {t("settings.appearance")}
            <Help helpKey="help.theme" />
          </CardTitle>
        </CardHeader>
        <CardContent>
          <ThemePicker />
        </CardContent>
      </Card>

      <PasswordPanel minPasswordLength={minPasswordLength} />
      <DataPanel userId={userId} workspace={workspace} />

      <section id="notifications" className="flex flex-col gap-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              {t("settings.notifications")}
              <Help helpKey="help.notifications" />
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {notificationsQuery.data ? (
              <p className="text-sm text-muted-foreground">
                {t("settings.unread", { count: notificationsQuery.data.unread_count })}
              </p>
            ) : null}
            {notificationsQuery.data?.items.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                {t("settings.noNotifications")}
              </p>
            ) : null}
            <ul className="flex flex-col divide-y divide-border">
              {(notificationsQuery.data?.items ?? []).map((item) => (
                <li key={item.id} className="flex flex-col gap-1 py-2">
                  <span className="font-medium">{item.title}</span>
                  {item.body ? <span className="text-sm">{item.body}</span> : null}
                  <span className="text-xs text-muted-foreground">
                    {formatDateTime(item.created_at, locale)}
                  </span>
                  {!item.read_at ? (
                    <div>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => readMutation.mutate(item.id)}
                        disabled={readMutation.isPending}
                      >
                        {t("settings.markRead")}
                      </Button>
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </section>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            {t("settings.reminders")}
            <Help helpKey="help.editorReminder" />
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {canWrite ? (
            <form onSubmit={createReminder} className="flex flex-wrap items-end gap-2">
              <label className="flex flex-col gap-1 text-sm">
                <span>{t("settings.reminderMessage")}</span>
                <Input
                  value={reminderMessage}
                  onChange={(event) => setReminderMessage(event.target.value)}
                  placeholder={t("editor.reminderPlaceholder")}
                />
              </label>
              <label className="flex flex-col gap-1 text-sm">
                <span>{t("settings.reminderTime")}</span>
                <Input
                  type="datetime-local"
                  value={reminderWhen}
                  onChange={(event) => setReminderWhen(event.target.value)}
                />
              </label>
              <Button type="submit" disabled={!reminderWhen || reminderCreateMutation.isPending}>
                {t("settings.createReminder")}
              </Button>
            </form>
          ) : null}
          {reminderMessageStatus ? (
            <p role="status" className="text-sm text-muted-foreground">
              {reminderMessageStatus}
            </p>
          ) : null}
          {(remindersQuery.data ?? []).length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("settings.noReminders")}</p>
          ) : (
            <ul className="flex flex-col divide-y divide-border">
              {(remindersQuery.data ?? []).map((reminder) => (
                <li key={reminder.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <div className="flex flex-col">
                    <span className="text-sm">
                      {reminder.message || t("editor.reminder")}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {formatDateTime(reminder.remind_at, locale)} · {reminder.status}
                    </span>
                  </div>
                  {canWrite && reminder.status === "scheduled" ? (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => cancelReminderMutation.mutate(reminder.id)}
                      disabled={cancelReminderMutation.isPending}
                    >
                      {t("settings.cancelReminder")}
                    </Button>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {workspace.role === "owner" ? (
        <Card id="workspace">
          <CardHeader>
            <CardTitle>{t("workspace.settingsTitle")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-5 text-sm">
            <form onSubmit={renameWorkspace} className="flex flex-wrap items-end gap-2">
              <label className="flex min-w-[14rem] flex-1 flex-col gap-1">
                <span className="text-xs text-muted-foreground">
                  {t("workspace.nameLabel")}
                </span>
                <Input
                  value={workspaceName}
                  maxLength={80}
                  onChange={(event) => setWorkspaceName(event.target.value)}
                  disabled={renaming || deleting}
                />
              </label>
              <Button
                type="submit"
                size="sm"
                disabled={renaming || deleting || !workspaceName.trim() || workspaceName.trim() === workspace.name}
              >
                {t("workspace.rename")}
              </Button>
            </form>
            <div className="flex flex-col gap-2 rounded-md border border-destructive/40 p-3">
              <p className="font-medium text-destructive">{t("workspace.dangerTitle")}</p>
              <p className="text-xs text-muted-foreground">
                {t("workspace.dangerBody")}
              </p>
              {confirmDelete ? (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs">
                    {t("workspace.confirmDelete", { name: workspace.name })}
                  </span>
                  <Button
                    type="button"
                    variant="destructive"
                    size="sm"
                    onClick={() => void deleteWorkspace()}
                    disabled={deleting}
                  >
                    {deleting
                      ? t("workspace.deleting")
                      : t("workspace.deleteConfirmButton")}
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setConfirmDelete(false)}
                    disabled={deleting}
                  >
                    {t("common.cancel")}
                  </Button>
                </div>
              ) : (
                <div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setConfirmDelete(true)}
                  >
                    {t("workspace.delete")}
                  </Button>
                </div>
              )}
            </div>
            {workspaceMessage ? (
              <p role="status" className="text-xs text-muted-foreground">
                {workspaceMessage}
              </p>
            ) : null}
            {workspaceError ? (
              <p role="alert" className="text-xs text-destructive">
                {workspaceError}
              </p>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      <h2 className="text-xl font-semibold">{t("settings.manageSpaces")}</h2>
      <BillingPanel userId={userId} workspace={workspace} />
      <SpacesPanel userId={userId} workspace={workspace} />
      <TagsPanel userId={userId} workspace={workspace} />
      {workspace.role !== "viewer" ? (
        <MembersPanel userId={userId} workspace={workspace} />
      ) : null}
      {workspace.role !== "viewer" ? (
        <div id="ai">
          <AISettings userId={userId} workspace={workspace} />
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>{t("settings.helpAndLegal")}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3 text-sm">
          {workspace.role !== "viewer" ? (
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-muted-foreground">{t("settings.supportBoxBody")}</span>
              <Link
                href={`/app/${workspace.id}/support`}
                className="font-medium text-primary underline-offset-4 hover:underline"
              >
                {t("settings.openSupport")}
              </Link>
            </div>
          ) : null}
          <LegalFooter supportHref={workspace.role === "viewer" ? undefined : `/app/${workspace.id}/support`} />
        </CardContent>
      </Card>
    </div>
  );
}

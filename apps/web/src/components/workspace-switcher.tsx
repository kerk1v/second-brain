"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Check, ChevronDown, Plus, Trash2 } from "lucide-react";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ApiError, apiFetch } from "@/lib/api-client";
import type { Workspace } from "@/lib/types";
import { useI18n } from "@/lib/i18n";

interface WorkspaceSwitcherProps {
  workspaces: Workspace[];
  current: Workspace;
}

export function WorkspaceSwitcher({ workspaces, current }: WorkspaceSwitcherProps) {
  const router = useRouter();
  const { t } = useI18n();
  const [menuOpen, setMenuOpen] = useState(false);
  const [switching, setSwitching] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [deletingTarget, setDeletingTarget] = useState<Workspace | null>(null);
  const [name, setName] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function switchTo(workspace: Workspace) {
    setMenuOpen(false);
    if (workspace.id === current.id) return;
    setSwitching(workspace.id);
    router.push(`/app/${workspace.id}`);
  }

  function openCreate() {
    setMenuOpen(false);
    setName("");
    setError(null);
    setCreating(true);
  }

  function openDelete(workspace: Workspace) {
    setMenuOpen(false);
    setError(null);
    setDeletingTarget(workspace);
  }

  async function createWorkspace(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    setPending(true);
    setError(null);
    try {
      const created = await apiFetch<Workspace>("/v1/workspaces", {
        method: "POST",
        body: JSON.stringify({ name: trimmed }),
      });
      setCreating(false);
      router.push(`/app/${created.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.problem.detail : t("workspace.createFailed"));
    } finally {
      setPending(false);
    }
  }

  async function deleteWorkspace() {
    const target = deletingTarget;
    if (!target) return;
    setPending(true);
    setError(null);
    try {
      await apiFetch<void>(`/v1/workspaces/${target.id}`, { method: "DELETE" });
      setDeletingTarget(null);
      if (target.id === current.id) {
        const next = workspaces.find((workspace) => workspace.id !== target.id);
        if (next) router.push(`/app/${next.id}`);
        else router.push("/app");
      }
      router.refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.problem.detail : t("workspace.deleteFailed"));
    } finally {
      setPending(false);
    }
  }

  return (
    <span className="inline-flex items-center gap-1">
      <DropdownMenu.Root open={menuOpen} onOpenChange={setMenuOpen}>
        <DropdownMenu.Trigger asChild>
          <Button
            variant="outline"
            aria-label={t("workspace.switchAria", { name: current.name })}
            title={current.slug}
            disabled={switching !== null}
          >
            <span className="max-w-[14rem] truncate">{current.name}</span>
            <ChevronDown aria-hidden="true" className="h-4 w-4" />
          </Button>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content
            align="start"
            sideOffset={6}
            className="z-50 max-h-96 min-w-[16rem] max-w-[22rem] overflow-y-auto rounded-md border border-border bg-card p-1 shadow-md"
          >
            <DropdownMenu.Label className="px-2 py-1.5 text-xs font-medium text-muted-foreground">
              {t("workspace.label")}
            </DropdownMenu.Label>
            {workspaces.map((workspace) => (
              <div key={workspace.id} className="flex items-center gap-1">
                <DropdownMenu.Item
                  onSelect={() => switchTo(workspace)}
                  className="flex min-w-0 flex-1 cursor-pointer items-center justify-between gap-2 rounded-sm px-2 py-1.5 text-sm outline-none data-[highlighted]:bg-muted"
                >
                  <span className="flex min-w-0 flex-col">
                    <span className="truncate">{workspace.name}</span>
                    <span className="truncate text-[11px] text-muted-foreground">
                      {workspace.slug}
                    </span>
                  </span>
                  {workspace.id === current.id ? (
                    <Check aria-label={t("workspace.current")} className="h-4 w-4 shrink-0" />
                  ) : null}
                </DropdownMenu.Item>
                {workspace.role === "owner" && workspaces.length > 1 ? (
                  <button
                    type="button"
                    aria-label={t("workspace.deleteNamed", { name: workspace.slug })}
                    title={t("workspace.deleteNamed", { name: workspace.slug })}
                    onClick={() => openDelete(workspace)}
                    className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-sm text-muted-foreground hover:bg-muted hover:text-destructive focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <Trash2 aria-hidden="true" className="h-4 w-4" />
                  </button>
                ) : null}
              </div>
            ))}
            <DropdownMenu.Separator className="my-1 h-px bg-border" />
            <DropdownMenu.Item
              onSelect={openCreate}
              className="flex cursor-pointer items-center gap-2 rounded-sm px-2 py-1.5 text-sm outline-none data-[highlighted]:bg-muted"
            >
              <Plus aria-hidden="true" className="h-4 w-4" />
              {t("workspace.new")}
            </DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <Help helpKey="help.workspaceSwitch" />
      {creating ? (
        <div
          role="dialog"
          aria-label={t("workspace.createTitle")}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        >
          <form
            onSubmit={createWorkspace}
            className="flex w-full max-w-sm flex-col gap-3 rounded-lg border border-border bg-card p-4 text-card-foreground shadow-lg"
          >
            <h2 className="text-base font-semibold">{t("workspace.createTitle")}</h2>
            <label className="flex flex-col gap-1 text-sm">
              <span>{t("workspace.nameLabel")}</span>
              <Input
                autoFocus
                value={name}
                maxLength={80}
                placeholder={t("workspace.namePlaceholder")}
                onChange={(event) => setName(event.target.value)}
                disabled={pending}
              />
            </label>
            {error ? (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            ) : null}
            <div className="flex items-center justify-end gap-2">
              <Button
                type="button"
                variant="ghost"
                onClick={() => setCreating(false)}
                disabled={pending}
              >
                {t("common.cancel")}
              </Button>
              <Button type="submit" disabled={pending || !name.trim()}>
                {pending ? t("workspace.creating") : t("workspace.create")}
              </Button>
            </div>
          </form>
        </div>
      ) : null}
      {deletingTarget ? (
        <div
          role="dialog"
          aria-label={t("workspace.deleteDialogTitle")}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        >
          <div className="flex w-full max-w-sm flex-col gap-3 rounded-lg border border-border bg-card p-4 text-card-foreground shadow-lg">
            <h2 className="text-base font-semibold">{t("workspace.deleteDialogTitle")}</h2>
            <p className="text-sm">
              {t("workspace.deleteDialogBody", {
                name: deletingTarget.name,
                slug: deletingTarget.slug,
              })}
            </p>
            {error ? (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            ) : null}
            <div className="flex items-center justify-end gap-2">
              <Button
                type="button"
                variant="ghost"
                onClick={() => setDeletingTarget(null)}
                disabled={pending}
              >
                {t("common.cancel")}
              </Button>
              <Button
                type="button"
                variant="destructive"
                onClick={() => void deleteWorkspace()}
                disabled={pending}
              >
                {pending
                  ? t("workspace.deleting")
                  : t("workspace.deleteConfirmButton")}
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </span>
  );
}

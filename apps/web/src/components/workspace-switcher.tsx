"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Check, ChevronDown, Plus } from "lucide-react";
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
  const [switching, setSwitching] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function switchTo(workspace: Workspace) {
    if (workspace.id === current.id) return;
    setSwitching(workspace.id);
    router.push(`/app/${workspace.id}`);
  }

  function openCreate() {
    setName("");
    setError(null);
    setCreating(true);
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

  return (
    <span className="inline-flex items-center gap-1">
      <DropdownMenu.Root>
        <DropdownMenu.Trigger asChild>
          <Button
            variant="outline"
            aria-label={t("workspace.switchAria", { name: current.name })}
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
            className="z-50 min-w-[14rem] rounded-md border border-border bg-card p-1 shadow-md"
          >
            <DropdownMenu.Label className="px-2 py-1.5 text-xs font-medium text-muted-foreground">
              {t("workspace.label")}
            </DropdownMenu.Label>
            {workspaces.map((workspace) => (
              <DropdownMenu.Item
                key={workspace.id}
                onSelect={() => switchTo(workspace)}
                className="flex cursor-pointer items-center justify-between gap-2 rounded-sm px-2 py-1.5 text-sm outline-none data-[highlighted]:bg-muted"
              >
                <span className="truncate">{workspace.name}</span>
                {workspace.id === current.id ? (
                  <Check aria-label={t("workspace.current")} className="h-4 w-4" />
                ) : null}
              </DropdownMenu.Item>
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
    </span>
  );
}

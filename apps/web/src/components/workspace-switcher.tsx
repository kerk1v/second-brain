"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Check, ChevronDown } from "lucide-react";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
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

  function switchTo(workspace: Workspace) {
    if (workspace.id === current.id) return;
    setSwitching(workspace.id);
    router.push(`/app/${workspace.id}`);
  }

  if (workspaces.length <= 1) {
    return (
      <span className="inline-flex items-center rounded-md border border-border bg-card px-3 py-2 text-sm font-medium">
        {current.name}
      </span>
    );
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
            Workspaces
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
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <Help helpKey="help.workspaceSwitch" />
    </span>
  );
}

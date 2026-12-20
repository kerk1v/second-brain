import { redirect } from "next/navigation";
import type { ReactNode } from "react";
import { WorkspaceShell } from "@/components/workspace-shell";
import { WorkspaceUnavailable } from "@/components/workspace-unavailable";
import { getAuthMode } from "@/lib/auth-mode";
import { getMeServer, getWorkspaceThemeServer } from "@/lib/server";
import type { Workspace } from "@/lib/types";

export const dynamic = "force-dynamic";

interface WorkspaceLayoutProps {
  params: Promise<{ workspace: string }>;
  children: ReactNode;
}

export default async function WorkspaceLayout({
  params,
  children,
}: WorkspaceLayoutProps) {
  const { workspace: workspaceId } = await params;
  const me = await getMeServer();
  if (!me) {
    redirect("/sign-in");
  }
  const workspace: Workspace | undefined = me.workspaces.find(
    (item) => item.id === workspaceId,
  );
  if (!workspace) {
    return <WorkspaceUnavailable />;
  }
  const initialTheme = await getWorkspaceThemeServer(workspace.id);
  return (
    <WorkspaceShell
      me={me}
      workspace={workspace}
      devMode={getAuthMode() === "dev"}
      initialTheme={initialTheme}
    >
      {children}
    </WorkspaceShell>
  );
}

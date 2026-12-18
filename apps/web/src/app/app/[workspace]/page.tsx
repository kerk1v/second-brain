import Link from "next/link";
import { redirect } from "next/navigation";
import { AppHeader } from "@/components/app-header";
import { DocumentsPanel } from "@/components/documents-panel";
import { WorkspaceSwitcher } from "@/components/workspace-switcher";
import { getAuthMode } from "@/lib/auth-mode";
import { apiServerFetch } from "@/lib/server";
import type { MeResponse, Workspace } from "@/lib/types";

export const dynamic = "force-dynamic";

async function loadMe(): Promise<MeResponse | null> {
  let response: Response;
  try {
    response = await apiServerFetch("/v1/me");
  } catch {
    return null;
  }
  if (!response.ok) return null;
  return (await response.json()) as MeResponse;
}

interface WorkspacePageProps {
  params: Promise<{ workspace: string }>;
}

export default async function WorkspacePage({ params }: WorkspacePageProps) {
  const { workspace: workspaceId } = await params;
  const me = await loadMe();
  if (!me) {
    redirect("/sign-in");
  }
  const workspace: Workspace | undefined = me.workspaces.find(
    (item) => item.id === workspaceId,
  );
  if (!workspace) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-3 p-6">
        <h1 className="text-2xl font-semibold">Workspace not available</h1>
        <p className="text-sm text-muted-foreground">
          You do not have access to this workspace, or it no longer exists.
        </p>
        <Link className="text-sm underline" href="/app">
          Go to your workspaces
        </Link>
      </main>
    );
  }
  return (
    <>
      <AppHeader
        workspaceName={workspace.name}
        userEmail={me.user.email}
        devMode={getAuthMode() === "dev"}
      >
        <WorkspaceSwitcher workspaces={me.workspaces} current={workspace} />
      </AppHeader>
      <main className="mx-auto max-w-5xl px-4 py-6">
        <DocumentsPanel userId={me.user.id} workspace={workspace} />
      </main>
    </>
  );
}

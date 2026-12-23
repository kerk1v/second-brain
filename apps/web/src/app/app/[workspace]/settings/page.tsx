import { redirect } from "next/navigation";
import { SettingsView } from "@/components/settings-view";
import { apiServerFetch, getMeServer } from "@/lib/server";
import type { Workspace } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function SettingsPage({
  params,
}: {
  params: Promise<{ workspace: string }>;
}) {
  const { workspace: workspaceId } = await params;
  const me = await getMeServer();
  if (!me) redirect("/sign-in");
  const workspace = me.workspaces.find((item) => item.id === workspaceId) as
    | Workspace
    | undefined;
  if (!workspace) redirect("/app");
  let minPasswordLength = 10;
  try {
    const response = await apiServerFetch("/v1/auth/options", {}, null);
    if (response.ok) {
      const options = (await response.json()) as { min_password_length?: number };
      minPasswordLength = options.min_password_length ?? 10;
    }
  } catch {
    // Keep the default when the options endpoint is unavailable.
  }
  return (
    <SettingsView
      userId={me.user.id}
      workspace={workspace}
      minPasswordLength={minPasswordLength}
    />
  );
}

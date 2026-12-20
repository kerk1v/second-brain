import { redirect } from "next/navigation";
import { NowView } from "@/components/now-view";
import { getMeServer } from "@/lib/server";
import type { Workspace } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function WorkspaceHomePage({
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
  const userName = me.user.display_name || me.user.email.split("@")[0];
  return <NowView userId={me.user.id} workspace={workspace} userName={userName} />;
}

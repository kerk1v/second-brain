import { redirect } from "next/navigation";
import { SupportView } from "@/components/support-view";
import { getMeServer } from "@/lib/server";
import type { Workspace } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function SupportPage({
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
  return <SupportView userId={me.user.id} workspace={workspace} />;
}

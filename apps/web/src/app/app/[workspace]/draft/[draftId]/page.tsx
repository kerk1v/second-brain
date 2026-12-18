import { redirect } from "next/navigation";
import { DraftEditor } from "@/components/document-drafts";
import { getMeServer } from "@/lib/server";
import type { Workspace } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function DraftPage({
  params,
}: {
  params: Promise<{ workspace: string; draftId: string }>;
}) {
  const { workspace: workspaceId, draftId } = await params;
  const me = await getMeServer();
  if (!me) redirect("/sign-in");
  const workspace = me.workspaces.find((item) => item.id === workspaceId) as
    | Workspace
    | undefined;
  if (!workspace) redirect("/app");
  return (
    <DraftEditor userId={me.user.id} workspace={workspace} draftId={draftId} />
  );
}

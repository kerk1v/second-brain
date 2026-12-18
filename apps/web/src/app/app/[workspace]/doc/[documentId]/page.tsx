import { redirect } from "next/navigation";
import { DocumentEditor } from "@/components/document-editor";
import { getMeServer } from "@/lib/server";
import type { Workspace } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function DocumentPage({
  params,
}: {
  params: Promise<{ workspace: string; documentId: string }>;
}) {
  const { workspace: workspaceId, documentId } = await params;
  const me = await getMeServer();
  if (!me) redirect("/sign-in");
  const workspace = me.workspaces.find((item) => item.id === workspaceId) as
    | Workspace
    | undefined;
  if (!workspace) redirect("/app");
  return (
    <DocumentEditor
      userId={me.user.id}
      workspace={workspace}
      documentId={documentId}
    />
  );
}

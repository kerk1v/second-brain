import { redirect } from "next/navigation";
import { GraphView } from "@/components/graph-view";
import { getMeServer } from "@/lib/server";
import type { Workspace } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function GraphPage({
  params,
  searchParams,
}: {
  params: Promise<{ workspace: string }>;
  searchParams: Promise<{ document_id?: string }>;
}) {
  const { workspace: workspaceId } = await params;
  const { document_id: documentId } = await searchParams;
  const me = await getMeServer();
  if (!me) redirect("/sign-in");
  const workspace = me.workspaces.find((item) => item.id === workspaceId) as
    | Workspace
    | undefined;
  if (!workspace) redirect("/app");
  return (
    <GraphView
      userId={me.user.id}
      workspace={workspace}
      initialDocumentId={documentId ?? null}
    />
  );
}

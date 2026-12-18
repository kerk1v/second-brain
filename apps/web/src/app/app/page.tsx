import { redirect } from "next/navigation";
import { NoWorkspaceNotice } from "@/components/no-workspace-notice";
import { getMeServer } from "@/lib/server";

export const dynamic = "force-dynamic";

export default async function AppIndexPage() {
  const me = await getMeServer();
  if (!me) redirect("/sign-in");
  const first = me.workspaces[0];
  if (!first) {
    return <NoWorkspaceNotice email={me.user.email} />;
  }
  redirect(`/app/${first.id}`);
}

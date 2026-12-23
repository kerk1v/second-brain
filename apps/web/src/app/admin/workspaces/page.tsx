import { redirect } from "next/navigation";
import { AdminWorkspacesView } from "@/components/admin-workspaces-view";
import { OperatorOnlyNotice } from "@/components/operator-only-notice";
import { getMeServer } from "@/lib/server";

export const dynamic = "force-dynamic";

export default async function AdminWorkspacesPage() {
  const me = await getMeServer();
  if (!me) redirect("/sign-in");
  if (!me.user.is_operator) return <OperatorOnlyNotice />;
  return <AdminWorkspacesView />;
}

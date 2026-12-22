import { redirect } from "next/navigation";
import { AdminAuditView } from "@/components/admin-audit-view";
import { OperatorOnlyNotice } from "@/components/operator-only-notice";
import { getMeServer } from "@/lib/server";

export const dynamic = "force-dynamic";

export default async function AdminAuditPage() {
  const me = await getMeServer();
  if (!me) redirect("/sign-in");
  if (!me.user.is_operator) return <OperatorOnlyNotice />;
  return <AdminAuditView />;
}

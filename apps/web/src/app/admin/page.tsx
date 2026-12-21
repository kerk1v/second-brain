import { redirect } from "next/navigation";
import { AdminConsole } from "@/components/admin-console";
import { OperatorOnlyNotice } from "@/components/operator-only-notice";
import { getMeServer } from "@/lib/server";

export const dynamic = "force-dynamic";

export default async function AdminPage() {
  const me = await getMeServer();
  if (!me) redirect("/sign-in");
  if (!me.user.is_operator) {
    return <OperatorOnlyNotice />;
  }
  return (
    <main className="mx-auto max-w-6xl px-4 py-6">
      <AdminConsole />
    </main>
  );
}

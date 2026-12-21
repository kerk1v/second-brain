import Link from "next/link";
import { redirect } from "next/navigation";
import { AdminConsole } from "@/components/admin-console";
import { getMeServer } from "@/lib/server";

export const dynamic = "force-dynamic";

export default async function AdminPage() {
  const me = await getMeServer();
  if (!me) redirect("/sign-in");
  if (!me.user.is_operator) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 p-6">
        <h1 className="text-2xl font-semibold">Operator console</h1>
        <p role="alert" className="text-sm text-destructive">
          This area is for operators only.
        </p>
        <Link href="/app" className="text-sm font-medium text-primary underline-offset-4 hover:underline">
          Back to the app
        </Link>
      </main>
    );
  }
  return (
    <main className="mx-auto max-w-6xl px-4 py-6">
      <AdminConsole />
    </main>
  );
}

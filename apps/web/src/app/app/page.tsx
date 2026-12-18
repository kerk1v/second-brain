import { redirect } from "next/navigation";
import { apiServerFetch } from "@/lib/server";
import type { MeResponse } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function AppIndexPage() {
  let response: Response;
  try {
    response = await apiServerFetch("/v1/me");
  } catch {
    redirect("/sign-in");
  }
  if (response.status === 401) {
    redirect("/sign-in");
  }
  if (!response.ok) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 p-6">
        <h1 className="text-2xl font-semibold">Second Brain</h1>
        <p role="alert" className="text-sm text-destructive">
          Could not load your workspaces. Refresh the page to try again.
        </p>
      </main>
    );
  }
  const me = (await response.json()) as MeResponse;
  const first = me.workspaces[0];
  if (!first) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 p-6">
        <h1 className="text-2xl font-semibold">Second Brain</h1>
        <p className="text-sm text-muted-foreground">
          You are signed in as {me.user.email}, but you do not belong to a
          workspace yet. Ask a workspace owner to invite you.
        </p>
      </main>
    );
  }
  redirect(`/app/${first.id}`);
}

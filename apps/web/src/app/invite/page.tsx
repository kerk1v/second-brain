import Link from "next/link";
import { AcceptInviteButton } from "@/components/local-auth";
import { apiServerFetch, getMeServer } from "@/lib/server";

export const dynamic = "force-dynamic";

interface InvitationInfo {
  workspace_name: string;
  email: string;
  role: string;
  expires_at: string;
}

export default async function InvitePage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string }>;
}) {
  const { token } = await searchParams;
  if (!token) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 p-6">
        <h1 className="text-2xl font-semibold">Invitation</h1>
        <p role="alert" className="text-sm text-destructive">
          This invitation link is invalid or incomplete.
        </p>
        <Link href="/sign-in" className="text-sm font-medium text-primary underline-offset-4 hover:underline">
          Go to sign in
        </Link>
      </main>
    );
  }
  let invitation: InvitationInfo | null = null;
  try {
    const response = await apiServerFetch(
      `/v1/invitations/${encodeURIComponent(token)}`,
      {},
      null,
    );
    if (response.ok) invitation = (await response.json()) as InvitationInfo;
  } catch {
    invitation = null;
  }
  if (!invitation) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 p-6">
        <h1 className="text-2xl font-semibold">Invitation</h1>
        <p role="alert" className="text-sm text-destructive">
          This invitation is invalid, expired or was already used.
        </p>
        <Link href="/sign-in" className="text-sm font-medium text-primary underline-offset-4 hover:underline">
          Go to sign in
        </Link>
      </main>
    );
  }
  const me = await getMeServer();
  const emailMatches =
    me !== null && me.user.email.toLowerCase() === invitation.email.toLowerCase();
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 p-6">
      <h1 className="text-2xl font-semibold">Workspace invitation</h1>
      <p className="text-sm text-muted-foreground">
        You were invited to join <strong>{invitation.workspace_name}</strong> as{" "}
        {invitation.role}.
      </p>
      {!me ? (
        <p className="text-sm">
          <Link href="/sign-in" className="font-medium text-primary underline-offset-4 hover:underline">
            Sign in
          </Link>{" "}
          or{" "}
          <Link href="/sign-up" className="font-medium text-primary underline-offset-4 hover:underline">
            create an account
          </Link>{" "}
          with {invitation.email} to accept this invitation.
        </p>
      ) : !emailMatches ? (
        <p role="alert" className="text-sm text-destructive">
          This invitation is for {invitation.email}. Sign in with that address to accept it.
        </p>
      ) : (
        <AcceptInviteButton token={token} />
      )}
    </main>
  );
}

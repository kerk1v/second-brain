import { InviteView, type InvitationInfo } from "@/components/invite-view";
import { apiServerFetch, getMeServer } from "@/lib/server";

export const dynamic = "force-dynamic";

export default async function InvitePage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string }>;
}) {
  const { token } = await searchParams;
  let invitation: InvitationInfo | null = null;
  if (token) {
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
  }
  const me = await getMeServer();
  return (
    <InviteView
      token={token ?? ""}
      invitation={invitation}
      signedInEmail={me?.user.email ?? null}
    />
  );
}

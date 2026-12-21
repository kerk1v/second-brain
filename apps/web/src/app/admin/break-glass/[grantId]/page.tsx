import { redirect } from "next/navigation";
import { BreakGlassView } from "@/components/break-glass-view";
import { OperatorOnlyNotice } from "@/components/operator-only-notice";
import { getMeServer } from "@/lib/server";

export const dynamic = "force-dynamic";

export default async function BreakGlassPage({
  params,
}: {
  params: Promise<{ grantId: string }>;
}) {
  const { grantId } = await params;
  const me = await getMeServer();
  if (!me) redirect("/sign-in");
  if (!me.user.is_operator) return <OperatorOnlyNotice />;
  return <BreakGlassView grantId={grantId} />;
}

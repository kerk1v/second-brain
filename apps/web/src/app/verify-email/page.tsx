import { redirect } from "next/navigation";
import { VerifyEmailPanel } from "@/components/local-auth";
import { getAuthMode } from "@/lib/auth-mode";

export const dynamic = "force-dynamic";

export default async function VerifyEmailPage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string }>;
}) {
  if (getAuthMode() !== "local") redirect("/sign-in");
  const { token } = await searchParams;
  return <VerifyEmailPanel token={token ?? ""} />;
}

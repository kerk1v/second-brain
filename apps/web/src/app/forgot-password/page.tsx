import { redirect } from "next/navigation";
import { ForgotPasswordForm } from "@/components/local-auth";
import { getAuthMode } from "@/lib/auth-mode";

export const dynamic = "force-dynamic";

export default function ForgotPasswordPage() {
  if (getAuthMode() !== "local") redirect("/sign-in");
  return <ForgotPasswordForm />;
}

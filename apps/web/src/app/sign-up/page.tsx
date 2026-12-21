import { redirect } from "next/navigation";
import { LocalSignUp } from "@/components/local-auth";
import { getAuthMode } from "@/lib/auth-mode";
import { apiServerFetch, isAuthenticatedServer } from "@/lib/server";

export const dynamic = "force-dynamic";

export default async function SignUpPage() {
  if (getAuthMode() !== "local") redirect("/sign-in");
  if (await isAuthenticatedServer()) redirect("/app");
  let allowSignup = true;
  let minLength = 10;
  try {
    const response = await apiServerFetch("/v1/auth/options", {}, null);
    if (response.ok) {
      const options = (await response.json()) as {
        allow_signup?: boolean;
        min_password_length?: number;
      };
      allowSignup = options.allow_signup !== false;
      minLength = options.min_password_length ?? 10;
    }
  } catch {
    // defaults
  }
  return <LocalSignUp allowSignup={allowSignup} minPasswordLength={minLength} />;
}

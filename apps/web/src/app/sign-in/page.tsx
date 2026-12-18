import { redirect } from "next/navigation";
import { ClerkSignIn } from "@/components/clerk-sign-in";
import { DevSignIn } from "@/components/dev-sign-in";
import { getAuthMode } from "@/lib/auth-mode";
import { apiServerFetch, isAuthenticatedServer } from "@/lib/server";

export const dynamic = "force-dynamic";

interface DevOptions {
  enabled: boolean;
  allow_signup: boolean;
  demo_email: string | null;
}

export default async function SignInPage() {
  if (await isAuthenticatedServer()) {
    redirect("/app");
  }
  const authMode = getAuthMode();
  if (authMode === "clerk") {
    return <ClerkSignIn />;
  }
  let options: DevOptions = {
    enabled: true,
    allow_signup: true,
    demo_email: null,
  };
  try {
    const response = await apiServerFetch("/v1/dev/options");
    if (response.ok) {
      options = (await response.json()) as DevOptions;
    }
  } catch {
    // The sign-in form still renders and shows the connection error on submit.
  }
  return <DevSignIn allowSignup={options.allow_signup} demoEmail={options.demo_email} />;
}

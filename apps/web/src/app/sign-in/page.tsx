import { redirect } from "next/navigation";
import { SignIn } from "@clerk/nextjs";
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
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-6 p-6">
        <div>
          <h1 className="text-2xl font-semibold">Second Brain</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Sign in to continue.
          </p>
        </div>
        <SignIn routing="hash" />
      </main>
    );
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

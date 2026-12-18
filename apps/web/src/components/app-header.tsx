"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";

interface AppHeaderProps {
  workspaceName: string;
  userEmail: string;
  devMode: boolean;
  children?: React.ReactNode;
}

export function AppHeader({ workspaceName, userEmail, devMode, children }: AppHeaderProps) {
  const router = useRouter();

  async function signOut() {
    await fetch("/api/auth/sign-out", { method: "POST" });
    router.replace("/sign-in");
    router.refresh();
  }

  return (
    <header className="border-b border-border bg-card">
      {devMode ? (
        <p className="bg-muted px-4 py-1 text-center text-xs text-muted-foreground">
          Test deployment: open sign-in. Do not store private data here.
        </p>
      ) : null}
      <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-3 px-4 py-3">
        <Link href="/app" className="text-sm font-semibold">
          Second Brain
        </Link>
        {children}
        <span className="sr-only">{workspaceName}</span>
        <div className="ml-auto flex items-center gap-3">
          <span className="hidden text-xs text-muted-foreground sm:inline">
            {userEmail}
          </span>
          <Button variant="ghost" size="sm" onClick={signOut}>
            Sign out
          </Button>
        </div>
      </div>
    </header>
  );
}

"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useI18n } from "@/lib/i18n";

interface DevSignInProps {
  allowSignup: boolean;
  demoEmail: string | null;
}

export function DevSignIn({ allowSignup, demoEmail }: DevSignInProps) {
  const router = useRouter();
  const { t } = useI18n();
  const [email, setEmail] = useState(demoEmail ?? "");
  const [displayName, setDisplayName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setPending(true);
    try {
      const response = await fetch("/api/auth/dev-session", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          email,
          display_name: displayName.trim() || undefined,
        }),
      });
      if (!response.ok) {
        const problem = await response.json().catch(() => null);
        setError(problem?.detail ?? t("auth.failed"));
        return;
      }
      router.replace("/app");
      router.refresh();
    } catch {
      setError(t("auth.unreachable"));
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-6 p-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("common.appName")}</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          {t("auth.devSubtitle")}
        </p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>{t("auth.signInTitle")}</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={onSubmit} className="flex flex-col gap-4">
            <div className="flex flex-col gap-2">
              <label htmlFor="email" className="text-sm font-medium">
                Email
              </label>
              <Input
                id="email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@example.test"
              />
            </div>
            {allowSignup ? (
              <div className="flex flex-col gap-2">
                <label htmlFor="display-name" className="text-sm font-medium">
                  {t("auth.displayName")}{" "}
                <span className="text-muted-foreground">{t("common.optional")}</span>
                </label>
                <Input
                  id="display-name"
                  name="display-name"
                  autoComplete="name"
                  value={displayName}
                  onChange={(event) => setDisplayName(event.target.value)}
                  placeholder="Your name"
                />
              </div>
            ) : null}
            {error ? (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            ) : null}
            <Button type="submit" disabled={pending}>
              {pending ? t("auth.signingIn") : t("auth.continue")}
            </Button>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}

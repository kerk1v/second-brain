"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { LanguageSelect } from "@/components/language-select";
import { LegalFooter } from "@/components/legal-pages";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useI18n } from "@/lib/i18n";

interface AuthResult {
  ok: boolean;
  data: Record<string, unknown> | null;
  detail?: string;
}

async function postAuth(action: string, body: unknown): Promise<AuthResult> {
  try {
    const response = await fetch(`/api/auth/local/${action}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    let payload: Record<string, unknown> | null = null;
    try {
      payload = (await response.json()) as Record<string, unknown>;
    } catch {
      payload = null;
    }
    if (!response.ok) {
      const detail =
        payload && typeof payload.detail === "string" ? payload.detail : undefined;
      return { ok: false, data: payload, detail };
    }
    return { ok: true, data: payload };
  } catch {
    return { ok: false, data: null };
  }
}

function AuthShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
}) {
  const { t } = useI18n();
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-6 p-6">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{t("common.appName")}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>
        </div>
        <LanguageSelect />
      </div>
      <Card>
        <CardHeader>
          <CardTitle>{title}</CardTitle>
        </CardHeader>
        <CardContent>{children}</CardContent>
      </Card>
      <LegalFooter />
    </main>
  );
}

export function LocalSignIn({ allowSignup }: { allowSignup: boolean }) {
  const router = useRouter();
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setPending(true);
    const result = await postAuth("login", { email, password });
    setPending(false);
    if (!result.ok) {
      setError(
        result.data === null && !result.detail
          ? t("auth.unreachable")
          : (result.detail ?? t("auth.failed")),
      );
      return;
    }
    router.replace("/app");
    router.refresh();
  }

  return (
    <AuthShell title={t("auth.signInTitle")} subtitle={t("auth.localSubtitle")}>
      <form onSubmit={onSubmit} className="flex flex-col gap-4">
        <label className="flex flex-col gap-1 text-sm" htmlFor="email">
          <span className="font-medium">{t("auth.email")}</span>
          <Input
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm" htmlFor="password">
          <span className="font-medium">{t("auth.password")}</span>
          <Input
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}
        <Button type="submit" disabled={pending}>
          {pending ? t("auth.signingIn") : t("auth.signIn")}
        </Button>
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
          <Link
            href="/forgot-password"
            className="text-muted-foreground underline-offset-4 hover:underline"
          >
            {t("auth.forgotLink")}
          </Link>
          {allowSignup ? (
            <Link href="/sign-up" className="font-medium text-primary underline-offset-4 hover:underline">
              {t("auth.createAccount")}
            </Link>
          ) : null}
        </div>
      </form>
    </AuthShell>
  );
}

export function LocalSignUp({
  allowSignup,
  minPasswordLength,
}: {
  allowSignup: boolean;
  minPasswordLength: number;
}) {
  const router = useRouter();
  const { t } = useI18n();
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (password.length < minPasswordLength) {
      setError(t("auth.passwordTooShort", { count: minPasswordLength }));
      return;
    }
    if (password !== confirm) {
      setError(t("auth.passwordMismatch"));
      return;
    }
    setPending(true);
    const result = await postAuth("register", {
      email,
      password,
      display_name: displayName.trim() || undefined,
    });
    setPending(false);
    if (!result.ok) {
      setError(
        result.data === null && !result.detail
          ? t("auth.unreachable")
          : (result.detail ?? t("auth.failed")),
      );
      return;
    }
    router.replace("/app");
    router.refresh();
  }

  return (
    <AuthShell title={t("auth.signUpTitle")} subtitle={t("auth.localSubtitle")}>
      {!allowSignup ? (
        <div className="flex flex-col gap-3 text-sm">
          <p>{t("auth.signupDisabled")}</p>
          <Link href="/sign-in" className="font-medium text-primary underline-offset-4 hover:underline">
            {t("auth.backToSignIn")}
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          <label className="flex flex-col gap-1 text-sm" htmlFor="display-name">
            <span className="font-medium">
              {t("auth.displayName")}{" "}
              <span className="text-muted-foreground">{t("common.optional")}</span>
            </span>
            <Input
              id="display-name"
              name="display-name"
              autoComplete="name"
              value={displayName}
              onChange={(event) => setDisplayName(event.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm" htmlFor="email">
            <span className="font-medium">{t("auth.email")}</span>
            <Input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <div className="flex flex-col gap-1 text-sm">
            <label className="font-medium" htmlFor="password">
              {t("auth.password")}
            </label>
            <Input
              id="password"
              name="password"
              type="password"
              autoComplete="new-password"
              required
              minLength={minPasswordLength}
              aria-describedby="password-hint"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <span id="password-hint" className="text-xs text-muted-foreground">
              {t("auth.passwordHint", { count: minPasswordLength })}
            </span>
          </div>
          <label className="flex flex-col gap-1 text-sm" htmlFor="confirm">
            <span className="font-medium">{t("auth.confirmPassword")}</span>
            <Input
              id="confirm"
              name="confirm"
              type="password"
              autoComplete="new-password"
              required
              value={confirm}
              onChange={(event) => setConfirm(event.target.value)}
            />
          </label>
          {error ? (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          ) : null}
          <Button type="submit" disabled={pending}>
            {pending ? t("auth.signingIn") : t("auth.createAccount")}
          </Button>
          <Link
            href="/sign-in"
            className="text-sm text-muted-foreground underline-offset-4 hover:underline"
          >
            {t("auth.backToSignIn")}
          </Link>
        </form>
      )}
    </AuthShell>
  );
}

export function ForgotPasswordForm() {
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setPending(true);
    const result = await postAuth("forgot-password", { email });
    setPending(false);
    if (!result.ok) {
      setError(result.detail ?? t("auth.failed"));
      return;
    }
    setStatus(t("auth.resetSent"));
  }

  return (
    <AuthShell title={t("auth.forgotTitle")} subtitle={t("auth.localSubtitle")}>
      <form onSubmit={onSubmit} className="flex flex-col gap-4">
        <p className="text-sm text-muted-foreground">{t("auth.forgotSubtitle")}</p>
        <label className="flex flex-col gap-1 text-sm" htmlFor="email">
          <span className="font-medium">{t("auth.email")}</span>
          <Input
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        {status ? (
          <p role="status" className="text-sm text-muted-foreground">
            {status}
          </p>
        ) : null}
        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}
        <Button type="submit" disabled={pending}>
          {pending ? t("auth.sending") : t("auth.sendResetLink")}
        </Button>
        <Link
          href="/sign-in"
          className="text-sm text-muted-foreground underline-offset-4 hover:underline"
        >
          {t("auth.backToSignIn")}
        </Link>
      </form>
    </AuthShell>
  );
}

export function ResetPasswordForm({ token }: { token: string }) {
  const { t } = useI18n();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (password !== confirm) {
      setError(t("auth.passwordMismatch"));
      return;
    }
    setPending(true);
    const result = await postAuth("reset-password", { token, password });
    setPending(false);
    if (!result.ok) {
      setError(result.detail ?? t("auth.failed"));
      return;
    }
    setStatus(t("auth.resetDone"));
  }

  return (
    <AuthShell title={t("auth.resetTitle")} subtitle={t("auth.localSubtitle")}>
      {!token ? (
        <div className="flex flex-col gap-3 text-sm">
          <p role="alert" className="text-destructive">
            {t("auth.invalidLink")}
          </p>
          <Link href="/forgot-password" className="font-medium text-primary underline-offset-4 hover:underline">
            {t("auth.forgotLink")}
          </Link>
        </div>
      ) : status ? (
        <div className="flex flex-col gap-3 text-sm">
          <p role="status">{status}</p>
          <Link href="/sign-in" className="font-medium text-primary underline-offset-4 hover:underline">
            {t("auth.backToSignIn")}
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          <label className="flex flex-col gap-1 text-sm" htmlFor="password">
            <span className="font-medium">{t("auth.newPassword")}</span>
            <Input
              id="password"
              name="password"
              type="password"
              autoComplete="new-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm" htmlFor="confirm">
            <span className="font-medium">{t("auth.confirmPassword")}</span>
            <Input
              id="confirm"
              name="confirm"
              type="password"
              autoComplete="new-password"
              required
              value={confirm}
              onChange={(event) => setConfirm(event.target.value)}
            />
          </label>
          {error ? (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          ) : null}
          <Button type="submit" disabled={pending}>
            {pending ? t("common.saving") : t("auth.resetPassword")}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}

export function VerifyEmailPanel({ token }: { token: string }) {
  const { t } = useI18n();
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function verify() {
    setError(null);
    setPending(true);
    const result = await postAuth("verify-email", { token });
    setPending(false);
    if (!result.ok) {
      setError(result.detail ?? t("auth.invalidLink"));
      return;
    }
    setStatus(t("auth.emailVerified"));
  }

  return (
    <AuthShell title={t("auth.verifyTitle")} subtitle={t("auth.localSubtitle")}>
      <div className="flex flex-col gap-4 text-sm">
        {!token ? (
          <p role="alert" className="text-destructive">
            {t("auth.invalidLink")}
          </p>
        ) : status ? (
          <p role="status">{status}</p>
        ) : (
          <>
            <p className="text-muted-foreground">{t("auth.verifySubtitle")}</p>
            <Button onClick={() => void verify()} disabled={pending}>
              {pending ? t("common.loading") : t("auth.verifyButton")}
            </Button>
          </>
        )}
        {error ? (
          <p role="alert" className="text-destructive">
            {error}
          </p>
        ) : null}
        <Link href="/app" className="font-medium text-primary underline-offset-4 hover:underline">
          {t("auth.goToApp")}
        </Link>
      </div>
    </AuthShell>
  );
}

export function AcceptInviteButton({ token }: { token: string }) {
  const { t } = useI18n();
  const [result, setResult] = useState<{ tenantId: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function accept() {
    setError(null);
    setPending(true);
    try {
      const response = await fetch(`/api/backend/v1/invitations/${encodeURIComponent(token)}/accept`, {
        method: "POST",
      });
      const payload = await response.json().catch(() => null);
      if (!response.ok) {
        setError(payload?.detail ?? t("auth.failed"));
        return;
      }
      setResult({ tenantId: String(payload.tenant_id) });
    } catch {
      setError(t("auth.unreachable"));
    } finally {
      setPending(false);
    }
  }

  if (result) {
    return (
      <Link
        href={`/app/${result.tenantId}`}
        className="inline-flex items-center justify-center rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
      >
        {t("auth.openWorkspace")}
      </Link>
    );
  }

  return (
    <div className="flex flex-col gap-2">
      <Button onClick={() => void accept()} disabled={pending}>
        {pending ? t("common.loading") : t("auth.acceptInvite")}
      </Button>
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  );
}

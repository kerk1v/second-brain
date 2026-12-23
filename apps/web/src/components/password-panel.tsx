"use client";

import { useState, type FormEvent } from "react";
import { Help } from "@/components/help";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useI18n } from "@/lib/i18n";

interface PasswordPanelProps {
  minPasswordLength?: number;
}

interface ProblemPayload {
  type?: string;
  detail?: string;
}

export function PasswordPanel({ minPasswordLength = 10 }: PasswordPanelProps) {
  const { t } = useI18n();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setStatus(null);
    setError(null);
    if (newPassword.length < minPasswordLength) {
      setError(t("settings.passwordTooShort", { count: minPasswordLength }));
      return;
    }
    if (newPassword !== confirmPassword) {
      setError(t("auth.passwordMismatch"));
      return;
    }
    if (newPassword === currentPassword) {
      setError(t("settings.passwordSame"));
      return;
    }
    setPending(true);
    try {
      const response = await fetch("/api/auth/local/change-password", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      let payload: ProblemPayload | null = null;
      try {
        payload = (await response.json()) as ProblemPayload;
      } catch {
        payload = null;
      }
      if (!response.ok) {
        const type = payload?.type ?? "";
        if (type.endsWith("invalid-current-password")) {
          setError(t("settings.currentPasswordWrong"));
        } else if (type.endsWith("weak-password")) {
          setError(t("settings.passwordTooShort", { count: minPasswordLength }));
        } else {
          setError(payload?.detail || t("settings.passwordChangeFailed"));
        }
        return;
      }
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setStatus(t("settings.passwordChanged"));
    } catch {
      setError(t("settings.passwordChangeFailed"));
    } finally {
      setPending(false);
    }
  }

  return (
    <Card id="password">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {t("settings.passwordTitle")}
          <Help helpKey="help.passwordChange" />
        </CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          <p className="text-sm text-muted-foreground">{t("settings.passwordIntro")}</p>
          <div className="flex flex-wrap gap-4">
            <label className="flex flex-col gap-1 text-sm">
              <span>{t("settings.currentPassword")}</span>
              <Input
                type="password"
                autoComplete="current-password"
                required
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
                disabled={pending}
              />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span>{t("auth.newPassword")}</span>
              <Input
                type="password"
                autoComplete="new-password"
                minLength={minPasswordLength}
                required
                aria-describedby="password-panel-hint"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                disabled={pending}
              />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span>{t("auth.confirmPassword")}</span>
              <Input
                type="password"
                autoComplete="new-password"
                required
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                disabled={pending}
              />
            </label>
          </div>
          <span id="password-panel-hint" className="text-xs text-muted-foreground">
            {t("auth.passwordHint", { count: minPasswordLength })}
          </span>
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={pending}>
              {pending ? t("settings.changingPassword") : t("settings.changePassword")}
            </Button>
            {status ? (
              <span role="status" className="text-sm text-muted-foreground">
                {status}
              </span>
            ) : null}
          </div>
          {error ? (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          ) : null}
        </form>
      </CardContent>
    </Card>
  );
}

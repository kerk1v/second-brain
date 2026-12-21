"use client";

import Link from "next/link";
import { AcceptInviteButton } from "@/components/local-auth";
import { LanguageSelect } from "@/components/language-select";
import { LegalFooter } from "@/components/legal-pages";
import { useI18n } from "@/lib/i18n";

export interface InvitationInfo {
  workspace_name: string;
  email: string;
  role: string;
  expires_at: string;
}

export function InviteView({
  token,
  invitation,
  signedInEmail,
}: {
  token: string;
  invitation: InvitationInfo | null;
  signedInEmail: string | null;
}) {
  const { t } = useI18n();
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 p-6">
      <div className="flex justify-end">
        <LanguageSelect />
      </div>
      {!token ? (
        <>
          <h1 className="text-2xl font-semibold">{t("invite.invalidTitle")}</h1>
          <p role="alert" className="text-sm text-destructive">
            {t("invite.invalidLink")}
          </p>
          <Link
            href="/sign-in"
            className="text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            {t("invite.goToSignIn")}
          </Link>
        </>
      ) : !invitation ? (
        <>
          <h1 className="text-2xl font-semibold">{t("invite.invalidTitle")}</h1>
          <p role="alert" className="text-sm text-destructive">
            {t("invite.notFound")}
          </p>
          <Link
            href="/sign-in"
            className="text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            {t("invite.goToSignIn")}
          </Link>
        </>
      ) : (
        <>
          <h1 className="text-2xl font-semibold">{t("invite.title")}</h1>
          <p className="text-sm text-muted-foreground">
            {t("invite.invitedTo", {
              workspace: invitation.workspace_name,
              role: invitation.role,
            })}
          </p>
          {!signedInEmail ? (
            <p className="text-sm">
              {t("invite.signInPrompt", { email: invitation.email })}
            </p>
          ) : signedInEmail.toLowerCase() !== invitation.email.toLowerCase() ? (
            <p role="alert" className="text-sm text-destructive">
              {t("invite.emailMismatch", { email: invitation.email })}
            </p>
          ) : (
            <AcceptInviteButton token={token} />
          )}
        </>
      )}
      <LegalFooter />
    </main>
  );
}

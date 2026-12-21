"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/lib/i18n";

const CONSENT_KEY = "sb_cookie_consent_v1";
const OPEN_EVENT = "sb-open-cookie-settings";

interface ConsentRecord {
  necessary: true;
  analytics: false;
  choice: "necessary" | "all";
  timestamp: string;
}

function saveConsent(choice: ConsentRecord["choice"]) {
  const record: ConsentRecord = {
    necessary: true,
    analytics: false,
    choice,
    timestamp: new Date().toISOString(),
  };
  try {
    window.localStorage.setItem(CONSENT_KEY, JSON.stringify(record));
  } catch {
    // storage unavailable: the banner will simply show again
  }
  window.dispatchEvent(new Event("sb-cookie-consent-changed"));
}

export function CookieConsent() {
  const { t } = useI18n();
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    try {
      // One-time read of the persisted consent choice.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      if (!window.localStorage.getItem(CONSENT_KEY)) setVisible(true);
    } catch {
      setVisible(true);
    }
    const open = () => setVisible(true);
    const close = () => setVisible(false);
    window.addEventListener(OPEN_EVENT, open);
    window.addEventListener("sb-cookie-consent-changed", close);
    return () => {
      window.removeEventListener(OPEN_EVENT, open);
      window.removeEventListener("sb-cookie-consent-changed", close);
    };
  }, []);

  if (!visible) return null;

  return (
    <div
      role="dialog"
      aria-modal="false"
      aria-label={t("cookies.title")}
      className="fixed inset-x-0 bottom-0 z-[60] border-t border-border bg-card px-4 py-4 text-sm shadow-lg"
    >
      <div className="mx-auto flex max-w-5xl flex-col gap-3">
        <p className="font-medium">{t("cookies.title")}</p>
        <p className="text-muted-foreground">{t("cookies.body")}</p>
        <p className="text-xs text-muted-foreground">{t("cookies.necessary")}</p>
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={() => saveConsent("all")}>
            {t("cookies.acceptAll")}
          </Button>
          <Button size="sm" variant="outline" onClick={() => saveConsent("necessary")}>
            {t("cookies.acceptNecessary")}
          </Button>
          <Link
            href="/legal/cookies"
            className="text-xs font-medium text-primary underline-offset-4 hover:underline"
          >
            {t("cookies.policy")}
          </Link>
        </div>
      </div>
    </div>
  );
}

export function CookieSettingsButton({ className = "" }: { className?: string }) {
  const { t } = useI18n();
  return (
    <button
      type="button"
      onClick={() => window.dispatchEvent(new Event(OPEN_EVENT))}
      className={`text-xs text-muted-foreground underline-offset-4 hover:underline ${className}`}
    >
      {t("cookies.settings")}
    </button>
  );
}

"use client";

import { CircleHelp } from "lucide-react";
import { useId, useState } from "react";
import { useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/messages/en";

export function Help({
  helpKey,
  className = "",
}: {
  helpKey: MessageKey;
  className?: string;
}) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <span className={`relative inline-flex items-center align-middle ${className}`}>
      <button
        type="button"
        aria-label={t("help.open")}
        aria-expanded={open}
        aria-describedby={open ? id : undefined}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onClick={() => setOpen(true)}
        className="inline-flex h-5 w-5 items-center justify-center rounded-full text-muted-foreground hover:text-foreground focus-visible:text-foreground"
      >
        <CircleHelp aria-hidden="true" className="h-4 w-4" />
      </button>
      {open ? (
        <span
          id={id}
          role="tooltip"
          className="absolute left-1/2 top-full z-50 mt-1 w-64 -translate-x-1/2 rounded-md border border-border bg-popover px-3 py-2 text-left text-xs font-normal text-popover-foreground shadow-md"
        >
          {t(helpKey)}
        </span>
      ) : null}
    </span>
  );
}

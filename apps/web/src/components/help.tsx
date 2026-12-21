"use client";

import { CircleHelp } from "lucide-react";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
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
  const [position, setPosition] = useState({ left: 0, top: 0 });
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const id = useId();

  const updatePosition = useCallback(() => {
    const rect = buttonRef.current?.getBoundingClientRect();
    if (!rect) return;
    const half = 152;
    const viewportWidth = typeof window === "undefined" ? 1024 : window.innerWidth;
    const minLeft = half + 8;
    const maxLeft = Math.max(minLeft, viewportWidth - half - 8);
    const center = Math.min(Math.max(rect.left + rect.width / 2, minLeft), maxLeft);
    setPosition({ left: center, top: rect.bottom + 8 });
  }, []);

  useEffect(() => {
    if (!open) return;
    updatePosition();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    const onPointerDown = (event: PointerEvent) => {
      if (!buttonRef.current?.contains(event.target as Node)) setOpen(false);
    };
    window.addEventListener("resize", updatePosition);
    window.addEventListener("scroll", updatePosition, true);
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("pointerdown", onPointerDown);
    return () => {
      window.removeEventListener("resize", updatePosition);
      window.removeEventListener("scroll", updatePosition, true);
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("pointerdown", onPointerDown);
    };
  }, [open, updatePosition]);

  const tooltip = open ? (
    <span
      id={id}
      role="tooltip"
      style={{
        position: "fixed",
        left: position.left,
        top: position.top,
        transform: "translateX(-50%)",
      }}
      className="pointer-events-none z-[100] w-72 max-w-[calc(100vw-1rem)] rounded-md border border-border bg-popover px-3 py-2 text-left text-xs font-normal text-popover-foreground shadow-lg"
    >
      {t(helpKey)}
    </span>
  ) : null;

  return (
    <>
      <span className={`inline-flex items-center align-middle ${className}`}>
        <button
          ref={buttonRef}
          type="button"
          aria-label={t("help.open")}
          aria-expanded={open}
          aria-describedby={open ? id : undefined}
          onMouseEnter={() => setOpen(true)}
          onMouseLeave={() => setOpen(false)}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onClick={() => setOpen(true)}
          className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-border bg-card text-foreground/70 shadow-xs transition-colors hover:border-foreground/40 hover:bg-muted hover:text-foreground focus-visible:text-foreground"
        >
          <CircleHelp aria-hidden="true" className="h-3.5 w-3.5" />
        </button>
      </span>
      {tooltip && typeof document !== "undefined"
        ? createPortal(tooltip, document.body)
        : null}
    </>
  );
}

"use client";

import { useState } from "react";
import { Check, MousePointerClick } from "lucide-react";
import { MOCKUP_CHOICE_COOKIE } from "@/components/mockups/mockup-meta";

interface ChooseMockupButtonProps {
  variantId: string;
  variantName: string;
  initialSelected: boolean;
  className?: string;
}

export function ChooseMockupButton({
  variantId,
  variantName,
  initialSelected,
  className,
}: ChooseMockupButtonProps) {
  const [selected, setSelected] = useState(initialSelected);
  const [announcement, setAnnouncement] = useState("");

  function choose() {
    if (selected) return;
    document.cookie = `${MOCKUP_CHOICE_COOKIE}=${encodeURIComponent(
      variantId,
    )}; path=/; max-age=31536000; samesite=lax`;
    setSelected(true);
    setAnnouncement(`${variantName} selected as your preferred layout.`);
  }

  return (
    <span className={className}>
      <button
        type="button"
        onClick={choose}
        aria-pressed={selected}
        className={
          selected
            ? "inline-flex items-center gap-2 rounded-full bg-[#0f766e] px-4 py-1.5 text-sm font-medium text-white"
            : "inline-flex items-center gap-2 rounded-full bg-[#1f2933] px-4 py-1.5 text-sm font-medium text-white transition-colors hover:bg-[#334155]"
        }
      >
        {selected ? (
          <Check aria-hidden="true" className="h-4 w-4" />
        ) : (
          <MousePointerClick aria-hidden="true" className="h-4 w-4" />
        )}
        {selected ? "Selected" : "Choose this layout"}
      </button>
      <span role="status" aria-live="polite" className="sr-only">
        {announcement}
      </span>
    </span>
  );
}

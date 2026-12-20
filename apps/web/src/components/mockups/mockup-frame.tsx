import Link from "next/link";
import type { ReactNode } from "react";
import { ArrowLeft, Check, Sparkles } from "lucide-react";
import { ChooseMockupButton } from "@/components/mockups/choose-mockup-button";

export interface MockupMeta {
  id: string;
  index: number;
  name: string;
  tagline: string;
  description: string;
  traits: string[];
}

interface MockupFrameProps {
  meta: MockupMeta;
  selected: boolean;
  children: ReactNode;
}

export function MockupFrame({ meta, selected, children }: MockupFrameProps) {
  return (
    <div className="min-h-screen bg-[#f3f1ec] text-[#1f2933]">
      <header className="sticky top-0 z-20 border-b border-[#e2ddd3] bg-[#faf8f4]/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <Link
              href="/mockups"
              className="mt-0.5 inline-flex items-center gap-1 rounded-full border border-[#d9d2c5] bg-white px-3 py-1 text-xs font-medium text-[#334155] hover:bg-[#f1ede4]"
            >
              <ArrowLeft aria-hidden="true" className="h-3.5 w-3.5" />
              All mockups
            </Link>
            <div>
              <p className="flex flex-wrap items-center gap-2 text-xs font-medium uppercase tracking-wide text-[#64748b]">
                Mockup {meta.index} of 4
                <span className="inline-flex items-center gap-1 rounded-full bg-[#e6f4ef] px-2 py-0.5 text-[10px] font-semibold normal-case tracking-normal text-[#0f6b5c]">
                  <Sparkles aria-hidden="true" className="h-3 w-3" />
                  ADHD-friendly direction
                </span>
              </p>
              <h1 className="text-lg font-semibold sm:text-xl">{meta.name}</h1>
              <p className="text-sm text-[#475569]">{meta.tagline}</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <ChooseMockupButton
              variantId={meta.id}
              variantName={meta.name}
              initialSelected={selected}
            />
          </div>
        </div>
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-2 px-4 pb-3">
          <p className="mr-2 max-w-xl text-xs text-[#52606d]">{meta.description}</p>
          {meta.traits.map((trait) => (
            <span
              key={trait}
              className="rounded-full border border-[#d9d2c5] bg-white px-2 py-0.5 text-[11px] text-[#475569]"
            >
              {trait}
            </span>
          ))}
        </div>
      </header>
      <div className="mx-auto max-w-6xl px-4 py-5">
        <div className="overflow-hidden rounded-2xl border border-[#d9d2c5] bg-white shadow-[0_18px_40px_-24px_rgba(31,41,51,0.35)]">
          {children}
        </div>
        <p className="mt-4 flex items-center gap-2 text-xs text-[#64748b]">
          <Check aria-hidden="true" className="h-3.5 w-3.5" />
          Prototype with sample data. Buttons inside the mockup are illustrative;
          the “Choose this layout” button records your preference in this browser.
        </p>
      </div>
    </div>
  );
}

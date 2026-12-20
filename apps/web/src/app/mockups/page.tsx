import Link from "next/link";
import { cookies } from "next/headers";
import { ArrowRight, CheckCircle2, LayoutGrid } from "lucide-react";
import { ChooseMockupButton } from "@/components/mockups/choose-mockup-button";
import { MOCKUPS, MOCKUP_CHOICE_COOKIE } from "@/components/mockups/mockup-meta";
import { VariantPreview } from "@/components/mockups/variant-preview";

export const dynamic = "force-dynamic";

export const metadata = {
  title: "Layout mockups · Second Brain",
};

function decodeChoice(value: string | undefined): string | null {
  if (!value) return null;
  try {
    const decoded = decodeURIComponent(value);
    return MOCKUPS.some((item) => item.id === decoded) ? decoded : null;
  } catch {
    return null;
  }
}

export default async function MockupsPage() {
  const store = await cookies();
  const choice = decodeChoice(store.get(MOCKUP_CHOICE_COOKIE)?.value);
  const chosen = MOCKUPS.find((item) => item.id === choice) ?? null;

  return (
    <div className="min-h-screen bg-[#f3f1ec] text-[#1f2933]">
      <header className="border-b border-[#e2ddd3] bg-[#faf8f4]">
        <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
          <p className="inline-flex items-center gap-2 rounded-full bg-white px-3 py-1 text-xs font-medium text-[#475569]">
            <LayoutGrid aria-hidden="true" className="h-3.5 w-3.5 text-[#1d4ed8]" />
            Design exploration · Second Brain
          </p>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">
            Four calmer layouts for the workspace
          </h1>
          <p className="mt-3 max-w-2xl text-sm leading-relaxed text-[#52606d]">
            Each direction is built with ADHD-friendly defaults: one primary action per screen,
            calm contrast, visible save state, a working set of at most three notes, no streaks
            or red counters, and status shown with icons and words. Open a mockup to see it full
            size, then choose the one you like best.
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            {chosen ? (
              <p className="inline-flex items-center gap-2 rounded-full bg-[#e6f4ef] px-4 py-2 text-sm font-medium text-[#0f6b5c]">
                <CheckCircle2 aria-hidden="true" className="h-4 w-4" />
                Current choice: {chosen.name}
              </p>
            ) : (
              <p className="rounded-full border border-dashed border-[#d9d2c5] bg-white px-4 py-2 text-sm text-[#64748b]">
                No gallery preview chosen yet — pick one below or choose your live theme in
                the app settings.
              </p>
            )}
            <p className="text-xs text-[#64748b]">
              This gallery remembers its preview in a cookie. All four layouts are live themes
              in the app — pick one in Settings → Appearance (Quiet Rail is the default).
            </p>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <ul className="grid gap-5 md:grid-cols-2">
          {MOCKUPS.map((mockup) => {
            const selected = mockup.id === choice;
            return (
              <li
                key={mockup.id}
                className={
                  selected
                    ? "flex flex-col rounded-2xl border-2 border-[#0f766e] bg-white p-4 shadow-[0_18px_40px_-28px_rgba(15,118,110,0.55)]"
                    : "flex flex-col rounded-2xl border border-[#e2ddd3] bg-white p-4 shadow-[0_14px_34px_-28px_rgba(31,41,51,0.4)]"
                }
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-semibold uppercase tracking-wide text-[#64748b]">
                    Mockup {mockup.index} of 4
                  </p>
                  {selected ? (
                    <span className="rounded-full bg-[#e6f4ef] px-2.5 py-0.5 text-[11px] font-semibold text-[#0f6b5c]">
                      Your choice
                    </span>
                  ) : null}
                </div>
                <h2 className="mt-1 text-xl font-semibold">{mockup.name}</h2>
                <p className="mt-1 text-sm text-[#52606d]">{mockup.tagline}</p>
                <div className="mt-3">
                  <VariantPreview id={mockup.id} />
                </div>
                <p className="mt-3 text-sm leading-relaxed text-[#475569]">{mockup.description}</p>
                <ul className="mt-3 flex flex-wrap gap-1.5" aria-label={`${mockup.name} traits`}>
                  {mockup.traits.map((trait) => (
                    <li
                      key={trait}
                      className="rounded-full border border-[#e2ddd3] bg-[#faf8f4] px-2.5 py-0.5 text-[11px] text-[#475569]"
                    >
                      {trait}
                    </li>
                  ))}
                </ul>
                <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                  <Link
                    href={`/mockups/${mockup.id}`}
                    className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#1d4ed8] underline-offset-4 hover:underline"
                  >
                    Open full mockup
                    <ArrowRight aria-hidden="true" className="h-4 w-4" />
                  </Link>
                  <ChooseMockupButton
                    variantId={mockup.id}
                    variantName={mockup.name}
                    initialSelected={selected}
                  />
                </div>
              </li>
            );
          })}
        </ul>

        <section
          aria-labelledby="mockup-principles"
          className="mt-8 rounded-2xl border border-[#e2ddd3] bg-white p-5 sm:p-6"
        >
          <h2 id="mockup-principles" className="text-lg font-semibold">
            ADHD-friendly rules shared by all four
          </h2>
          <ul className="mt-3 grid gap-2 text-sm text-[#475569] sm:grid-cols-2">
            <li>One obvious primary action per view: continue writing, or capture.</li>
            <li>Pinned working set never exceeds three notes.</li>
            <li>Status uses icon plus text; no red badge counts or streak pressure.</li>
            <li>Capture has no required folder, title or format and lands in Inbox.</li>
            <li>Focus Mode stays visible and one action away in every layout.</li>
            <li>Reduced-motion preference is respected; no flashing or auto-moving parts.</li>
            <li>Navigation and labels use plain words and stay in stable positions.</li>
            <li>Reminders and timers are optional, quiet, and never auto-start.</li>
          </ul>
        </section>
      </main>
    </div>
  );
}

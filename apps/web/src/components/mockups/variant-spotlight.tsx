import {
  ArrowRight,
  Check,
  CornerDownLeft,
  Feather,
  Focus,
  Inbox,
  Network,
  Pin,
  Search,
  Settings,
  FileText,
  Timer,
} from "lucide-react";
import {
  mockPinned,
  mockRecent,
  mockUser,
} from "@/components/mockups/mock-data";

export function VariantSpotlight() {
  const hero = mockPinned[0];
  return (
    <div className="min-h-[760px] bg-[#f6f4ee] text-[#1f2933]">
      <header className="flex items-center gap-3 px-5 py-4 sm:px-8">
        <div className="flex items-center gap-2">
          <span
            aria-hidden="true"
            className="flex h-8 w-8 items-center justify-center rounded-2xl bg-[#1f2933] text-sm font-bold text-[#f6f4ee]"
          >
            S
          </span>
          <span className="text-sm font-semibold tracking-tight">Second Brain</span>
        </div>
        <div className="mx-auto hidden w-full max-w-md items-center gap-2 rounded-full border border-[#e2ddd3] bg-white px-4 py-2 text-sm text-[#94a3b8] shadow-sm sm:flex">
          <Feather aria-hidden="true" className="h-4 w-4 text-[#1d4ed8]" />
          Capture a thought…
          <kbd className="ml-auto rounded border border-[#d9d2c5] bg-[#faf8f4] px-1.5 text-[10px] text-[#64748b]">
            C
          </kbd>
        </div>
        <div className="ml-auto flex items-center gap-2 sm:ml-0">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#e2ddd3] bg-white px-3 py-1.5 text-xs font-medium text-[#475569]">
            <Focus aria-hidden="true" className="h-3.5 w-3.5" />
            Focus
          </span>
          <span
            aria-hidden="true"
            className="flex h-8 w-8 items-center justify-center rounded-full bg-[#dbe6ff] text-xs font-semibold text-[#1d4ed8]"
          >
            A
          </span>
        </div>
      </header>

      <main className="mx-auto flex max-w-3xl flex-col gap-8 px-5 pb-12 pt-4 sm:px-8">
        <section
          aria-labelledby="spotlight-heading"
          className="relative overflow-hidden rounded-[28px] border border-[#e5dfd3] bg-[radial-gradient(circle_at_top_left,#ffffff_0%,#fffdf8_45%,#f1ecdf_100%)] p-6 shadow-[0_24px_60px_-36px_rgba(31,41,51,0.45)] sm:p-9"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -right-16 -top-16 h-56 w-56 rounded-full bg-[#dbe6ff]/70 blur-2xl"
          />
          <p className="relative text-xs font-semibold uppercase tracking-[0.18em] text-[#1d4ed8]">
            One thing at a time
          </p>
          <h2 id="spotlight-heading" className="relative mt-3 text-sm font-medium text-[#64748b]">
            Continue where you left off
          </h2>
          <h3 className="relative mt-1 text-3xl font-semibold tracking-tight sm:text-4xl">
            {hero.title}
          </h3>
          <p className="relative mt-2 text-sm text-[#64748b]">
            {hero.space} · edited {hero.updated} · saved
          </p>
          <p className="relative mt-4 max-w-xl text-base leading-relaxed text-[#334155]">
            {hero.snippet}
          </p>
          <div className="relative mt-6 flex flex-wrap items-center gap-3">
            <span className="inline-flex items-center gap-2 rounded-full bg-[#1f2933] px-5 py-3 text-sm font-semibold text-white">
              Resume writing
              <ArrowRight aria-hidden="true" className="h-4 w-4" />
            </span>
            <span className="inline-flex items-center gap-2 rounded-full border border-[#d9d2c5] bg-white px-4 py-3 text-sm font-medium text-[#334155]">
              Switch note
            </span>
          </div>
          <div className="relative mt-6 flex flex-wrap gap-2">
            {mockPinned.slice(1).map((note) => (
              <span
                key={note.id}
                className="inline-flex items-center gap-2 rounded-full border border-[#e5dfd3] bg-white/80 px-3 py-1.5 text-xs font-medium text-[#475569]"
              >
                <Pin aria-hidden="true" className="h-3 w-3 text-[#94a3b8]" />
                {note.title}
              </span>
            ))}
            <span className="inline-flex items-center rounded-full border border-dashed border-[#d9d2c5] px-3 py-1.5 text-xs text-[#94a3b8]">
              Max three pinned
            </span>
          </div>
        </section>

        <section aria-labelledby="spotlight-capture" className="rounded-3xl border border-[#e5dfd3] bg-white p-5 shadow-sm sm:p-6">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 id="spotlight-capture" className="text-lg font-semibold">
                Capture a thought
              </h2>
              <p className="text-sm text-[#64748b]">Dump it here. No title, folder or format.</p>
            </div>
            <Inbox aria-hidden="true" className="h-5 w-5 text-[#b45309]" />
          </div>
          <div
            role="textbox"
            aria-multiline="true"
            aria-label="Quick capture"
            className="mt-4 min-h-[86px] rounded-2xl border border-[#e2ddd3] bg-[#fbfaf7] p-4 text-sm text-[#94a3b8]"
          >
            e.g. “Call the dentist — they close at 17:00 on Thursdays”
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[#64748b]">
            <span className="inline-flex items-center gap-1.5">
              <CornerDownLeft aria-hidden="true" className="h-3.5 w-3.5" />
              Enter adds it to Inbox
            </span>
            <span className="inline-flex items-center gap-2 rounded-full bg-[#1d4ed8] px-4 py-2 text-sm font-medium text-white">
              Add to Inbox
            </span>
          </div>
        </section>

        <section aria-labelledby="spotlight-recent">
          <div className="flex items-end justify-between gap-2">
            <h2 id="spotlight-recent" className="text-lg font-semibold">
              Pick up where you left off
            </h2>
            <span className="text-sm font-medium text-[#1d4ed8]">All notes</span>
          </div>
          <ul className="mt-3 grid gap-3 sm:grid-cols-3">
            {mockRecent.slice(0, 3).map((note) => (
              <li
                key={note.id}
                className="flex flex-col rounded-2xl border border-[#e5dfd3] bg-white p-4 shadow-sm"
              >
                <span className="flex items-center gap-2 text-xs text-[#64748b]">
                  <span
                    aria-hidden="true"
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: note.spaceColor }}
                  />
                  {note.space}
                </span>
                <h3 className="mt-2 text-sm font-semibold">{note.title}</h3>
                <p className="mt-1 line-clamp-3 text-xs leading-relaxed text-[#64748b]">
                  {note.snippet}
                </p>
                <span className="mt-3 text-[11px] text-[#94a3b8]">{note.updated}</span>
              </li>
            ))}
          </ul>
        </section>

        <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-[#e5dfd3] pt-5">
          <nav aria-label="Mock secondary navigation" className="flex flex-wrap items-center gap-1 text-sm text-[#64748b]">
            <span className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5">
              <Inbox aria-hidden="true" className="h-4 w-4" />
              Inbox
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5">
              <Search aria-hidden="true" className="h-4 w-4" />
              Search
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5">
              <Network aria-hidden="true" className="h-4 w-4" />
              Graph
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5">
              <Settings aria-hidden="true" className="h-4 w-4" />
              Settings
            </span>
          </nav>
          <div className="flex items-center gap-3 text-xs text-[#64748b]">
            <span className="inline-flex items-center gap-1.5">
              <Check aria-hidden="true" className="h-3.5 w-3.5 text-[#0f766e]" />
              Saved
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Timer aria-hidden="true" className="h-3.5 w-3.5" />
              Timer
            </span>
            <span className="inline-flex items-center gap-1.5">
              <FileText aria-hidden="true" className="h-3.5 w-3.5" />
              {mockUser.workspace}
            </span>
          </div>
        </footer>
      </main>
    </div>
  );
}

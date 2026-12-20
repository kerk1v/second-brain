import {
  ArrowRight,
  Check,
  Clock,
  FileText,
  Focus,
  GripVertical,
  Inbox,
  Layers,
  Plus,
  Search,
  Settings,
  Network,
} from "lucide-react";
import {
  mockDoing,
  mockInbox,
  mockLater,
  mockUser,
} from "@/components/mockups/mock-data";

interface CardProps {
  title: string;
  snippet: string;
  updated: string;
  spaceColor: string;
  action: string;
}

function DeskCard({ title, snippet, updated, spaceColor, action }: CardProps) {
  return (
    <li className="group rounded-xl border border-[#e4ddcf] bg-white p-3 shadow-[0_2px_6px_-4px_rgba(31,41,51,0.25)]">
      <div className="flex items-start gap-2">
        <GripVertical aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-[#b8b2a5]" />
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-2 text-sm font-semibold">
            <span
              aria-hidden="true"
              className="h-2 w-2 shrink-0 rounded-full"
              style={{ backgroundColor: spaceColor }}
            />
            {title}
          </p>
          <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-[#64748b]">{snippet}</p>
          <div className="mt-2 flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1 text-[11px] text-[#94a3b8]">
              <Clock aria-hidden="true" className="h-3 w-3" />
              {updated}
            </span>
            <span className="inline-flex items-center gap-1 rounded-md bg-[#f6f3ec] px-2 py-0.5 text-[11px] font-medium text-[#475569]">
              {action}
            </span>
          </div>
        </div>
      </div>
    </li>
  );
}

export function VariantTriageDesk() {
  return (
    <div className="min-h-[760px] bg-[#f5f3ec] text-[#1f2933]">
      <header className="flex flex-wrap items-center gap-3 border-b border-[#e4ddcf] bg-[#fbf9f4] px-4 py-3 sm:px-6">
        <div className="flex items-center gap-2">
          <span
            aria-hidden="true"
            className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#6d5bd0] text-sm font-bold text-white"
          >
            S
          </span>
          <div>
            <span className="block text-sm font-semibold leading-tight">Second Brain</span>
            <span className="block text-[11px] text-[#64748b]">
              {mockUser.workspace} · {mockUser.name}
            </span>
          </div>
        </div>
        <nav aria-label="Mock navigation" className="ml-2 hidden items-center gap-1 text-sm text-[#52606d] md:flex">
          <span className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5">
            <Layers aria-hidden="true" className="h-4 w-4" />
            Triage
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5">
            <FileText aria-hidden="true" className="h-4 w-4" />
            Notes
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5">
            <Network aria-hidden="true" className="h-4 w-4" />
            Graph
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5">
            <Settings aria-hidden="true" className="h-4 w-4" />
            Settings
          </span>
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <span className="hidden items-center gap-2 rounded-xl border border-[#e4ddcf] bg-white px-3 py-1.5 text-sm text-[#94a3b8] sm:flex">
            <Search aria-hidden="true" className="h-4 w-4" />
            Search
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-xl border border-[#e4ddcf] bg-white px-2.5 py-1.5 text-xs font-medium text-[#475569]">
            <Focus aria-hidden="true" className="h-3.5 w-3.5" />
            Focus
          </span>
        </div>
      </header>

      <main className="mx-auto flex max-w-6xl flex-col gap-5 px-4 py-6 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-[#6d5bd0]">
              Externalize the working memory
            </p>
            <h2 className="mt-1 text-2xl font-semibold tracking-tight">Triage desk</h2>
            <p className="mt-1 max-w-xl text-sm text-[#52606d]">
              Everything captured lands on the left. Move up to three things into “Doing now”
              when you are ready — the rest can wait without guilt.
            </p>
          </div>
          <span className="inline-flex items-center gap-2 rounded-xl bg-[#1f2933] px-3 py-2 text-sm font-medium text-white">
            <Plus aria-hidden="true" className="h-4 w-4" />
            New note
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-[#e4ddcf] bg-white p-2 pl-3 shadow-sm">
          <Inbox aria-hidden="true" className="h-4 w-4 text-[#b45309]" />
          <div
            role="textbox"
            aria-multiline="true"
            aria-label="Quick capture"
            className="min-w-0 flex-1 py-2 text-sm text-[#94a3b8]"
          >
            Drop it in. Triage later.
          </div>
          <span className="rounded-xl bg-[#6d5bd0] px-3 py-1.5 text-sm font-medium text-white">
            Capture
          </span>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <section
            aria-labelledby="desk-inbox-heading"
            className="flex flex-col gap-3 rounded-2xl border border-[#f0d9b5] bg-[#fbf4e8] p-3"
          >
            <header className="flex items-center justify-between px-1 pt-1">
              <h3 id="desk-inbox-heading" className="flex items-center gap-2 text-sm font-semibold">
                <Inbox aria-hidden="true" className="h-4 w-4 text-[#b45309]" />
                Inbox
              </h3>
              <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-[#52606d]">
                {mockInbox.length} items
              </span>
            </header>
            <p className="px-1 text-xs text-[#7c6a4f]">Captured, not sorted. Nothing is urgent here.</p>
            <ul className="flex flex-col gap-2">
              {mockInbox.map((note) => (
                <DeskCard
                  key={note.id}
                  title={note.title}
                  snippet={note.snippet}
                  updated={note.updated}
                  spaceColor={note.spaceColor}
                  action="Move to Doing"
                />
              ))}
            </ul>
          </section>

          <section
            aria-labelledby="desk-doing-heading"
            className="flex flex-col gap-3 rounded-2xl border border-[#c7d6ff] bg-[#eef3ff] p-3"
          >
            <header className="flex items-center justify-between px-1 pt-1">
              <h3 id="desk-doing-heading" className="flex items-center gap-2 text-sm font-semibold">
                <Focus aria-hidden="true" className="h-4 w-4 text-[#1d4ed8]" />
                Doing now
              </h3>
              <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-[#334155]">
                {mockDoing.length} of 3
              </span>
            </header>
            <p className="px-1 text-xs text-[#4f5f8a]">Three is plenty. Finish one before adding another.</p>
            <ul className="flex flex-col gap-2">
              {mockDoing.map((note) => (
                <DeskCard
                  key={note.id}
                  title={note.title}
                  snippet={note.snippet}
                  updated={note.updated}
                  spaceColor={note.spaceColor}
                  action="Open note"
                />
              ))}
              <li className="flex items-center justify-center gap-2 rounded-xl border border-dashed border-[#9fb4e8] bg-white/50 px-3 py-4 text-xs font-medium text-[#4f5f8a]">
                <Plus aria-hidden="true" className="h-3.5 w-3.5" />
                Add a third thing when you are ready
              </li>
            </ul>
          </section>

          <section
            aria-labelledby="desk-later-heading"
            className="flex flex-col gap-3 rounded-2xl border border-[#d9cdf3] bg-[#f3effc] p-3"
          >
            <header className="flex items-center justify-between px-1 pt-1">
              <h3 id="desk-later-heading" className="flex items-center gap-2 text-sm font-semibold">
                <Clock aria-hidden="true" className="h-4 w-4 text-[#6d5bd0]" />
                Later
              </h3>
              <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-[#52606d]">
                {mockLater.length} notes
              </span>
            </header>
            <p className="px-1 text-xs text-[#5f5480]">Someday list. No reminders unless you add one.</p>
            <ul className="flex flex-col gap-2">
              {mockLater.map((note) => (
                <DeskCard
                  key={note.id}
                  title={note.title}
                  snippet={note.snippet}
                  updated={note.updated}
                  spaceColor={note.spaceColor}
                  action="Move to Doing"
                />
              ))}
            </ul>
          </section>
        </div>

        <footer className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#e4ddcf] bg-white px-4 py-3 text-xs text-[#64748b]">
          <span className="inline-flex items-center gap-1.5">
            <Check aria-hidden="true" className="h-3.5 w-3.5 text-[#0f766e]" />
            Saved · quiet hours 22:00–08:00
          </span>
          <span className="inline-flex items-center gap-1.5">
            <ArrowRight aria-hidden="true" className="h-3.5 w-3.5" />
            Gentle layout: visible columns, no streaks, no red counters.
          </span>
        </footer>
      </main>
    </div>
  );
}

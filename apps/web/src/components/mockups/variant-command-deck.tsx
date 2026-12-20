import {
  Check,
  Clock,
  Command,
  FileText,
  Focus,
  Home,
  Inbox,
  Keyboard,
  Network,
  Plus,
  Search,
  Settings,
  Timer,
} from "lucide-react";
import {
  mockCommands,
  mockEditorParagraphs,
  mockPinned,
  mockRecent,
  mockUser,
  mockWikilinks,
} from "@/components/mockups/mock-data";

const rail = [
  { label: "Now", icon: Home, active: true },
  { label: "Inbox", icon: Inbox },
  { label: "Notes", icon: FileText },
  { label: "Search", icon: Search },
  { label: "Graph", icon: Network },
  { label: "Settings", icon: Settings },
];

function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="rounded-md border border-[#d5dbe7] bg-[#f8fafc] px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#475569]">
      {children}
    </kbd>
  );
}

export function VariantCommandDeck() {
  const activeNote = mockPinned[0];
  return (
    <div className="flex min-h-[760px] bg-[#f3f5fa] text-[#172033]">
      <aside
        aria-label="Mock icon rail"
        className="hidden w-16 shrink-0 flex-col items-center gap-2 border-r border-[#dde3ee] bg-white py-4 sm:flex"
      >
        <span
          aria-hidden="true"
          className="mb-2 flex h-9 w-9 items-center justify-center rounded-xl bg-[#172033] text-sm font-bold text-white"
        >
          S
        </span>
        {rail.map((item) => {
          const Icon = item.icon;
          return (
            <span
              key={item.label}
              title={item.label}
              aria-label={item.label}
              className={
                item.active
                  ? "flex h-10 w-10 items-center justify-center rounded-xl bg-[#e7edff] text-[#1d4ed8]"
                  : "flex h-10 w-10 items-center justify-center rounded-xl text-[#64748b]"
              }
            >
              <Icon aria-hidden="true" className="h-[18px] w-[18px]" />
            </span>
          );
        })}
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center gap-3 border-b border-[#dde3ee] bg-white px-4 py-3 sm:px-5">
          <div className="flex min-w-0 flex-1 items-center gap-2 rounded-xl border border-[#d5dbe7] bg-[#f8fafc] px-3 py-2 text-sm text-[#64748b]">
            <Command aria-hidden="true" className="h-4 w-4 text-[#1d4ed8]" />
            <span className="truncate">Type a command or search notes…</span>
            <span className="ml-auto flex items-center gap-1">
              <Kbd>⌘</Kbd>
              <Kbd>K</Kbd>
            </span>
          </div>
          <div className="flex items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-lg bg-[#e9f7f2] px-2.5 py-1.5 text-xs font-medium text-[#0f6b5c]">
              <Check aria-hidden="true" className="h-3.5 w-3.5" />
              Saved
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-lg border border-[#d5dbe7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#334155]">
              <Focus aria-hidden="true" className="h-3.5 w-3.5" />
              Focus
              <Kbd>F</Kbd>
            </span>
            <span
              aria-hidden="true"
              className="flex h-8 w-8 items-center justify-center rounded-full bg-[#e7edff] text-xs font-semibold text-[#1d4ed8]"
            >
              A
            </span>
          </div>
        </header>

        <div className="grid min-h-0 flex-1 md:grid-cols-[260px_minmax(0,1fr)] xl:grid-cols-[260px_minmax(0,1fr)_230px]">
          <section
            aria-labelledby="deck-notes-heading"
            className="border-b border-[#dde3ee] bg-white md:border-b-0 md:border-r"
          >
            <div className="flex items-center justify-between px-4 pb-2 pt-4">
              <h2 id="deck-notes-heading" className="text-xs font-semibold uppercase tracking-wide text-[#64748b]">
                Pinned
              </h2>
              <span className="inline-flex items-center gap-1 rounded-md border border-[#d5dbe7] bg-white px-2 py-1 text-[11px] font-medium text-[#334155]">
                <Plus aria-hidden="true" className="h-3 w-3" />
                New
                <Kbd>N</Kbd>
              </span>
            </div>
            <ul className="flex flex-col gap-1 px-2">
              {mockPinned.map((note, index) => (
                <li
                  key={note.id}
                  aria-current={index === 0 ? "true" : undefined}
                  className={
                    index === 0
                      ? "rounded-xl border border-[#c7d6ff] bg-[#eef3ff] px-3 py-2.5"
                      : "rounded-xl px-3 py-2.5"
                  }
                >
                  <div className="flex items-center gap-2">
                    <span
                      aria-hidden="true"
                      className="h-2 w-2 rounded-full"
                      style={{ backgroundColor: note.spaceColor }}
                    />
                    <p className="truncate text-sm font-semibold">{note.title}</p>
                  </div>
                  <p className="mt-1 truncate text-xs text-[#64748b]">{note.snippet}</p>
                </li>
              ))}
            </ul>
            <div className="px-4 pb-2 pt-4">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-[#64748b]">
                Recent
              </h2>
            </div>
            <ul className="flex flex-col gap-0.5 px-2 pb-4">
              {mockRecent.map((note) => (
                <li key={note.id} className="flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm text-[#475569]">
                  <FileText aria-hidden="true" className="h-3.5 w-3.5 text-[#94a3b8]" />
                  <span className="truncate">{note.title}</span>
                  <span className="ml-auto hidden text-[11px] text-[#94a3b8] lg:inline">
                    {note.updated}
                  </span>
                </li>
              ))}
            </ul>
          </section>

          <main className="min-w-0 bg-white">
            <div className="flex flex-wrap items-center gap-1.5 border-b border-[#dde3ee] px-5 py-2.5">
              {["B", "I", "U", "H1", "H2", "• List", "1. List", "☑ List", "Link", "Image"].map((label) => (
                <span
                  key={label}
                  className="rounded-md border border-[#dde3ee] bg-[#f8fafc] px-2 py-1 text-xs font-medium text-[#475569]"
                >
                  {label}
                </span>
              ))}
              <span className="ml-auto inline-flex items-center gap-1 text-[11px] text-[#64748b]">
                <Keyboard aria-hidden="true" className="h-3.5 w-3.5" />
                All actions have shortcuts
              </span>
            </div>
            <article className="px-5 py-6 sm:px-8">
              <p className="text-xs font-medium uppercase tracking-wide text-[#64748b]">
                {activeNote.space} · edited {activeNote.updated}
              </p>
              <h2 className="mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">
                {activeNote.title}
              </h2>
              <div className="mt-4 flex flex-col gap-3 text-[15px] leading-relaxed text-[#334155]">
                {mockEditorParagraphs.map((text, index) => (
                  <p key={text} className={index === 0 ? "font-medium text-[#172033]" : undefined}>
                    {text}
                  </p>
                ))}
              </div>
              <div className="mt-6 flex flex-wrap items-center gap-2 border-t border-[#e7ecf5] pt-4">
                <span className="text-xs font-medium text-[#64748b]">Links to</span>
                {mockWikilinks.map((link) => (
                  <span
                    key={link}
                    className="rounded-lg bg-[#eef3ff] px-2.5 py-1 text-xs font-medium text-[#1d4ed8]"
                  >
                    {link}
                  </span>
                ))}
                <span className="inline-flex items-center gap-1 rounded-lg border border-dashed border-[#cbd5e1] px-2.5 py-1 text-xs text-[#64748b]">
                  <Plus aria-hidden="true" className="h-3 w-3" />
                  Link to note
                  <Kbd>L</Kbd>
                </span>
              </div>
            </article>
          </main>

          <aside
            aria-label="Mock command panel"
            className="hidden flex-col gap-4 border-l border-[#dde3ee] bg-[#f8fafc] p-4 xl:flex"
          >
            <section>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-[#64748b]">
                Command palette
              </h3>
              <ul className="mt-2 flex flex-col gap-1 rounded-xl border border-[#d5dbe7] bg-white p-1.5 shadow-sm">
                {mockCommands.map((command, index) => (
                  <li
                    key={command.label}
                    className={
                      index === 0
                        ? "flex items-center justify-between rounded-lg bg-[#eef3ff] px-2.5 py-1.5 text-sm font-medium text-[#1d4ed8]"
                        : "flex items-center justify-between rounded-lg px-2.5 py-1.5 text-sm text-[#334155]"
                    }
                  >
                    {command.label}
                    <Kbd>{command.hint}</Kbd>
                  </li>
                ))}
              </ul>
            </section>
            <section className="rounded-xl border border-[#d5dbe7] bg-white p-3">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold">
                <Timer aria-hidden="true" className="h-4 w-4 text-[#1d4ed8]" />
                Timer
              </h3>
              <p className="mt-1 text-xs text-[#64748b]">Paused · never starts by itself.</p>
              <p className="mt-2 font-mono text-2xl font-semibold tracking-tight">25:00</p>
            </section>
            <section className="rounded-xl border border-[#d5dbe7] bg-white p-3">
              <h3 className="text-sm font-semibold">Today</h3>
              <ul className="mt-2 flex flex-col gap-1.5 text-xs text-[#475569]">
                <li className="flex items-center gap-1.5">
                  <Clock aria-hidden="true" className="h-3.5 w-3.5 text-[#b45309]" />
                  14:30 Send invoice to Jo
                </li>
                <li className="flex items-center gap-1.5">
                  <Clock aria-hidden="true" className="h-3.5 w-3.5 text-[#b45309]" />
                  17:00 Pick up prescription
                </li>
              </ul>
            </section>
          </aside>
        </div>

        <footer className="flex flex-wrap items-center gap-2 border-t border-[#dde3ee] bg-white px-4 py-2 text-xs text-[#64748b]">
          <span className="inline-flex items-center gap-1.5">
            <Check aria-hidden="true" className="h-3.5 w-3.5 text-[#0f766e]" />
            All changes saved
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Kbd>/</Kbd>
            Search
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Kbd>C</Kbd>
            Capture
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Kbd>G</Kbd>
            Graph
          </span>
          <span className="ml-auto inline-flex items-center gap-1.5">
            {mockUser.workspace} · {mockUser.name}
          </span>
        </footer>
      </div>
    </div>
  );
}

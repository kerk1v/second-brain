import {
  Bell,
  Check,
  CircleDot,
  Clock,
  FileText,
  Focus,
  Home,
  Inbox,
  Network,
  Plus,
  Search,
  Settings,
  Timer,
} from "lucide-react";
import {
  mockPinned,
  mockRecent,
  mockReminders,
  mockSpaces,
  mockUser,
} from "@/components/mockups/mock-data";

const nav = [
  { label: "Now", icon: Home, active: true },
  { label: "Inbox", icon: Inbox, active: false },
  { label: "Notes", icon: FileText, active: false },
  { label: "Search", icon: Search, active: false },
  { label: "Graph", icon: Network, active: false },
  { label: "Settings", icon: Settings, active: false },
];

export function VariantQuietRail() {
  return (
    <div className="flex min-h-[760px] bg-[#faf8f4] text-[#1f2933]">
      <aside
        aria-label="Mock sidebar"
        className="hidden w-60 shrink-0 flex-col border-r border-[#e7e1d6] bg-[#fffdf9] px-4 py-5 lg:flex"
      >
        <div className="flex items-center gap-2 px-1">
          <span
            aria-hidden="true"
            className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#1d4ed8] text-sm font-bold text-white"
          >
            S
          </span>
          <span className="text-sm font-semibold tracking-tight">Second Brain</span>
        </div>

        <div className="mt-5 flex items-center gap-2 rounded-xl border border-[#ece6db] bg-white px-3 py-2">
          <span
            aria-hidden="true"
            className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#e0e7ff] text-xs font-semibold text-[#1d4ed8]"
          >
            {mockUser.workspaceInitial}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium">{mockUser.workspace}</p>
            <p className="text-[11px] text-[#64748b]">Workspace</p>
          </div>
          <span aria-hidden="true" className="text-xs text-[#94a3b8]">
            ⌄
          </span>
        </div>

        <nav aria-label="Mock primary navigation" className="mt-5">
          <ul className="flex flex-col gap-1">
            {nav.map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.label}>
                  <span
                    aria-current={item.active ? "page" : undefined}
                    className={
                      item.active
                        ? "flex items-center gap-2.5 rounded-xl bg-[#e8efff] px-3 py-2 text-sm font-semibold text-[#1d4ed8]"
                        : "flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-[#475569]"
                    }
                  >
                    <Icon aria-hidden="true" className="h-4 w-4" />
                    {item.label}
                    {item.label === "Inbox" ? (
                      <span className="ml-auto rounded-full bg-[#f1ede4] px-2 py-0.5 text-[11px] font-medium text-[#52606d]">
                        4
                      </span>
                    ) : null}
                  </span>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="mt-auto flex flex-col gap-2">
          <span className="flex items-center justify-center gap-2 rounded-xl border border-[#e7e1d6] bg-white px-3 py-2 text-sm font-medium text-[#334155]">
            <Focus aria-hidden="true" className="h-4 w-4" />
            Focus mode
            <kbd className="ml-auto rounded border border-[#d9d2c5] bg-[#f8f6f1] px-1.5 text-[10px] text-[#64748b]">
              F
            </kbd>
          </span>
          <div className="flex items-center gap-2 px-1 pt-1">
            <span
              aria-hidden="true"
              className="flex h-8 w-8 items-center justify-center rounded-full bg-[#dbe6ff] text-xs font-semibold text-[#1d4ed8]"
            >
              A
            </span>
            <div className="min-w-0">
              <p className="truncate text-sm font-medium">{mockUser.name}</p>
              <p className="truncate text-[11px] text-[#64748b]">{mockUser.email}</p>
            </div>
            <Bell aria-hidden="true" className="ml-auto h-4 w-4 text-[#64748b]" />
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center gap-3 border-b border-[#e7e1d6] bg-[#fffdf9] px-5 py-4 sm:px-7">
          <div className="min-w-0">
            <p className="text-xs font-medium uppercase tracking-wide text-[#94a3b8]">
              Wednesday, 20 December
            </p>
            <h2 className="truncate text-lg font-semibold">Good afternoon, {mockUser.name}</h2>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden items-center gap-2 rounded-xl border border-[#ece6db] bg-white px-3 py-2 text-sm text-[#94a3b8] sm:flex">
              <Search aria-hidden="true" className="h-4 w-4" />
              Search notes
              <kbd className="rounded border border-[#d9d2c5] bg-[#f8f6f1] px-1.5 text-[10px] text-[#64748b]">
                /
              </kbd>
            </span>
            <span className="inline-flex items-center gap-2 rounded-xl bg-[#1d4ed8] px-3 py-2 text-sm font-medium text-white">
              <Plus aria-hidden="true" className="h-4 w-4" />
              New note
            </span>
          </div>
        </header>

        <div className="grid flex-1 gap-6 px-5 py-6 sm:px-7 xl:grid-cols-[minmax(0,1fr)_270px]">
          <main className="flex min-w-0 flex-col gap-6">
            <section
              aria-labelledby="quiet-now-heading"
              className="rounded-2xl border border-[#dbe6ff] bg-gradient-to-br from-[#eef4ff] to-[#fdfefe] p-5 sm:p-6"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-[#1d4ed8]">
                    Right now
                  </p>
                  <h3 id="quiet-now-heading" className="mt-1 text-xl font-semibold">
                    Two or three things, not everything
                  </h3>
                </div>
                <span className="inline-flex items-center gap-1 rounded-full bg-white/80 px-2.5 py-1 text-xs text-[#475569]">
                  <Check aria-hidden="true" className="h-3.5 w-3.5 text-[#0f766e]" />
                  Saved 12 min ago
                </span>
              </div>

              <ul className="mt-4 grid gap-3 md:grid-cols-2">
                {mockPinned.slice(0, 2).map((note) => (
                  <li
                    key={note.id}
                    className="flex flex-col rounded-xl border border-white bg-white/90 p-4 shadow-sm"
                  >
                    <div className="flex items-center gap-2">
                      <span
                        aria-hidden="true"
                        className="h-2 w-2 rounded-full"
                        style={{ backgroundColor: note.spaceColor }}
                      />
                      <span className="text-xs text-[#64748b]">{note.space}</span>
                      <span className="ml-auto text-[11px] text-[#94a3b8]">
                        {note.updated}
                      </span>
                    </div>
                    <h4 className="mt-2 text-base font-semibold">{note.title}</h4>
                    <p className="mt-1 line-clamp-2 text-sm text-[#52606d]">{note.snippet}</p>
                    <span className="mt-3 inline-flex w-fit items-center gap-1 rounded-lg bg-[#eef4ff] px-3 py-1.5 text-sm font-medium text-[#1d4ed8]">
                      Continue writing
                      <span aria-hidden="true">→</span>
                    </span>
                  </li>
                ))}
              </ul>
            </section>

            <section
              aria-labelledby="quiet-capture-heading"
              className="rounded-2xl border border-[#e7e1d6] bg-white p-5"
            >
              <label
                id="quiet-capture-heading"
                htmlFor="quiet-capture"
                className="text-sm font-semibold"
              >
                What’s on your mind?
              </label>
              <div
                id="quiet-capture"
                role="textbox"
                aria-multiline="true"
                aria-label="Quick capture"
                className="mt-2 min-h-[74px] rounded-xl border border-[#e2ddd3] bg-[#fbfaf7] p-3 text-sm text-[#94a3b8]"
              >
                Capture a thought. It lands in Inbox — no title, folder or tag needed.
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-[#64748b]">
                  Enter saves to Inbox · Shift + Enter for a new line
                </p>
                <span className="inline-flex items-center gap-2 rounded-xl bg-[#1f2933] px-3 py-1.5 text-sm font-medium text-white">
                  Capture
                </span>
              </div>
            </section>

            <section aria-labelledby="quiet-recent-heading" className="rounded-2xl border border-[#e7e1d6] bg-white">
              <div className="flex items-center justify-between px-5 pt-4">
                <h3 id="quiet-recent-heading" className="text-base font-semibold">
                  Pick up where you left off
                </h3>
                <span className="text-xs font-medium text-[#1d4ed8]">All notes</span>
              </div>
              <ul className="mt-2 divide-y divide-[#f0ece3] px-2 pb-2">
                {mockRecent.map((note) => (
                  <li key={note.id} className="flex items-center gap-3 rounded-lg px-3 py-2.5 hover:bg-[#faf8f4]">
                    <span
                      aria-hidden="true"
                      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl"
                      style={{ backgroundColor: `${note.spaceColor}14`, color: note.spaceColor }}
                    >
                      <FileText className="h-4 w-4" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">{note.title}</p>
                      <p className="truncate text-xs text-[#64748b]">{note.snippet}</p>
                    </div>
                    <span className="hidden shrink-0 text-xs text-[#94a3b8] sm:block">
                      {note.updated}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          </main>

          <aside aria-label="Mock daily rail" className="flex flex-col gap-4">
            <section className="rounded-2xl border border-[#e7e1d6] bg-white p-4">
              <h3 className="flex items-center gap-2 text-sm font-semibold">
                <Clock aria-hidden="true" className="h-4 w-4 text-[#b45309]" />
                Today
              </h3>
              <ul className="mt-3 flex flex-col gap-2">
                {mockReminders.map((item) => (
                  <li key={item.label} className="flex items-start gap-2 text-sm">
                    <span
                      aria-hidden="true"
                      className="mt-0.5 flex h-4 w-4 items-center justify-center rounded border border-[#cbd5e1] bg-white"
                    />
                    <span className="flex-1">
                      {item.label}
                      <span className="block text-xs text-[#94a3b8]">{item.time}</span>
                    </span>
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-xs text-[#64748b]">
                Quiet hours from 22:00. Reminders only when you set them.
              </p>
            </section>

            <section className="rounded-2xl border border-[#e7e1d6] bg-white p-4">
              <h3 className="flex items-center gap-2 text-sm font-semibold">
                <Focus aria-hidden="true" className="h-4 w-4 text-[#1d4ed8]" />
                Focus
              </h3>
              <p className="mt-1 text-xs text-[#64748b]">Optional 25 minute timer for this note.</p>
              <div className="mt-3 flex items-center justify-between rounded-xl bg-[#f8f6f1] px-3 py-2">
                <span className="inline-flex items-center gap-2 text-sm font-medium">
                  <Timer aria-hidden="true" className="h-4 w-4" />
                  25:00
                </span>
                <span className="rounded-lg bg-[#e8efff] px-2.5 py-1 text-xs font-medium text-[#1d4ed8]">
                  Start
                </span>
              </div>
            </section>

            <section className="rounded-2xl border border-[#e7e1d6] bg-white p-4">
              <h3 className="text-sm font-semibold">Spaces</h3>
              <ul className="mt-2 flex flex-col gap-1.5">
                {mockSpaces.map((space) => (
                  <li key={space.name} className="flex items-center gap-2 text-sm text-[#475569]">
                    <span
                      aria-hidden="true"
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: space.color }}
                    />
                    {space.name}
                  </li>
                ))}
              </ul>
              <p className="mt-3 flex items-center gap-1.5 text-xs text-[#64748b]">
                <CircleDot aria-hidden="true" className="h-3.5 w-3.5" />
                Calm rail: working set and reminders stay beside the notes.
              </p>
            </section>
          </aside>
        </div>
      </div>
    </div>
  );
}

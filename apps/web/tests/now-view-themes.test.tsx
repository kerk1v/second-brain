import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NowView } from "@/components/now-view";
import { ThemeProvider } from "@/components/theme-context";
import { I18nProvider } from "@/lib/i18n";
import type { ThemeId } from "@/lib/themes";
import type { Workspace } from "@/lib/types";

const nav = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: nav.push }),
  usePathname: () => "/app/ws-1",
}));

const workspace: Workspace = {
  id: "ws-1",
  slug: "personal",
  name: "Personal",
  role: "owner",
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function doc(
  id: string,
  title: string,
  options: { inbox?: boolean; updated?: string } = {},
) {
  return {
    id,
    title,
    version: 1,
    created_at: "2026-12-18T10:00:00Z",
    updated_at: options.updated ?? "2026-12-20T10:00:00Z",
    space_id: null,
    inbox: options.inbox ?? true,
  };
}

const pinned = [doc("doc-a", "Pinned one"), doc("doc-b", "Pinned two")];
const recent = [
  doc("doc-a", "Pinned one"),
  doc("doc-b", "Pinned two"),
  doc("doc-c", "Recent inbox note"),
  doc("doc-d", "Later note", { inbox: false }),
];
const inboxResponse = {
  items: [doc("doc-c", "Recent inbox note"), doc("doc-e", "Fresh capture")],
  next_cursor: null,
};

const today = new Date();
const atToday = new Date(
  today.getFullYear(),
  today.getMonth(),
  today.getDate(),
  15,
  30,
).toISOString();
const atTomorrow = new Date(
  today.getFullYear(),
  today.getMonth(),
  today.getDate() + 1,
  9,
  0,
).toISOString();
const reminders = [
  {
    id: "rem-1",
    message: "Call the dentist",
    remind_at: atToday,
    timezone: "UTC",
    status: "scheduled",
    document_id: null,
    created_at: "2026-12-20T08:00:00Z",
    delivered_at: null,
  },
  {
    id: "rem-2",
    message: "Tomorrow task",
    remind_at: atTomorrow,
    timezone: "UTC",
    status: "scheduled",
    document_id: null,
    created_at: "2026-12-20T08:00:00Z",
    delivered_at: null,
  },
];
const spaces = [
  { id: "sp-1", name: "Work", icon: null, position: 0, created_at: "2026-12-18T10:00:00Z" },
  { id: "sp-2", name: "Health", icon: null, position: 1, created_at: "2026-12-18T10:00:00Z" },
];

function makeFetch(options: { createDetailId?: string } = {}) {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    const path = url.replace(/^https?:\/\/[^/]+/, "");
    if (path.endsWith("/now") && method === "GET") {
      return json({ pinned, recent });
    }
    if (path.endsWith("/preferences") && method === "PUT") {
      const body = JSON.parse((init?.body as string) ?? "{}");
      return json({
        quiet_hours_enabled: true,
        quiet_hours_start: "22:00",
        quiet_hours_end: "08:00",
        timezone: "UTC",
        theme: body.theme ?? "quiet-rail",
      });
    }
    if (path.endsWith("/reminders") && method === "GET") return json(reminders);
    if (path.endsWith("/spaces") && method === "GET") return json(spaces);
    if (/\/documents\/[^/]+\/pin$/.test(path) && (method === "PUT" || method === "DELETE")) {
      return new Response(null, { status: 204 });
    }
    if (path.endsWith("/documents") && method === "POST") {
      const id = options.createDetailId ?? "new-doc";
      return json(
        {
          ...doc(id, ""),
          content: { schema_version: 2, doc: { type: "doc", content: [] } },
          plaintext: "",
          created_by: "user-1",
          updated_by: "user-1",
          content_hash: "",
          tags: [],
        },
        201,
      );
    }
    if (/\/documents\/[^/]+$/.test(path) && method === "GET") {
      const id = path.split("/").pop() as string;
      const plaintext =
        id === "doc-d"
          ? "Later draft body"
          : id === "doc-a"
            ? "First paragraph\nSecond paragraph"
            : "";
      const base = [...pinned, ...recent].find((item) => item.id === id) ?? doc(id, "");
      return json({
        ...base,
        content: { schema_version: 2, doc: { type: "doc", content: [] } },
        plaintext,
        created_by: "user-1",
        updated_by: "user-1",
        content_hash: "",
        tags: [],
      });
    }
    if (path.endsWith("/documents?scope=inbox&limit=100") && method === "GET") {
      return json(inboxResponse);
    }
    return json({ detail: "not mocked" }, 404);
  });
}

function renderNow(theme: ThemeId, role: Workspace["role"] = "owner") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <ThemeProvider initialTheme={theme} workspaceId="ws-1">
          <NowView
            userId="user-1"
            workspace={{ ...workspace, role }}
            userName="Alex"
          />
        </ThemeProvider>
      </I18nProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  nav.push.mockReset();
  window.localStorage.clear();
  delete document.documentElement.dataset.theme;
});

describe("NowView theme dashboards", () => {
  it("renders Quiet Rail with pinned hero, capture, recent notes and daily rail", async () => {
    vi.stubGlobal("fetch", makeFetch());
    renderNow("quiet-rail");

    expect(
      await screen.findByRole("heading", { name: "Two or three things, not everything" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Right now")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toContain("Alex");
    expect(screen.getAllByText("Pinned one").length).toBeGreaterThan(0);
    expect(
      screen.getAllByRole("link", { name: "Continue writing" })[0],
    ).toHaveAttribute("href", "/app/ws-1/doc/doc-a");
    expect(screen.getByText("What’s on your mind?")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Pick up where you left off" })).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Daily rail" })).toBeInTheDocument();
    expect(await screen.findByText("Call the dentist")).toBeInTheDocument();
    expect(screen.queryByText("Tomorrow task")).not.toBeInTheDocument();
    expect(screen.getByText("Work")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Focus mode" })).toBeInTheDocument();
  });

  it("renders Quiet Rail read-only for viewers", async () => {
    vi.stubGlobal("fetch", makeFetch());
    renderNow("quiet-rail", "viewer");
    await screen.findByRole("heading", { name: "Two or three things, not everything" });
    expect(screen.queryByText("What’s on your mind?")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Pin to Now" })).not.toBeInTheDocument();
  });

  it("renders Spotlight with one hero thing, capture card and recent cards", async () => {
    const fetchMock = makeFetch();
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderNow("spotlight");

    expect(await screen.findByText("One thing at a time")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Pinned one" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Resume writing/ })).toHaveAttribute(
      "href",
      "/app/ws-1/doc/doc-a",
    );
    expect(screen.getByRole("link", { name: "Switch note" })).toHaveAttribute(
      "href",
      "/app/ws-1/notes",
    );
    expect(screen.getByRole("heading", { name: "Capture a thought" })).toBeInTheDocument();
    expect(screen.getByText("Max three pinned")).toBeInTheDocument();
    expect(screen.getByText("Recent inbox note")).toBeInTheDocument();
    expect(screen.getByText("Later note")).toBeInTheDocument();

    await user.click(screen.getAllByRole("button", { name: "Pin to Now" })[0]);
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          (call) =>
            String(call[0]).endsWith("/documents/doc-c/pin") &&
            (call[1] as RequestInit | undefined)?.method === "PUT",
        ),
      ).toBe(true),
    );
  });

  it("renders Command Deck with pinned list, preview pane, commands and note switching", async () => {
    vi.stubGlobal("fetch", makeFetch());
    const user = userEvent.setup();
    renderNow("command-deck");

    expect(await screen.findByRole("heading", { name: "Preview" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Pinned" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Recent" })).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Command palette" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Search/ })).toHaveAttribute(
      "href",
      "/app/ws-1/search",
    );
    expect(await screen.findByText("First paragraph")).toBeInTheDocument();
    expect(screen.getByText("Second paragraph")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Later note" }));
    expect(await screen.findByText("Later draft body")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Later note" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open note" })).toHaveAttribute(
      "href",
      "/app/ws-1/doc/doc-d",
    );
  });

  it("creates a note from the Command Deck and opens it", async () => {
    vi.stubGlobal("fetch", makeFetch());
    const user = userEvent.setup();
    renderNow("command-deck");
    await screen.findByRole("heading", { name: "Preview" });
    await user.click(screen.getByRole("button", { name: "New note" }));
    await waitFor(() =>
      expect(nav.push).toHaveBeenCalledWith("/app/ws-1/doc/new-doc"),
    );
  });

  it("renders Triage Desk columns and moves an Inbox note into Doing now", async () => {
    const fetchMock = makeFetch();
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderNow("triage-desk");

    expect(
      await screen.findByRole("heading", { name: "Triage desk" }),
    ).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Inbox" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Doing now" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Later" })).toBeInTheDocument();
    expect(await screen.findByText("Fresh capture")).toBeInTheDocument();
    expect(screen.getByText("2 items")).toBeInTheDocument();
    expect(screen.getByText("2 of 3")).toBeInTheDocument();
    expect(screen.getByText("1 notes")).toBeInTheDocument();
    expect(screen.getByText("Later note")).toBeInTheDocument();
    expect(screen.getByText("Add another thing when you are ready")).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Move Fresh capture to Doing now" }),
    );
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          (call) =>
            String(call[0]).endsWith("/documents/doc-e/pin") &&
            (call[1] as RequestInit | undefined)?.method === "PUT",
        ),
      ).toBe(true),
    );
  });

  it("creates a note from the Triage Desk", async () => {
    vi.stubGlobal("fetch", makeFetch());
    const user = userEvent.setup();
    renderNow("triage-desk");
    await screen.findByRole("heading", { name: "Triage desk" });
    await user.click(screen.getByRole("button", { name: "New note" }));
    await waitFor(() =>
      expect(nav.push).toHaveBeenCalledWith("/app/ws-1/doc/new-doc"),
    );
  });
});

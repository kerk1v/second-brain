import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ShareLinksPanel } from "@/components/share-links-panel";
import { SharedNoteView } from "@/components/shared-note-view";
import { SpacesPanel } from "@/components/spaces-panel";
import { I18nProvider } from "@/lib/i18n";
import type { Space, Workspace } from "@/lib/types";

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderWithQuery(ui: React.ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">{ui}</I18nProvider>
    </QueryClientProvider>,
  );
}

const projectSpace: Space = {
  id: "sp-1",
  name: "Website launch",
  position: 0,
  kind: "project",
  outcome: "Launch the site",
  status: "active",
  due_date: "2026-12-31",
  archived_at: null,
  created_at: "2026-12-22T10:00:00Z",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("SpacesPanel PARA controls", () => {
  it("creates a project with outcome and due date, adds PARA spaces and archives a space", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/spaces/para?locale=en") && method === "POST") {
        return json([
          {
            ...projectSpace,
            id: "sp-area",
            name: "Areas",
            kind: "area",
            outcome: null,
            due_date: null,
          },
        ], 201);
      }
      if (url.includes("/spaces/sp-1") && method === "PATCH") {
        return json({ ...projectSpace, archived_at: "2026-12-22T11:00:00Z" });
      }
      if (url.endsWith("/spaces") && method === "POST") {
        const body = JSON.parse((init?.body as string) ?? "{}");
        return json({ ...projectSpace, ...body, id: "sp-new" }, 201);
      }
      if (url.includes("/spaces")) {
        return json([projectSpace]);
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithQuery(<SpacesPanel userId="user-1" workspace={workspace} onSelectSpace={() => {}} />);

    expect((await screen.findAllByText("Website launch")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Project").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Active").length).toBeGreaterThan(0);
    expect(screen.getByText("Launch the site")).toBeInTheDocument();

    await user.type(screen.getByPlaceholderText("New space name"), "New project");
    await user.selectOptions(screen.getByLabelText("PARA kind"), "project");
    await user.type(screen.getByPlaceholderText("What does done look like?"), "Ship it");
    fireEventChangeDate(screen.getByLabelText("Due date (optional)"), "2026-12-30");
    await user.click(screen.getByRole("button", { name: "Create space" }));
    await waitFor(() => {
      const post = fetchMock.mock.calls.find(
        (call) =>
          String(call[0]).endsWith("/spaces") &&
          (call[1] as RequestInit | undefined)?.method === "POST",
      );
      expect(post).toBeTruthy();
      const body = JSON.parse((post?.[1] as RequestInit).body as string);
      expect(body).toMatchObject({
        name: "New project",
        kind: "project",
        outcome: "Ship it",
        due_date: "2026-12-30",
      });
    });

    await user.click(screen.getByRole("button", { name: "Add PARA spaces" }));
    expect(await screen.findByText("PARA spaces are ready.")).toBeInTheDocument();
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some((call) =>
          String(call[0]).includes("/spaces/para?locale=en"),
        ),
      ).toBe(true),
    );

    await user.click(screen.getByRole("button", { name: "Archive space Website launch" }));
    await waitFor(() => {
      const patch = fetchMock.mock.calls.find(
        (call) => String(call[0]).includes("/spaces/sp-1"),
      );
      const body = JSON.parse((patch?.[1] as RequestInit).body as string);
      expect(body).toEqual({ archived: true });
    });
  });
  it("shows archived spaces and permanently deletes one after confirmation", async () => {
    const archivedSpace: Space = {
      ...projectSpace,
      id: "sp-arch",
      name: "Old project",
      archived_at: "2026-12-22T12:00:00Z",
    };
    let deleted = false;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/spaces/sp-arch/permanent") && method === "DELETE") {
        deleted = true;
        return new Response(null, { status: 204 });
      }
      if (url.includes("/spaces?include_archived=true")) {
        return json(deleted ? [projectSpace] : [projectSpace, archivedSpace]);
      }
      if (url.endsWith("/spaces") && method === "GET") {
        return json([projectSpace]);
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithQuery(
      <SpacesPanel userId="user-1" workspace={workspace} onSelectSpace={() => {}} />,
    );
    expect((await screen.findAllByText("Website launch")).length).toBeGreaterThan(0);
    expect(screen.queryByText("Old project")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Show archived spaces" }));
    expect(await screen.findByText("Old project")).toBeInTheDocument();
    const permanentButton = screen.getByRole("button", {
      name: "Delete permanently Old project",
    });
    expect(
      screen.getByRole("button", { name: "Unarchive space Old project" }),
    ).toBeInTheDocument();

    await user.click(permanentButton);
    const confirmGroup = screen.getByRole("group", {
      name: "Delete permanently Old project",
    });
    expect(confirmGroup).toHaveTextContent(
      "Permanently delete this space? Its notes move to the Inbox. This cannot be undone.",
    );
    expect(
      fetchMock.mock.calls.some((call) => String(call[0]).endsWith("/permanent")),
    ).toBe(false);

    await user.click(
      within(confirmGroup).getByRole("button", { name: "Delete permanently" }),
    );
    await waitFor(() => expect(deleted).toBe(true));
    await waitFor(() =>
      expect(screen.queryByText("Old project")).not.toBeInTheDocument(),
    );
  });

  it("tells the user when all PARA spaces already exist", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/spaces/para?locale=en") && method === "POST") {
        return json([], 201);
      }
      if (url.includes("/spaces")) {
        return json([]);
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithQuery(<SpacesPanel userId="user-1" workspace={workspace} onSelectSpace={() => {}} />);
    await user.click(await screen.findByRole("button", { name: "Add PARA spaces" }));
    expect(
      await screen.findByText("All PARA spaces already exist."),
    ).toBeInTheDocument();
  });
});

function fireEventChangeDate(element: HTMLElement, value: string) {
  const input = element as HTMLInputElement;
  const setter = Object.getOwnPropertyDescriptor(
    window.HTMLInputElement.prototype,
    "value",
  )?.set;
  setter?.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
  input.dispatchEvent(new Event("change", { bubbles: true }));
}

describe("ShareLinksPanel", () => {
  it("creates a read-only share link and revokes it", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/share-links") && method === "POST") {
        return json(
          {
            id: "link-1",
            created_at: "2026-12-22T10:00:00Z",
            expires_at: "2027-01-21T10:00:00Z",
            revoked_at: null,
            token: "tok-abc",
            path: "/share/tok-abc",
          },
          201,
        );
      }
      if (url.endsWith("/share-links/link-1") && method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/share-links")) {
        return json({
          items: [
            {
              id: "link-1",
              created_at: "2026-12-22T10:00:00Z",
              expires_at: null,
              revoked_at: null,
            },
          ],
        });
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithQuery(
      <ShareLinksPanel userId="user-1" workspace={workspace} documentId="doc-1" />,
    );
    await user.click(await screen.findByRole("button", { name: "Create read-only link" }));
    expect(await screen.findByText(/Read-only link created\./)).toBeInTheDocument();
    expect(screen.getByText(/\/share\/tok-abc$/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Revoke link" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          (call) =>
            String(call[0]).endsWith("/share-links/link-1") &&
            (call[1] as RequestInit | undefined)?.method === "DELETE",
        ),
      ).toBe(true),
    );
  });
});

describe("SharedNoteView", () => {
  it("renders a shared note with summary and headings, and an unavailable message for missing links", () => {
    render(
      <I18nProvider initialLocale="en">
        <SharedNoteView
          document={{
            title: "Shared note",
            summary: "Key points",
            source_url: "https://example.com/source",
            plaintext: "Hello world",
            updated_at: "2026-12-22T10:00:00Z",
            content: {
              schema_version: 2,
              doc: {
                type: "doc",
                content: [
                  { type: "heading", attrs: { level: 2 }, content: [{ type: "text", text: "Details" }] },
                  { type: "paragraph", content: [{ type: "text", text: "Hello world" }] },
                ],
              },
            },
          }}
        />
      </I18nProvider>,
    );
    expect(screen.getByRole("heading", { name: "Shared note" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Details" })).toBeInTheDocument();
    expect(screen.getByText(/Key points/)).toBeInTheDocument();
    expect(screen.getByText("Hello world")).toBeInTheDocument();
  });

  it("shows the unavailable state when the link is invalid", () => {
    render(
      <I18nProvider initialLocale="en">
        <SharedNoteView document={null} />
      </I18nProvider>,
    );
    expect(screen.getByText("Link unavailable")).toBeInTheDocument();
  });
});

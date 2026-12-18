import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NowView } from "@/components/now-view";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const doc = (id: string, title: string) => ({
  id,
  title,
  version: 1,
  created_at: "2026-12-18T10:00:00Z",
  updated_at: "2026-12-18T10:00:00Z",
  space_id: null,
  inbox: true,
});

function renderNow() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <NowView userId="user-1" workspace={workspace} />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("NowView", () => {
  it("shows pinned and recent notes and pins an unpinned note", async () => {
    let pinned = [doc("doc-1", "Pinned note")];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/now")) return json({ pinned, recent: [doc("doc-1", "Pinned note"), doc("doc-2", "Recent note")] });
      if (url.endsWith("/documents/doc-2/pin") && method === "PUT") {
        pinned = [...pinned, doc("doc-2", "Recent note")];
        return new Response(null, { status: 204 });
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderNow();

    expect((await screen.findAllByText("Pinned note")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Recent note").length).toBeGreaterThan(0);
    const pinButtons = screen.getAllByRole("button", { name: "Pin to Now" });
    await user.click(pinButtons[0]);
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/backend/v1/workspaces/ws-1/documents/doc-2/pin",
        expect.objectContaining({ method: "PUT" }),
      ),
    );
  });

  it("shows the pin limit error from the API", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/now")) return json({ pinned: [], recent: [doc("doc-1", "Note")] });
      if (url.endsWith("/pin") && (init?.method ?? "GET") === "PUT") {
        return json(
          {
            type: "urn:secondbrain:problem:pin-limit",
            title: "Pin limit",
            status: 409,
            detail: "You can pin at most 3 notes in Now",
          },
          409,
        );
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderNow();
    await screen.findByText("Note");
    await user.click(screen.getByRole("button", { name: "Pin to Now" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("at most 3 notes");
  });
});

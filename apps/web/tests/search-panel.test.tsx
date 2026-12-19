import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SearchPanel } from "@/components/search-panel";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("SearchPanel", () => {
  it("submits a query with tag and space filters and renders plain-text snippets", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/tags")) return json([{ id: "tag-1", name: "animals" }]);
      if (url.endsWith("/spaces")) return json([{ id: "space-1", name: "Ideas", position: 0, created_at: "2026-12-18T10:00:00Z" }]);
      if (url.includes("/search?")) {
        return json({
          total: 1,
          items: [
            {
              id: "doc-1",
              title: "Zebra guide",
              version: 2,
              created_at: "2026-12-18T10:00:00Z",
              updated_at: "2026-12-18T10:00:00Z",
              space_id: "space-1",
              inbox: false,
              snippet: "All about **zebras**",
              rank: 0.5,
            },
          ],
        });
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <I18nProvider initialLocale="en">
          <SearchPanel userId="user-1" workspace={workspace} />
        </I18nProvider>
      </QueryClientProvider>,
    );

    await user.type(screen.getByLabelText("Search your notes..."), "zebra");
    await user.selectOptions(await screen.findByLabelText("Tag"), "animals");
    await user.selectOptions(await screen.findByLabelText("Space"), "space-1");
    await user.click(screen.getByRole("button", { name: "Search" }));

    expect(await screen.findByText("Zebra guide")).toBeInTheDocument();
    expect(screen.getByText("All about **zebras**")).toBeInTheDocument();
    expect(screen.getByText(/1 results/)).toBeInTheDocument();
    expect(screen.getByText(/Keyword search/)).toBeInTheDocument();
    const searchCall = fetchMock.mock.calls.find((call) => String(call[0]).includes("/search?"));
    const requested = new URL(String(searchCall?.[0]), "http://test");
    expect(requested.searchParams.get("q")).toBe("zebra");
    expect(requested.searchParams.get("tag")).toBe("animals");
    expect(requested.searchParams.get("space_id")).toBe("space-1");
  });

  it("shows the empty result message", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/tags") || url.endsWith("/spaces")) return json([]);
      if (url.includes("/search?")) return json({ total: 0, items: [] });
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <I18nProvider initialLocale="en">
          <SearchPanel userId="user-1" workspace={workspace} />
        </I18nProvider>
      </QueryClientProvider>,
    );
    await user.type(screen.getByLabelText("Search your notes..."), "nothing");
    await user.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(screen.getByText("No results.")).toBeInTheDocument());
  });
});

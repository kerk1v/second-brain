import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BacklinksPanel } from "@/components/backlinks-panel";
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

describe("BacklinksPanel", () => {
  it("labels cross-space backlinks with their space name and Inbox for notes without a space", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/spaces")) {
        return json([
          { id: "space-work", name: "Work", position: 0, created_at: "2026-12-21T10:00:00Z" },
        ]);
      }
      if (url.endsWith("/documents/doc-1/backlinks")) {
        return json({
          items: [
            {
              id: "doc-2",
              title: "Source in Work",
              version: 1,
              created_at: "2026-12-21T10:00:00Z",
              updated_at: "2026-12-21T10:00:00Z",
              space_id: "space-work",
              inbox: false,
            },
            {
              id: "doc-3",
              title: "Source in Inbox",
              version: 1,
              created_at: "2026-12-21T10:00:00Z",
              updated_at: "2026-12-21T10:00:00Z",
              space_id: null,
              inbox: true,
            },
          ],
        });
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <I18nProvider initialLocale="en">
          <BacklinksPanel userId="user-1" workspace={workspace} documentId="doc-1" />
        </I18nProvider>
      </QueryClientProvider>,
    );

    const workLink = await screen.findByRole("link", { name: "Source in Work" });
    expect(workLink).toHaveAttribute("href", "/app/ws-1/doc/doc-2");
    expect(screen.getByRole("link", { name: "Source in Inbox" })).toHaveAttribute(
      "href",
      "/app/ws-1/doc/doc-3",
    );
    expect(await screen.findByText("Work")).toBeInTheDocument();
    expect(screen.getByText("Inbox")).toBeInTheDocument();
  });
});

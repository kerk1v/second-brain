import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VersionsPanel } from "@/components/versions-panel";
import { I18nProvider } from "@/lib/i18n";
import type { DocumentDetail, VersionSummary, Workspace } from "@/lib/types";

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

const versions: VersionSummary[] = Array.from({ length: 8 }, (_, index) => {
  const version = 8 - index;
  return {
    id: `ver-${version}`,
    version,
    title: version === 8 ? "Current draft" : `Draft ${version}`,
    source: version % 2 === 0 ? "autosave" : "manual",
    created_by: "u-1",
    created_at: `2026-12-22T10:0${index}:00Z`,
  } as VersionSummary;
});

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderPanel(role: Workspace["role"] = "owner") {
  const calls: Array<{ url: string; method: string }> = [];
  const onRestored = vi.fn();
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ url, method });
    if (url.endsWith("/versions") && method === "GET") {
      return json({ items: versions });
    }
    if (url.endsWith("/versions/5/restore") && method === "POST") {
      const restored = {
        id: "doc-1",
        title: "Draft 5",
        content: { schema_version: 2, doc: { type: "doc", content: [] } },
        version: 9,
      } as unknown as DocumentDetail;
      return json(restored);
    }
    return json({ detail: "not mocked" }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <VersionsPanel
          userId="u-1"
          workspace={{ ...workspace, role }}
          documentId="doc-1"
          currentVersion={8}
          onRestored={onRestored}
        />
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { calls, onRestored };
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("VersionsPanel", () => {
  it("renders a compact scrollable version list with restore actions", async () => {
    const { calls, onRestored } = renderPanel();
    const list = await screen.findByRole("list", { name: "Version history" });
    expect(list).toHaveClass("overflow-y-auto");
    expect(list).toHaveClass("max-h-48");
    expect(list).toHaveAttribute("tabindex", "0");
    expect(await screen.findByTestId("version-row-8")).toBeInTheDocument();
    expect(screen.getByTestId("version-row-1")).toBeInTheDocument();
    // The current version has no restore action.
    expect(screen.getAllByRole("button", { name: "Restore" })).toHaveLength(7);

    const user = userEvent.setup();
    const row = screen.getByTestId("version-row-5");
    const restore = Array.from(row.querySelectorAll("button"))[0];
    expect(restore).toBeTruthy();
    await user.click(restore);
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/versions/5/restore"))).toBe(
        true,
      ),
    );
    await waitFor(() => expect(onRestored).toHaveBeenCalled());
  });

  it("hides restore actions for viewers", async () => {
    renderPanel("viewer");
    await screen.findByTestId("version-row-5");
    expect(screen.queryByRole("button", { name: "Restore" })).not.toBeInTheDocument();
  });
});

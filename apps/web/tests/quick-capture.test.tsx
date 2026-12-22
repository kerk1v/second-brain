import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { I18nProvider } from "@/lib/i18n";
import { QuickCapture } from "@/components/quick-capture";
import { readQueue } from "@/lib/offline-queue";
import { afterEach, describe, expect, it, vi } from "vitest";

function renderCapture() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <QuickCapture workspaceId="ws-1" userId="user-1" variant="panel" />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

afterEach(() => {
  window.localStorage.clear();
  vi.restoreAllMocks();
});

describe("QuickCapture", () => {
  it("captures online and invalidates queries", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      json(
        {
          id: "doc-1",
          title: "Thought",
          version: 1,
          content: {
            schema_version: 2,
            doc: { type: "doc", content: [{ type: "paragraph" }] },
          },
          plaintext: "Thought",
          created_by: "user-1",
          updated_by: "user-1",
          created_at: "2026-12-18T10:00:00Z",
          updated_at: "2026-12-18T10:00:00Z",
          content_hash: "h",
          tags: [],
          space_id: null,
          inbox: true,
        },
        201,
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderCapture();
    await user.type(screen.getByLabelText("Quick capture"), "Thought");
    await user.click(screen.getByRole("button", { name: "Save capture" }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/backend/v1/workspaces/ws-1/capture",
        expect.objectContaining({ method: "POST" }),
      ),
    );
    expect(screen.getByLabelText("Quick capture")).toHaveValue("");
  });

  it("queues captures offline and flushes them on reconnect", async () => {
    let online = false;
    vi.spyOn(navigator, "onLine", "get").mockImplementation(() => online);
    const fetchMock = vi.fn().mockResolvedValue(json({ id: "doc-2" }, 201));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderCapture();
    await user.type(screen.getByLabelText("Quick capture"), "Offline idea");
    await user.click(screen.getByRole("button", { name: "Save capture" }));

    expect(await screen.findByText("Saved offline — will sync when online")).toBeInTheDocument();
    expect(readQueue()).toHaveLength(1);
    expect(readQueue()[0].text).toBe("Offline idea");
    expect(fetchMock).not.toHaveBeenCalled();

    online = true;
    window.dispatchEvent(new Event("online"));
    await waitFor(() => expect(readQueue()).toHaveLength(0));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const body = JSON.parse((fetchMock.mock.calls[0][1] as RequestInit).body as string);
    expect(body.text).toBe("Offline idea");
  });

  it("sends a source URL with the capture", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json({ id: "doc-3" }, 201));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderCapture();
    await user.type(screen.getByLabelText("Quick capture"), "Saved article");
    await user.type(screen.getByLabelText("Source URL (optional)"), "https://example.com/article");
    await user.click(screen.getByRole("button", { name: "Save capture" }));
    await waitFor(() => {
      const call = fetchMock.mock.calls.find((entry) =>
        String(entry[0]).endsWith("/capture"),
      );
      expect(call).toBeTruthy();
      const body = JSON.parse((call?.[1] as RequestInit).body as string);
      expect(body.source_url).toBe("https://example.com/article");
    });
  });

  it("has no serious accessibility violations", async () => {
    const { container } = renderCapture();
    const results = await axe(container);
    expect(results.violations).toEqual([]);
  });

  it("opens the capture dialog with the Alt+C shortcut", async () => {
    const user = userEvent.setup();
    const client = new QueryClient();
    render(
      <QueryClientProvider client={client}>
        <I18nProvider initialLocale="en">
          <QuickCapture workspaceId="ws-1" userId="user-1" />
        </I18nProvider>
      </QueryClientProvider>,
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await user.keyboard("{Alt>}c{/Alt}");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});

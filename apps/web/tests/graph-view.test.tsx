import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GraphView } from "@/components/graph-view";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const pushMock = vi.hoisted(() => vi.fn());
const cyOnMock = vi.hoisted(() => vi.fn());
const cyDestroyMock = vi.hoisted(() => vi.fn());
const cytoscapeMock = vi.hoisted(() =>
  vi.fn(() => ({ on: cyOnMock, destroy: cyDestroyMock })),
);

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

vi.mock("cytoscape", () => ({
  default: cytoscapeMock,
}));

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderGraph() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <GraphView userId="user-1" workspace={workspace} initialDocumentId="doc-1" />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.clearAllMocks();
});

describe("GraphView", () => {
  it("renders the accessible list, canvas and switches scope", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/documents?limit=100")) {
        return json({
          items: [
            { id: "doc-1", title: "Start", version: 1, created_at: "2026-12-19T10:00:00Z", updated_at: "2026-12-19T10:00:00Z", space_id: null, inbox: true },
            { id: "doc-2", title: "Middle", version: 1, created_at: "2026-12-19T10:00:00Z", updated_at: "2026-12-19T10:00:00Z", space_id: null, inbox: true },
          ],
          next_cursor: null,
        });
      }
      if (url.includes("/graph?scope=local")) {
        return json({
          scope: "local",
          depth: 1,
          truncated: false,
          total_nodes: 3,
          nodes: [
            { id: "doc-1", title: "Start", kind: "document", degree: 2 },
            { id: "doc-2", title: "Middle", kind: "document", degree: 1 },
            { id: "ghost:missing note", title: "Missing Note", kind: "ghost", degree: 1 },
          ],
          edges: [
            { source: "doc-1", target: "doc-2", link_type: "wiki" },
            { source: "doc-1", target: "ghost:missing note", link_type: "wiki" },
          ],
        });
      }
      if (url.includes("/graph?scope=workspace")) {
        return json({
          scope: "workspace",
          depth: 0,
          truncated: true,
          total_nodes: 5,
          nodes: [{ id: "doc-3", title: "Workspace note", kind: "document", degree: 0 }],
          edges: [],
        });
      }
      return json({ detail: "not found" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    renderGraph();

    expect(await screen.findByRole("link", { name: "Middle" })).toHaveAttribute(
      "href",
      "/app/ws-1/doc/doc-2",
    );
    expect(screen.getByText(/Missing Note \(Missing note\)/)).toBeInTheDocument();
    expect(screen.getByText("Start → Middle")).toBeInTheDocument();
    expect(screen.getAllByText("1 links")).toHaveLength(2);
    expect(screen.getByText("2 links")).toBeInTheDocument();
    expect(screen.getByTestId("graph-canvas")).toHaveAttribute(
      "aria-label",
      expect.stringContaining("Interactive graph"),
    );

    await waitFor(() => expect(cytoscapeMock).toHaveBeenCalled());
    const options = (cytoscapeMock.mock.calls[0] as unknown as [Record<string, unknown>])[0];
    const elements = options.elements as Array<{ data: Record<string, unknown> }>;
    expect(elements).toHaveLength(5);
    expect(elements.some((item) => item.data.kind === "ghost")).toBe(true);

    // Node tap opens the note; ghost taps do not navigate.
    const tapHandler = cyOnMock.mock.calls.find((call) => call[1] === "node")?.[2] as (
      event: unknown,
    ) => void;
    tapHandler({ target: { data: () => ({ id: "doc-2", kind: "document" }) } });
    expect(pushMock).toHaveBeenCalledWith("/app/ws-1/doc/doc-2");
    pushMock.mockClear();
    tapHandler({ target: { data: () => ({ id: "ghost:missing note", kind: "ghost" }) } });
    expect(pushMock).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText("Graph scope"), {
      target: { value: "workspace" },
    });
    expect(await screen.findByText("Workspace note")).toBeInTheDocument();
    expect(screen.getByText(/Showing a bounded view/)).toBeInTheDocument();
  });
});

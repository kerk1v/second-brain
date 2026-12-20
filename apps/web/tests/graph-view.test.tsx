import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GraphView } from "@/components/graph-view";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const pushMock = vi.hoisted(() => vi.fn());
const cyMocks = vi.hoisted(() => {
  const elements = vi.fn(() => ({
    addClass: vi.fn(),
    removeClass: vi.fn(),
  }));
  const instance = {
    on: vi.fn(),
    destroy: vi.fn(),
    zoom: vi.fn((level?: number) => (level === undefined ? 1 : level)),
    getZoom: vi.fn(() => 1),
    fit: vi.fn(),
    elements,
  };
  return { instance, cytoscape: vi.fn(() => instance) };
});

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

vi.mock("cytoscape", () => ({
  default: cyMocks.cytoscape,
}));

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const localGraph = {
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
};

const documentsResponse = {
  items: [
    { id: "doc-1", title: "Start", version: 1, created_at: "2026-12-19T10:00:00Z", updated_at: "2026-12-19T10:00:00Z", space_id: null, inbox: true },
    { id: "doc-2", title: "Middle", version: 1, created_at: "2026-12-19T10:00:00Z", updated_at: "2026-12-19T10:00:00Z", space_id: null, inbox: true },
  ],
  next_cursor: null,
};

function makeFetch(workspaceGraph: unknown) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.includes("/documents?limit=100")) return json(documentsResponse);
    if (url.includes("/graph?scope=local")) return json(localGraph);
    if (url.includes("/graph?scope=workspace")) return json(workspaceGraph);
    return json({ detail: "not found" }, 404);
  });
}

function renderGraph(initialDocumentId: string | null = "doc-1") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <GraphView userId="user-1" workspace={workspace} initialDocumentId={initialDocumentId} />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

type GraphElement = { data: Record<string, unknown>; classes?: string };
type CytoscapeOptions = {
  elements: GraphElement[];
  style: Array<{ selector: string; style: Record<string, unknown> }>;
  layout: Record<string, unknown>;
};

function lastOptions(): CytoscapeOptions {
  const call = cyMocks.cytoscape.mock.calls.at(-1) as unknown as [CytoscapeOptions];
  return call[0];
}

function nodeElements(options: CytoscapeOptions): GraphElement[] {
  return options.elements.filter((item) => typeof item.data.source !== "string");
}

const largeWorkspaceGraph = {
  scope: "workspace",
  depth: 0,
  truncated: false,
  total_nodes: 31,
  nodes: [
    ...Array.from({ length: 30 }, (_, index) => ({
      id: `doc-${index}`,
      title: `Note ${index}`,
      kind: "document",
      degree: index < 10 ? 20 - index : 1,
    })),
    { id: "doc-iso", title: "Isolated note", kind: "document", degree: 0 },
  ],
  edges: [],
};

afterEach(() => {
  vi.clearAllMocks();
});

describe("GraphView", () => {
  it("renders the accessible list, canvas and switches scope", async () => {
    const fetchMock = makeFetch({
      scope: "workspace",
      depth: 0,
      truncated: true,
      total_nodes: 5,
      nodes: [{ id: "doc-3", title: "Workspace note", kind: "document", degree: 0 }],
      edges: [],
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

    await waitFor(() => expect(cyMocks.cytoscape).toHaveBeenCalled());
    const options = lastOptions();
    expect(options.elements).toHaveLength(5);
    expect(options.elements.some((item) => item.data.kind === "ghost")).toBe(true);

    // Node tap opens the note; ghost taps do not navigate.
    const tapHandler = cyMocks.instance.on.mock.calls.find(
      (call) => call[0] === "tap" && call[1] === "node",
    )?.[2] as (event: unknown) => void;
    tapHandler({ target: { data: () => ({ id: "doc-2", kind: "document" }) } });
    expect(pushMock).toHaveBeenCalledWith("/app/ws-1/doc/doc-2");
    pushMock.mockClear();
    tapHandler({ target: { data: () => ({ id: "ghost:missing note", kind: "ghost" }) } });
    expect(pushMock).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText("Graph scope"), {
      target: { value: "workspace" },
    });
    expect(await screen.findByRole("link", { name: "Workspace note" })).toBeInTheDocument();
    expect(screen.getByText(/Showing a bounded view/)).toBeInTheDocument();
  });

  it("draws a calm, labelled-by-exception graph on a larger canvas", async () => {
    vi.stubGlobal("fetch", makeFetch(largeWorkspaceGraph));
    renderGraph();

    await waitFor(() => expect(cyMocks.cytoscape).toHaveBeenCalled());
    expect(screen.getByTestId("graph-canvas").className).toContain("h-[32rem]");
    const options = lastOptions();
    expect(options.layout.animate).toBe(false);
    expect(options.layout.name).toBe("cose");

    const nodes = nodeElements(options);
    expect(nodes).toHaveLength(3);
    const root = nodes.find((item) => item.data.id === "doc-1");
    expect(root?.classes).toContain("root");
    expect(root?.classes).toContain("always-label");

    const selectors = options.style.map((rule) => rule.selector);
    expect(selectors).toContain("node.always-label");
    expect(selectors).toContain("node.hover-label");
    expect(selectors).toContain('node[kind = "ghost"]');
    expect(selectors).toContain("node.root");
    expect(selectors).toContain("edge.highlighted");
    expect(selectors).toContain(".dimmed");
    const labelRule = options.style.find((rule) => rule.selector === "node.always-label");
    expect(labelRule?.style.label).toBe("data(label)");
  });

  it("declutters large graphs: only hubs are labelled until Show all labels is on", async () => {
    vi.stubGlobal("fetch", makeFetch(largeWorkspaceGraph));
    const user = userEvent.setup();
    renderGraph();

    fireEvent.change(await screen.findByLabelText("Graph scope"), {
      target: { value: "workspace" },
    });
    await screen.findByRole("link", { name: "Isolated note" });
    await waitFor(() => expect(cyMocks.cytoscape).toHaveBeenCalled());

    // Workspace canvas: 31 notes, unlinked one hidden by default, 30 drawn.
    let options = lastOptions();
    let nodes = nodeElements(options);
    expect(nodes).toHaveLength(30);
    expect(nodes.some((item) => item.data.id === "doc-iso")).toBe(false);
    expect(options.layout.name).toBe("cose");
    const labelled = nodes.filter((item) => item.classes?.includes("always-label"));
    expect(labelled.map((item) => item.data.id).sort()).toEqual([
      "doc-0",
      "doc-1",
      "doc-2",
      "doc-3",
      "doc-4",
      "doc-5",
      "doc-6",
      "doc-7",
    ]);
    expect(screen.getByText("1 unlinked note is hidden from the canvas.")).toBeInTheDocument();

    const toggle = screen.getByRole("button", { name: "Show all labels" });
    expect(toggle).toHaveAttribute("aria-pressed", "false");
    await user.click(toggle);
    await waitFor(() => {
      options = lastOptions();
      nodes = nodeElements(options);
      return nodes.every((item) => item.classes?.includes("always-label"));
    });
    expect(screen.getByRole("button", { name: "Show all labels" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("switches to a concentric layout for dense graphs", async () => {
    const dense = {
      scope: "workspace",
      depth: 0,
      truncated: false,
      total_nodes: 60,
      nodes: Array.from({ length: 60 }, (_, index) => ({
        id: `doc-${index}`,
        title: `Note ${index}`,
        kind: "document",
        degree: index < 10 ? 12 - Math.floor(index / 2) : 1,
      })),
      edges: [],
    };
    vi.stubGlobal("fetch", makeFetch(dense));
    renderGraph();
    fireEvent.change(await screen.findByLabelText("Graph scope"), {
      target: { value: "workspace" },
    });
    await screen.findByRole("link", { name: "Note 59" });
    await waitFor(() => expect(cyMocks.cytoscape).toHaveBeenCalled());
    expect(lastOptions().layout.name).toBe("concentric");
    expect(nodeElements(lastOptions())).toHaveLength(60);
  });

  it("shows unlinked notes on request without removing them from the accessible list", async () => {
    const graph = {
      scope: "workspace",
      depth: 0,
      truncated: false,
      total_nodes: 3,
      nodes: [
        { id: "doc-1", title: "Start", kind: "document", degree: 2 },
        { id: "doc-2", title: "Middle", kind: "document", degree: 1 },
        { id: "doc-iso", title: "Isolated note", kind: "document", degree: 0 },
      ],
      edges: [{ source: "doc-1", target: "doc-2", link_type: "wiki" }],
    };
    vi.stubGlobal("fetch", makeFetch(graph));
    const user = userEvent.setup();
    renderGraph();
    fireEvent.change(await screen.findByLabelText("Graph scope"), {
      target: { value: "workspace" },
    });
    expect(await screen.findByRole("link", { name: "Isolated note" })).toBeInTheDocument();
    await waitFor(() => expect(cyMocks.cytoscape).toHaveBeenCalled());
    expect(nodeElements(lastOptions()).some((item) => item.data.id === "doc-iso")).toBe(false);

    const toggle = screen.getByRole("button", { name: "Show unlinked notes" });
    expect(toggle).toHaveAttribute("aria-pressed", "false");
    await user.click(toggle);
    await waitFor(() =>
      expect(
        nodeElements(lastOptions()).some((item) => item.data.id === "doc-iso"),
      ).toBe(true),
    );
    expect(nodeElements(lastOptions())).toHaveLength(3);
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    expect(
      screen.queryByText("1 unlinked note is hidden from the canvas."),
    ).not.toBeInTheDocument();
  });

  it("zooms and fits the canvas with the toolbar controls", async () => {
    vi.stubGlobal("fetch", makeFetch(largeWorkspaceGraph));
    const user = userEvent.setup();
    renderGraph();
    await waitFor(() => expect(cyMocks.cytoscape).toHaveBeenCalled());

    await user.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(cyMocks.instance.zoom).toHaveBeenCalledWith(1.25);
    await user.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(cyMocks.instance.zoom).toHaveBeenCalledWith(0.8);
    await user.click(screen.getByRole("button", { name: "Fit view" }));
    expect(cyMocks.instance.fit).toHaveBeenCalledWith(undefined, 36);
  });

  it("highlights a node and its neighbours on hover and clears on mouse out", async () => {
    vi.stubGlobal("fetch", makeFetch(largeWorkspaceGraph));
    renderGraph();
    await waitFor(() => expect(cyMocks.cytoscape).toHaveBeenCalled());

    const over = cyMocks.instance.on.mock.calls.find(
      (call) => call[0] === "mouseover" && call[1] === "node",
    )?.[2] as (event: unknown) => void;
    const out = cyMocks.instance.on.mock.calls.find(
      (call) => call[0] === "mouseout" && call[1] === "node",
    )?.[2] as (event: unknown) => void;
    expect(over).toBeTypeOf("function");
    expect(out).toBeTypeOf("function");

    const all = { addClass: vi.fn(), removeClass: vi.fn() };
    const neighbourhood = { addClass: vi.fn(), removeClass: vi.fn() };
    const node = {
      data: () => ({ id: "doc-2", kind: "document" }),
      addClass: vi.fn(),
      removeClass: vi.fn(),
      closedNeighborhood: () => neighbourhood,
    };
    cyMocks.instance.elements.mockReturnValue(all);

    over({ target: node });
    expect(all.addClass).toHaveBeenCalledWith("dimmed");
    expect(neighbourhood.removeClass).toHaveBeenCalledWith("dimmed");
    expect(neighbourhood.addClass).toHaveBeenCalledWith("highlighted");
    expect(node.addClass).toHaveBeenCalledWith("hover-label");
    expect(node.addClass).toHaveBeenCalledWith("hovered");

    out({ target: node });
    expect(all.removeClass).toHaveBeenCalledWith("dimmed");
    expect(all.removeClass).toHaveBeenCalledWith("highlighted");
    expect(node.removeClass).toHaveBeenCalledWith("hover-label");
    expect(node.removeClass).toHaveBeenCalledWith("hovered");
  });
});

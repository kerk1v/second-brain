import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TagSuggestions } from "@/components/tag-suggestions";
import { I18nProvider } from "@/lib/i18n";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderSuggestions(
  onAccept = vi.fn(),
  existingTags: string[] = [],
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <TagSuggestions
          workspaceId="ws-1"
          documentId="doc-1"
          existingTags={existingTags}
          onAccept={onAccept}
        />
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { onAccept };
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("TagSuggestions", () => {
  it("loads suggestions on explicit click, accepts and dismisses chips", async () => {
    const fetchMock = vi.fn(async () =>
      json({
        items: [
          { id: "t1", name: "zebra", score: 0.91, source: "centroid" },
          { id: "t2", name: "quantum", score: 0.87, source: "name" },
          { id: "t3", name: "existing", score: 0.9, source: "name" },
        ],
        degraded: false,
        degraded_reason: null,
        model: "intfloat/multilingual-e5-small",
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    const { onAccept } = renderSuggestions(vi.fn(), ["existing"]);

    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Suggest tags" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Help" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Suggest tags" }));
    expect(await screen.findByRole("button", { name: "Add tag zebra" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add tag quantum" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add tag existing" })).not.toBeInTheDocument();
    const [url] = fetchMock.mock.calls[0] as unknown as [string];
    expect(url).toBe(
      "/api/backend/v1/workspaces/ws-1/documents/doc-1/tag-suggestions",
    );

    await user.click(screen.getByRole("button", { name: "Add tag zebra" }));
    await waitFor(() => expect(onAccept).toHaveBeenCalledWith("zebra"));
    expect(screen.queryByRole("button", { name: "Add tag zebra" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Dismiss suggestion quantum" }));
    expect(screen.queryByRole("button", { name: "Add tag quantum" })).not.toBeInTheDocument();
    expect(screen.getByText("No existing tags look related to this note.")).toBeInTheDocument();
  });

  it("shows an unavailable state when local embeddings are degraded", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        json({
          items: [],
          degraded: true,
          degraded_reason: "embedding-unavailable",
          model: "intfloat/multilingual-e5-small",
        }),
      ),
    );
    const user = userEvent.setup();
    renderSuggestions();
    await user.click(screen.getByRole("button", { name: "Suggest tags" }));
    expect(
      await screen.findByText("Tag suggestions are unavailable right now."),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("No existing tags look related to this note."),
    ).not.toBeInTheDocument();
  });

  it("shows an error when the request fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        json(
          {
            type: "urn:secondbrain:problem:internal-error",
            title: "Internal server error",
            status: 500,
            detail: "Could not compute suggestions",
          },
          500,
        ),
      ),
    );
    const user = userEvent.setup();
    renderSuggestions();
    await user.click(screen.getByRole("button", { name: "Suggest tags" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not compute suggestions",
    );
  });
});

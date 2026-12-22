import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdminAuditView } from "@/components/admin-audit-view";
import { I18nProvider } from "@/lib/i18n";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderView(events: unknown[]) {
  const calls: string[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    calls.push(url);
    if (url.includes("/v1/admin/audit") && url.includes("limit=50")) {
      return json({ items: events });
    }
    return json({ detail: "not mocked" }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <AdminAuditView />
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { calls };
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("AdminAuditView", () => {
  it("renders audit events on their own page with a back link", async () => {
    const { calls } = renderView([
      {
        id: "a-1",
        tenant_id: "t-1",
        actor_user_id: "u-1",
        action: "operator.tenant_updated",
        target_type: "tenant",
        target_id: "t-1",
        metadata: {},
        created_at: "2026-12-21T12:00:00Z",
      },
    ]);
    expect(
      screen.getByRole("heading", { name: "Audit log" }),
    ).toBeInTheDocument();
    expect(await screen.findByText("operator.tenant_updated")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to operator console" })).toHaveAttribute(
      "href",
      "/admin",
    );
    expect(calls.some((url) => url.includes("/v1/admin/audit?limit=50"))).toBe(true);
  });

  it("shows an empty state when there are no events", async () => {
    renderView([]);
    expect(await screen.findByText("No audit events yet.")).toBeInTheDocument();
  });
});

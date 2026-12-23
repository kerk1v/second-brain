import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdminWorkspacesView } from "@/components/admin-workspaces-view";
import { I18nProvider } from "@/lib/i18n";
import type { AdminPlan, AdminTenant } from "@/lib/types";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const tenant: AdminTenant = {
  id: "t-1",
  name: "Personal",
  slug: "personal-abcd1234",
  owner_id: "u-1",
  owner_name: "volker",
  owner_email: "volker@kerkhoff.es",
  plan: "free",
  plan_label: "Free",
  subscription_status: "active",
  trial_ends_at: null,
  entitlements: { plan: "free", label: "Free", max_members: 1, max_documents: 500, storage_bytes: 104857600 },
  usage: { members: 1, documents: 12, storage_bytes: 0 },
  created_at: "2026-12-21T10:00:00Z",
  deleted_at: null,
};

const secondTenant: AdminTenant = {
  ...tenant,
  id: "t-2",
  name: "Team Workspace",
  slug: "team-1234abcd",
  owner_id: "u-2",
  owner_name: "User",
  owner_email: "user@example.test",
  plan: "team",
  plan_label: "Team",
  usage: { members: 3, documents: 7, storage_bytes: 2048 },
};

const plans = [
  { id: "free", label: "Free" },
  { id: "team", label: "Team" },
] as AdminPlan[];

function renderView() {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/v1/admin/tenants")) return json({ items: [tenant, secondTenant] });
    if (url.endsWith("/v1/admin/plans")) return json({ items: plans });
    return json({ detail: "not mocked" }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <AdminWorkspacesView />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("AdminWorkspacesView", () => {
  it("lists workspaces with owner name and email, owner plan and usage", async () => {
    renderView();
    expect(await screen.findByText("Team Workspace")).toBeInTheDocument();
    expect(
      screen.getByText(
        "personal-abcd1234 · Owner: volker (volker@kerkhoff.es) · Owner plan: Free · active · 1 members · 12 notes · 0 B",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "team-1234abcd · Owner: User (user@example.test) · Owner plan: Team · active · 3 members · 7 notes · 2 KB",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to operator console" })).toHaveAttribute(
      "href",
      "/admin",
    );
    // Workspace pages do not offer per-workspace plan changes or break-glass.
    expect(screen.queryByLabelText("Plan for Personal")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /break-glass/i })).not.toBeInTheDocument();
  });

  it("filters the workspace list by workspace owner", async () => {
    renderView();
    const user = userEvent.setup();
    await screen.findByText("Team Workspace");
    const select = screen.getByLabelText("Owner");
    expect(Array.from(select.querySelectorAll("option")).map((o) => o.textContent)).toEqual([
      "All owners",
      "User · user@example.test",
      "volker · volker@kerkhoff.es",
    ]);
    await user.selectOptions(select, "u-2");
    expect(screen.getByText("Team Workspace")).toBeInTheDocument();
    expect(screen.queryByText("Personal")).not.toBeInTheDocument();
    await user.selectOptions(select, "");
    expect(screen.getByText("Personal")).toBeInTheDocument();
    expect(screen.getByText("Team Workspace")).toBeInTheDocument();
  });
});

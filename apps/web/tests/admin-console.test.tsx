import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdminConsole } from "@/components/admin-console";
import { I18nProvider } from "@/lib/i18n";
import type { AdminTenant, AdminUser } from "@/lib/types";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const tenant = {
  id: "t-1",
  name: "Personal",
  slug: "personal-abcd1234",
  plan: "free",
  plan_label: "Free",
  subscription_status: "active",
  trial_ends_at: null,
  entitlements: { plan: "free", label: "Free", max_members: 1, max_documents: 500, storage_bytes: 104857600 },
  usage: { members: 1, documents: 12, storage_bytes: 0 },
  created_at: "2026-12-21T10:00:00Z",
  deleted_at: null,
};

const adminUser = {
  id: "u-1",
  email: "volker@kerkhoff.es",
  display_name: "volker",
  is_operator: true,
  email_verified: true,
  workspaces: 1,
  created_at: "2026-12-21T10:00:00Z",
  deleted_at: null,
};

const normalUser = {
  id: "u-2",
  email: "user@example.test",
  display_name: "User",
  is_operator: false,
  email_verified: false,
  workspaces: 1,
  created_at: "2026-12-21T11:00:00Z",
  deleted_at: null,
};

function setup() {
  let tenants: AdminTenant[] = [{ ...tenant }];
  let users: AdminUser[] = [{ ...adminUser }, { ...normalUser }];
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ url, method, body: init?.body as string | undefined });
    if (url.endsWith("/v1/admin/tenants") && method === "GET") return json({ items: tenants });
    if (url.includes("/v1/admin/tenants/") && method === "PATCH") {
      const body = JSON.parse(init?.body as string);
      tenants = tenants.map((t) => (t.id === "t-1" ? { ...t, plan: body.plan } : t));
      return json(tenants[0]);
    }
    if (url.endsWith("/v1/admin/users") && method === "GET") return json({ items: users });
    if (url.includes("/v1/admin/users/") && method === "PATCH") {
      const body = JSON.parse(init?.body as string);
      const id = url.split("/").pop();
      users = users.map((u) => {
        if (u.id !== id) return u;
        return {
          ...u,
          is_operator: body.is_operator ?? u.is_operator,
          deleted_at: body.disabled === undefined ? u.deleted_at : body.disabled ? "2026-12-21T12:00:00Z" : null,
        };
      });
      return json(users.find((u) => u.id === id));
    }
    if (url.includes("/v1/admin/audit") && method === "GET") {
      return json({
        items: [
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
        ],
      });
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
        <AdminConsole />
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { calls };
}

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("AdminConsole", () => {
  it("lists tenants, users and audit events", async () => {
    setup();
    expect(await screen.findByText("volker@kerkhoff.es · operator")).toBeInTheDocument();
    expect(screen.getByText("personal-abcd1234 · active · 1/1 members · 12/500 notes")).toBeInTheDocument();
    expect(screen.getByLabelText("Plan for Personal")).toHaveValue("free");
    expect(screen.getByText("operator.tenant_updated")).toBeInTheDocument();
  });

  it("changes a tenant plan and toggles user flags", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    await screen.findByText("volker@kerkhoff.es · operator");

    await user.selectOptions(screen.getByLabelText("Plan for Personal"), "team");
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PATCH" && c.url.endsWith("/v1/admin/tenants/t-1"))).toBe(true),
    );
    expect(JSON.parse(calls.find((c) => c.method === "PATCH")?.body as string)).toEqual({ plan: "team" });
    expect(await screen.findByText("Workspace updated.")).toBeInTheDocument();

    await user.click(screen.getAllByRole("button", { name: "Disable" })[1]);
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PATCH" && c.url.includes("/v1/admin/users/"))).toBe(true),
    );
    await user.click(screen.getByRole("button", { name: "Make operator" }));
    await waitFor(() =>
      expect(
        calls.filter((c) => c.method === "PATCH" && c.url.includes("/v1/admin/users/")).length,
      ).toBe(2),
    );
    expect(await screen.findByText("User updated.")).toBeInTheDocument();
  });
});

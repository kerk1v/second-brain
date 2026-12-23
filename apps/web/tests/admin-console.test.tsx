import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdminConsole } from "@/components/admin-console";
import { I18nProvider } from "@/lib/i18n";
import type { AdminPlan, AdminTenant, AdminUser, PlanGrant } from "@/lib/types";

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

const adminUser = {
  id: "u-1",
  email: "volker@kerkhoff.es",
  display_name: "volker",
  is_operator: true,
  email_verified: true,
  workspaces: 1,
  owned_workspaces: 2,
  plan: "free",
  plan_label: "Free",
  plan_source: null,
  subscription_status: "active",
  usage: { members: 2, documents: 12, storage_bytes: 1024 },
  entitlements: { max_members: 1, max_documents: 500, storage_bytes: 100 * 1024 * 1024 },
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
  owned_workspaces: 1,
  plan: "free",
  plan_label: "Free",
  plan_source: null,
  subscription_status: "active",
  usage: { members: 1, documents: 3, storage_bytes: 0 },
  entitlements: { max_members: 1, max_documents: 500, storage_bytes: 100 * 1024 * 1024 },
  created_at: "2026-12-21T11:00:00Z",
  deleted_at: null,
};

const basePlans: AdminPlan[] = [
  {
    id: "free",
    access_policy: "public",
    label: "Free",
    description: "Small personal workspace.",
    max_members: 1,
    max_documents: 500,
    storage_bytes: 100 * 1024 * 1024,
    monthly_price_usd: 0,
    yearly_price_usd: 0,
    trial_days: 0,
    is_active: true,
    position: 0,
    assigned_tenants: 1,
    yearly_savings_percent: null,
  },
  {
    id: "pro",
    access_policy: "public",
    label: "Pro",
    description: "For individuals.",
    max_members: 1,
    max_documents: 10000,
    storage_bytes: 5 * 1024 * 1024 * 1024,
    monthly_price_usd: 8,
    yearly_price_usd: 80,
    trial_days: 14,
    is_active: true,
    position: 1,
    assigned_tenants: 0,
    yearly_savings_percent: 16.7,
  },
  {
    id: "team",
    access_policy: "public",
    label: "Team",
    description: "Shared workspace.",
    max_members: 25,
    max_documents: 50000,
    storage_bytes: 50 * 1024 * 1024 * 1024,
    monthly_price_usd: 20,
    yearly_price_usd: 200,
    trial_days: 14,
    is_active: true,
    position: 2,
    assigned_tenants: 0,
    yearly_savings_percent: 16.7,
  },
  {
    id: "socios-aspathi",
    access_policy: "granted",
    label: "Socios ASPATHI",
    description: "Invitation-only plan.",
    max_members: 25,
    max_documents: 50000,
    storage_bytes: 50 * 1024 * 1024 * 1024,
    monthly_price_usd: 0,
    yearly_price_usd: 0,
    trial_days: 0,
    is_active: true,
    position: 3,
    assigned_tenants: 0,
    yearly_savings_percent: null,
  },
];

function setup(extraUsers: AdminUser[] = [], extraTenants: AdminTenant[] = []) {
  let tenants: AdminTenant[] = [{ ...tenant }, ...extraTenants];
  let users: AdminUser[] = [{ ...adminUser }, { ...normalUser }, ...extraUsers];
  let plans: AdminPlan[] = basePlans.map((plan) => ({ ...plan }));
  let grants: PlanGrant[] = [
    {
      id: "g-1",
      plan_id: "socios-aspathi",
      user_id: "u-2",
      email: "user@example.test",
      display_name: "User",
      granted_by: "u-1",
      reason: "Founding member",
      created_at: "2026-12-22T10:00:00Z",
      revoked_at: null,
      expires_at: null,
      active: true,
    },
  ];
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
    if (url.includes("/v1/admin/users") && method === "GET") {
      const parsed = new URL(url, "http://test");
      const search = (parsed.searchParams.get("q") ?? "").toLowerCase();
      const limit = Number(parsed.searchParams.get("limit") ?? "10");
      const offset = Number(parsed.searchParams.get("offset") ?? "0");
      const filtered = users.filter(
        (user) =>
          !search ||
          user.email.toLowerCase().includes(search) ||
          user.display_name.toLowerCase().includes(search),
      );
      return json({
        items: filtered.slice(offset, offset + limit),
        total: filtered.length,
        limit,
        offset,
      });
    }
    if (url.includes("/v1/admin/users/") && method === "PATCH") {
      const body = JSON.parse(init?.body as string);
      const id = url.split("/").pop();
      users = users.map((u) => {
        if (u.id !== id) return u;
        const nextPlan = body.plan ?? u.plan;
        const planDef = plans.find((plan) => plan.id === nextPlan);
        return {
          ...u,
          is_operator: body.is_operator ?? u.is_operator,
          deleted_at: body.disabled === undefined ? u.deleted_at : body.disabled ? "2026-12-21T12:00:00Z" : null,
          plan: nextPlan,
          plan_label: planDef?.label ?? u.plan_label,
          entitlements: planDef
            ? {
                max_members: planDef.max_members,
                max_documents: planDef.max_documents,
                storage_bytes: planDef.storage_bytes,
              }
            : u.entitlements,
        };
      });
      return json(users.find((u) => u.id === id));
    }
    if (url.endsWith("/v1/admin/plans") && method === "GET") return json({ items: plans });
    if (url.endsWith("/v1/admin/plans") && method === "POST") {
      const body = JSON.parse(init?.body as string);
      const created: AdminPlan = {
        id: body.id,
        access_policy: body.access_policy ?? "public",
        label: body.label,
        description: body.description ?? "",
        max_members: body.max_members,
        max_documents: body.max_documents,
        storage_bytes: body.storage_bytes,
        monthly_price_usd: body.monthly_price_usd,
        yearly_price_usd: body.yearly_price_usd,
        trial_days: body.trial_days ?? 0,
        is_active: true,
        position: plans.length,
        assigned_tenants: 0,
        yearly_savings_percent: null,
      };
      plans = [...plans, created];
      return json(created, 201);
    }
    if (url.includes("/v1/admin/plans/") && method === "PATCH") {
      const body = JSON.parse(init?.body as string);
      const id = url.split("/").pop();
      plans = plans.map((plan) => (plan.id === id ? { ...plan, ...body } : plan));
      return json(plans.find((plan) => plan.id === id));
    }
    if (url.endsWith("/v1/admin/plans/socios-aspathi/grants") && method === "GET") {
      return json({ items: grants });
    }
    if (url.endsWith("/v1/admin/plans/socios-aspathi/grants") && method === "POST") {
      const body = JSON.parse(init?.body as string);
      const created: PlanGrant = {
        id: `g-${grants.length + 1}`,
        plan_id: "socios-aspathi",
        user_id: "u-new",
        email: body.email,
        display_name: "New user",
        granted_by: "u-1",
        reason: body.reason,
        created_at: "2026-12-22T11:00:00Z",
        revoked_at: null,
        expires_at: body.expires_at ?? null,
        active: true,
      };
      grants = [...grants, created];
      return json(created, 201);
    }
    if (url.includes("/v1/admin/plans/socios-aspathi/grants/") && method === "DELETE") {
      const id = url.split("/").pop();
      grants = grants.map((grant) =>
        grant.id === id
          ? { ...grant, active: false, revoked_at: "2026-12-22T12:00:00Z" }
          : grant,
      );
      return new Response(null, { status: 204 });
    }
    if (url.includes("/v1/admin/plans/") && method === "DELETE") {
      const id = url.split("/").pop();
      if (plans.find((plan) => plan.id === id)?.assigned_tenants) {
        return json(
          {
            type: "urn:secondbrain:problem:plan-in-use",
            title: "Plan in use",
            status: 409,
            detail: "Move workspaces to another plan before deleting this plan",
          },
          409,
        );
      }
      plans = plans.filter((plan) => plan.id !== id);
      return new Response(null, { status: 204 });
    }
    if (url.endsWith("/v1/admin/break-glass") && method === "GET") {
      return json({ items: [] });
    }
    if (url.endsWith("/v1/admin/break-glass") && method === "POST") {
      const body = JSON.parse(init?.body as string);
      return json(
        {
          id: "bg-1",
          user_id: body.user_id,
          user_email: "user@example.test",
          user_name: "User",
          operator_email: "volker@kerkhoff.es",
          reason: body.reason,
          created_at: new Date().toISOString(),
          expires_at: new Date(Date.now() + 3600000).toISOString(),
          revoked_at: null,
          last_used_at: null,
          active: true,
        },
        201,
      );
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
  it("lists users and links to workspaces and the separate audit page", async () => {
    setup();
    expect(await screen.findByText("volker@kerkhoff.es · operator")).toBeInTheDocument();
    expect(screen.getByLabelText("Plan for volker@kerkhoff.es")).toHaveValue("free");
    expect(
      screen.getByText(
        "volker · Owns 2 workspaces · 2/1 members · 12/500 notes · 1 KB/100.0 MB",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Workspaces" })).toHaveAttribute(
      "href",
      "/admin/workspaces",
    );
    expect(screen.getByRole("link", { name: "Audit log" })).toHaveAttribute(
      "href",
      "/admin/audit",
    );
    // The workspace list lives on its own page.
    expect(screen.queryByText("personal-abcd1234")).not.toBeInTheDocument();
    expect(screen.queryByText("operator.tenant_updated")).not.toBeInTheDocument();
    expect(await screen.findByText("Plans, limits and pricing")).toBeInTheDocument();
    expect(screen.getByText("Monthly $8.00 · Yearly $80.00")).toBeInTheDocument();
    expect(screen.getAllByText("16.7% cheaper yearly").length).toBeGreaterThan(0);
  });

  it("grants break-glass access from a user row", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    await screen.findByText("volker@kerkhoff.es · operator");
    const button = screen.getByRole("button", {
      name: "Break-glass access: user@example.test",
    });
    await user.click(button);
    await user.type(
      screen.getByPlaceholderText(
        "Support ticket number or abuse report and why the content is needed",
      ),
      "Abuse report 42 needs review",
    );
    await user.click(screen.getByRole("button", { name: "Grant access" }));
    await waitFor(() =>
      expect(
        calls.some(
          (c) => c.method === "POST" && c.url.endsWith("/v1/admin/break-glass"),
        ),
      ).toBe(true),
    );
    const post = calls.find(
      (c) => c.method === "POST" && c.url.endsWith("/v1/admin/break-glass"),
    );
    expect(JSON.parse(post?.body as string)).toMatchObject({
      user_id: "u-2",
      reason: "Abuse report 42 needs review",
    });
    expect(screen.queryByRole("button", { name: "Break-glass access: Personal" })).not.toBeInTheDocument();
  });

  it("shows ten users per page in a scrollable, searchable list", async () => {
    const extras: AdminUser[] = Array.from({ length: 11 }, (_, index) => ({
      ...normalUser,
      id: `u-extra-${index + 1}`,
      email: index === 4 ? "special@example.test" : `member${index + 1}@example.test`,
      display_name: index === 4 ? "Special Person" : `Member ${index + 1}`,
      is_operator: false,
    }));
    const { calls } = setup(extras);
    const user = userEvent.setup();
    await screen.findByText("volker@kerkhoff.es · operator");
    const list = await screen.findByRole("list", { name: "Users" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(10);
    expect(list).toHaveClass("overflow-y-auto");
    expect(list).toHaveClass("max-h-[26rem]");
    expect(list).toHaveAttribute("tabindex", "0");
    expect(screen.getByText("1–10 of 13")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() =>
      expect(
        calls.some(
          (c) => c.method === "GET" && c.url.includes("/v1/admin/users?") && c.url.includes("offset=10"),
        ),
      ).toBe(true),
    );
    expect(await screen.findByText("11–13 of 13")).toBeInTheDocument();
    await waitFor(() =>
      expect(within(list).getAllByRole("listitem")).toHaveLength(3),
    );
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();

    await user.type(screen.getByLabelText("Search users"), "special");
    await waitFor(() =>
      expect(
        calls.some(
          (c) => c.method === "GET" && c.url.includes("/v1/admin/users?") && c.url.includes("q=special"),
        ),
      ).toBe(true),
    );
    await waitFor(() =>
      expect(within(list).getAllByRole("listitem")).toHaveLength(1),
    );
    expect(within(list).getByText("special@example.test")).toBeInTheDocument();
    expect(screen.getByText("1–1 of 1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });

  it("changes a user plan and toggles user flags", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    await screen.findByText("volker@kerkhoff.es · operator");

    await user.selectOptions(screen.getByLabelText("Plan for volker@kerkhoff.es"), "team");
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PATCH" && c.url.endsWith("/v1/admin/users/u-1"))).toBe(true),
    );
    expect(
      JSON.parse(calls.find((c) => c.method === "PATCH")?.body as string),
    ).toEqual({ plan: "team" });
    expect(
      await screen.findByText(
        "User plan updated. It applies to all workspaces owned by this user.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.queryByLabelText("Plan for Personal"),
    ).not.toBeInTheDocument();

    await user.click(screen.getAllByRole("button", { name: "Disable" })[1]);
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PATCH" && c.url.includes("/v1/admin/users/"))).toBe(true),
    );
    await user.click(screen.getByRole("button", { name: "Make operator" }));
    await waitFor(() =>
      expect(
        calls.filter((c) => c.method === "PATCH" && c.url.includes("/v1/admin/users/")).length,
      ).toBe(3),
    );
    expect(await screen.findByText("User updated.")).toBeInTheDocument();
  });

  it("edits plan limits and monthly/yearly prices and saves", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    const editor = await screen.findByTestId("admin-plan-pro");
    const monthly = within(editor).getByLabelText("Monthly price (USD)");
    const yearly = within(editor).getByLabelText("Yearly price (USD)");
    expect(monthly).toHaveValue(8);
    expect(yearly).toHaveValue(80);
    await user.clear(monthly);
    await user.type(monthly, "9.5");
    await user.clear(yearly);
    await user.type(yearly, "90");
    await user.clear(within(editor).getByLabelText("Max notes"));
    await user.type(within(editor).getByLabelText("Max notes"), "2000");
    await user.clear(within(editor).getByLabelText("Storage (MB)"));
    await user.type(within(editor).getByLabelText("Storage (MB)"), "256");
    await user.click(within(editor).getByRole("button", { name: "Save plan Pro" }));
    await waitFor(() =>
      expect(
        calls.some(
          (c) => c.method === "PATCH" && c.url.endsWith("/v1/admin/plans/pro"),
        ),
      ).toBe(true),
    );
    const patch = calls.find((c) => c.method === "PATCH" && c.url.endsWith("/v1/admin/plans/pro"));
    expect(JSON.parse(patch?.body as string)).toMatchObject({
      monthly_price_usd: 9.5,
      yearly_price_usd: 90,
      max_documents: 2000,
      storage_bytes: 256 * 1024 * 1024,
      label: "Pro",
    });
    expect(await screen.findByText("Plan “Pro” saved.")).toBeInTheDocument();
  });

  it("creates a new plan and deletes an unused plan", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    await screen.findByText("Monthly $8.00 · Yearly $80.00");
    await user.type(screen.getByLabelText("Plan id"), "starter");
    await user.type(screen.getByLabelText("New plan Name"), "Starter");
    const form = screen.getByRole("button", { name: "Create plan" }).closest("form") as HTMLElement;
    await user.clear(within(form).getByLabelText("Max members"));
    await user.type(within(form).getByLabelText("Max members"), "3");
    await user.clear(within(form).getByLabelText("Monthly price (USD)"));
    await user.type(within(form).getByLabelText("Monthly price (USD)"), "5");
    await user.clear(within(form).getByLabelText("Yearly price (USD)"));
    await user.type(within(form).getByLabelText("Yearly price (USD)"), "48");
    await user.click(screen.getByRole("button", { name: "Create plan" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/v1/admin/plans"))).toBe(true),
    );
    const post = calls.find((c) => c.method === "POST" && c.url.endsWith("/v1/admin/plans"));
    expect(JSON.parse(post?.body as string)).toMatchObject({
      id: "starter",
      label: "Starter",
      max_members: 3,
      monthly_price_usd: 5,
      yearly_price_usd: 48,
    });
    expect(await screen.findByText("Plan “Starter” created.")).toBeInTheDocument();
    expect(await screen.findByTestId("admin-plan-starter")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Delete plan Team" }));
    await waitFor(() =>
      expect(
        calls.some((c) => c.method === "DELETE" && c.url.endsWith("/v1/admin/plans/team")),
      ).toBe(true),
    );
    expect(await screen.findByText("Plan “Team” deleted.")).toBeInTheDocument();
    // The plan that has workspaces assigned cannot be deleted.
    expect(screen.getByRole("button", { name: "Delete plan Free" })).toBeDisabled();
  });

  it("uses catalog plans for the user plan selector", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    await screen.findByText("Monthly $8.00 · Yearly $80.00");
    const select = screen.getByLabelText("Plan for volker@kerkhoff.es");
    expect(Array.from(select.querySelectorAll("option")).map((o) => o.textContent)).toEqual([
      "Free",
      "Pro",
      "Team",
      "Socios ASPATHI (Invitation only)",
    ]);
    await user.selectOptions(select, "pro");
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PATCH" && c.url.endsWith("/v1/admin/users/u-1"))).toBe(true),
    );
    expect(JSON.parse(calls.find((c) => c.method === "PATCH")?.body as string)).toEqual({
      plan: "pro",
    });
  });

  it("edits a plan access policy and shows the policy badge", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    const editor = await screen.findByTestId("admin-plan-pro");
    expect(within(editor).getByTestId("admin-plan-policy-pro")).toHaveTextContent("Public");
    await user.selectOptions(within(editor).getByLabelText("Access policy pro"), "admin_only");
    await user.click(within(editor).getByRole("button", { name: "Save plan Pro" }));
    await waitFor(() =>
      expect(
        calls.some((c) => c.method === "PATCH" && c.url.endsWith("/v1/admin/plans/pro")),
      ).toBe(true),
    );
    const patch = calls.find(
      (c) => c.method === "PATCH" && c.url.endsWith("/v1/admin/plans/pro"),
    );
    expect(JSON.parse(patch?.body as string)).toMatchObject({
      access_policy: "admin_only",
      label: "Pro",
    });
    await waitFor(() =>
      expect(within(editor).getByTestId("admin-plan-policy-pro")).toHaveTextContent(
        "Admin only",
      ),
    );
  });

  it("lists, designates and revokes users for an invitation-only plan", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    const editor = await screen.findByTestId("admin-plan-socios-aspathi");
    expect(within(editor).getByTestId("admin-plan-policy-socios-aspathi")).toHaveTextContent(
      "Invitation only",
    );
    expect(await within(editor).findByText("user@example.test")).toBeInTheDocument();
    expect(within(editor).getByText("Founding member")).toBeInTheDocument();

    await user.type(within(editor).getByLabelText("User designations User email"), "new@example.test");
    await user.type(within(editor).getByLabelText("User designations Reason"), "Board member");
    await user.click(within(editor).getByRole("button", { name: "Designate user" }));
    await waitFor(() =>
      expect(
        calls.some(
          (c) =>
            c.method === "POST" &&
            c.url.endsWith("/v1/admin/plans/socios-aspathi/grants"),
        ),
      ).toBe(true),
    );
    const post = calls.find(
      (c) =>
        c.method === "POST" && c.url.endsWith("/v1/admin/plans/socios-aspathi/grants"),
    );
    expect(JSON.parse(post?.body as string)).toEqual({
      email: "new@example.test",
      reason: "Board member",
      expires_at: null,
    });
    expect(await screen.findByText("User designated for Socios ASPATHI.")).toBeInTheDocument();
    expect(await within(editor).findByText("new@example.test")).toBeInTheDocument();

    await user.click(
      within(editor).getByRole("button", { name: "Revoke grant for user@example.test" }),
    );
    await waitFor(() =>
      expect(
        calls.some(
          (c) =>
            c.method === "DELETE" &&
            c.url.endsWith("/v1/admin/plans/socios-aspathi/grants/g-1"),
        ),
      ).toBe(true),
    );
    expect(await screen.findByText("Grant revoked.")).toBeInTheDocument();
    await waitFor(() =>
      expect(
        within(editor).queryByRole("button", { name: "Revoke grant for user@example.test" }),
      ).not.toBeInTheDocument(),
    );
  });

});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MembersPanel } from "@/components/members-panel";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function billingStatus(canAddMembers: boolean) {
  return {
    plan: "team",
    plan_label: "Team",
    access_policy: "public",
    plan_source: "operator",
    owner_id: "u-1",
    owner_name: "Owner",
    owner_email: "owner@example.test",
    owned_workspaces: 1,
    usage: {
      members: canAddMembers ? 2 : 25,
      pending_invitations: 1,
      documents: 3,
      storage_bytes: 1024,
    },
    subscription_status: "active",
    billing_interval: null,
    trial_ends_at: null,
    current_period_end: null,
    trial_used: false,
    has_stripe_customer: false,
    has_stripe_subscription: false,
    billing_configured: false,
    monthly_price_usd: 0,
    yearly_price_usd: 0,
    max_members: 25,
    max_documents: 50_000,
    storage_bytes: 50 * 1024 * 1024 * 1024,
    can_manage: true,
    can_add_members: canAddMembers,
  };
}

function setup(role: Workspace["role"] = "owner", canAddMembers = true) {
  let members = [
    {
      user_id: "u-1",
      email: "owner@example.test",
      display_name: "Owner",
      role: "owner",
      status: "active",
      created_at: "2026-12-21T10:00:00Z",
    },
    {
      user_id: "u-2",
      email: "member@example.test",
      display_name: "Member",
      role: "member",
      status: "active",
      created_at: "2026-12-21T11:00:00Z",
    },
  ];
  let invitations = [
    {
      id: "inv-1",
      email: "pending@example.test",
      role: "viewer",
      status: "pending",
      expires_at: "2026-12-28T10:00:00Z",
      created_at: "2026-12-21T12:00:00Z",
    },
  ];
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ url, method, body: init?.body as string | undefined });
    if (url.endsWith("/ws-1/billing") && method === "GET") {
      return json(billingStatus(canAddMembers));
    }
    if (url.endsWith("/members") && method === "GET") return json(members);
    if (url.endsWith("/invitations") && method === "GET") return json({ items: invitations });
    if (url.endsWith("/invitations") && method === "POST") {
      const body = JSON.parse(init?.body as string);
      invitations = [
        ...invitations,
        { id: "inv-2", email: body.email, role: body.role, status: "pending", expires_at: "2026-12-28T10:00:00Z", created_at: "2026-12-21T13:00:00Z" },
      ];
      return json(invitations[1], 201);
    }
    if (url.endsWith("/members/u-2") && method === "PATCH") {
      const body = JSON.parse(init?.body as string);
      members = members.map((m) => (m.user_id === "u-2" ? { ...m, role: body.role } : m));
      return json(members[1]);
    }
    if (url.endsWith("/members/u-2") && method === "DELETE") {
      members = members.filter((m) => m.user_id !== "u-2");
      return new Response(null, { status: 204 });
    }
    if (url.endsWith("/invitations/inv-1") && method === "DELETE") {
      invitations = invitations.filter((i) => i.id !== "inv-1");
      return new Response(null, { status: 204 });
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
        <MembersPanel userId="u-1" workspace={{ ...workspace, role }} />
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { calls, fetchMock };
}

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("MembersPanel", () => {
  it("lists members and pending invitations for an owner", async () => {
    setup();
    expect(await screen.findByText("member@example.test")).toBeInTheDocument();
    expect(screen.getByText("pending@example.test")).toBeInTheDocument();
    expect(screen.getByLabelText("Role for Member")).toHaveValue("member");
    expect(screen.getByRole("button", { name: "Send invitation" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Remove Owner" })).not.toBeInTheDocument();
  });

  it("invites, changes a role, removes a member and revokes an invitation", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    await screen.findByText("member@example.test");

    await user.type(screen.getByLabelText("Invite by email"), "new@example.test");
    await user.selectOptions(screen.getByLabelText("Role"), "admin");
    await user.click(screen.getByRole("button", { name: "Send invitation" }));
    expect(await screen.findByText("Invitation sent to new@example.test.")).toBeInTheDocument();
    const invite = calls.find((c) => c.method === "POST" && c.url.endsWith("/invitations"));
    expect(JSON.parse(invite?.body as string)).toEqual({ email: "new@example.test", role: "admin" });

    await user.selectOptions(screen.getByLabelText("Role for Member"), "admin");
    await waitFor(() =>
      expect(
        calls.some((c) => c.method === "PATCH" && c.url.endsWith("/members/u-2")),
      ).toBe(true),
    );
    expect(JSON.parse(calls.find((c) => c.method === "PATCH")?.body as string)).toEqual({
      role: "admin",
    });
    expect(await screen.findByText("Member updated.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Remove Member" }));
    await waitFor(() =>
      expect(
        calls.some((c) => c.method === "DELETE" && c.url.endsWith("/members/u-2")),
      ).toBe(true),
    );
    expect(await screen.findByText("Member removed.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Revoke invitation for pending@example.test" }));
    await waitFor(() =>
      expect(
        calls.some((c) => c.method === "DELETE" && c.url.endsWith("/invitations/inv-1")),
      ).toBe(true),
    );
    expect(await screen.findByText("Invitation revoked.")).toBeInTheDocument();
  });

  it("hides the invite option when the plan member limit is reached", async () => {
    const { calls } = setup("owner", false);
    await screen.findByText("member@example.test");
    expect(await screen.findByText(/Member limit reached for your plan/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Invite by email")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Send invitation" })).not.toBeInTheDocument();
    expect(
      calls.some((c) => c.method === "POST" && c.url.endsWith("/invitations")),
    ).toBe(false);
    // Existing pending invitations stay visible so they can be revoked.
    expect(screen.getByText("pending@example.test")).toBeInTheDocument();
  });

  it("shows a plan-limit error from the API", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = (init?.method ?? "GET").toUpperCase();
        if (url.endsWith("/ws-1/billing") && method === "GET") {
          return json(billingStatus(true));
        }
        if (url.endsWith("/members") && method === "GET") {
          return json([
            { user_id: "u-1", email: "owner@example.test", display_name: "Owner", role: "owner", status: "active", created_at: "2026-12-21T10:00:00Z" },
          ]);
        }
        if (url.endsWith("/invitations") && method === "GET") return json({ items: [] });
        if (url.endsWith("/invitations") && method === "POST") {
          return json(
            {
              type: "urn:secondbrain:problem:plan-limit-reached",
              title: "Plan limit reached",
              status: 403,
              detail: "This workspace has reached its member limit for the current plan",
            },
            403,
          );
        }
        return json({ detail: "not mocked" }, 404);
      }),
    );
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={client}>
        <I18nProvider initialLocale="en">
          <MembersPanel userId="u-1" workspace={workspace} />
        </I18nProvider>
      </QueryClientProvider>,
    );
    await screen.findByText("owner@example.test");
    await user.type(screen.getByLabelText("Invite by email"), "x@example.test");
    await user.click(screen.getByRole("button", { name: "Send invitation" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("member limit");
  });

  it("hides management controls from plain members", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        json([
          { user_id: "u-1", email: "owner@example.test", display_name: "Owner", role: "owner", status: "active", created_at: "2026-12-21T10:00:00Z" },
        ]),
      ),
    );
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <I18nProvider initialLocale="en">
          <MembersPanel userId="u-9" workspace={{ ...workspace, role: "member" }} />
        </I18nProvider>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("owner@example.test")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Send invitation" })).not.toBeInTheDocument();
  });
});

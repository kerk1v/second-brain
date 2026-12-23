import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BillingPanel } from "@/components/billing-panel";
import { I18nProvider } from "@/lib/i18n";
import type { BillingStatus, PublicPlan, Workspace } from "@/lib/types";

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const baseStatus: BillingStatus = {
  plan: "free",
  plan_label: "Free",
  access_policy: "public",
  plan_source: null,
  owner_id: "u-1",
  owner_name: "volker",
  owner_email: "volker@kerkhoff.es",
  owned_workspaces: 2,
  usage: {
    members: 1,
    pending_invitations: 0,
    documents: 12,
    storage_bytes: 1024 * 1024,
  },
  subscription_status: "active",
  billing_interval: null,
  trial_ends_at: null,
  current_period_end: null,
  trial_used: false,
  has_stripe_customer: false,
  has_stripe_subscription: false,
  billing_configured: true,
  monthly_price_usd: 0,
  yearly_price_usd: 0,
  max_members: 1,
  max_documents: 500,
  storage_bytes: 100 * 1024 * 1024,
  can_manage: true,
  can_add_members: false,
};

const plans: PublicPlan[] = [
  {
    id: "free",
    access_policy: "public",
    eligible: true,
    label: "Free",
    description: "Small personal workspace.",
    max_members: 1,
    max_documents: 500,
    storage_bytes: 100 * 1024 * 1024,
    monthly_price_usd: 0,
    yearly_price_usd: 0,
    trial_days: 0,
    yearly_savings_percent: null,
  },
  {
    id: "pro",
    access_policy: "public",
    eligible: true,
    label: "Pro",
    description: "For individuals.",
    max_members: 1,
    max_documents: 10000,
    storage_bytes: 5 * 1024 * 1024 * 1024,
    monthly_price_usd: 8,
    yearly_price_usd: 80,
    trial_days: 14,
    yearly_savings_percent: 16.7,
  },
  {
    id: "team",
    access_policy: "public",
    eligible: true,
    label: "Team",
    description: "Shared workspace.",
    max_members: 25,
    max_documents: 50000,
    storage_bytes: 50 * 1024 * 1024 * 1024,
    monthly_price_usd: 20,
    yearly_price_usd: 200,
    trial_days: 14,
    yearly_savings_percent: 16.7,
  },
];

function setup(
  statusOverrides: Partial<BillingStatus> = {},
  checkoutError = false,
  extraPlans: PublicPlan[] = [],
) {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const status = { ...baseStatus, ...statusOverrides };
  const allPlans = [...plans, ...extraPlans];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ url, method, body: init?.body as string | undefined });
    if (url.endsWith("/v1/billing/plans")) return json({ currency: "USD", items: allPlans });
    if (url.endsWith("/ws-1/billing") && method === "GET") return json(status);
    if (url.endsWith("/ws-1/billing/checkout") && method === "POST") {
      if (checkoutError) {
        return json(
          {
            type: "urn:secondbrain:problem:billing-not-configured",
            title: "Billing not configured",
            status: 503,
            detail: "Subscription billing is not configured on this deployment",
          },
          503,
        );
      }
      return json({ url: "https://checkout.stripe.test/c/pay/cs_1" });
    }
    if (url.endsWith("/ws-1/billing/activate") && method === "POST") {
      const body = JSON.parse(init?.body as string);
      return json({ plan: body.plan, status: "active" });
    }
    if (url.endsWith("/ws-1/billing/portal") && method === "POST") {
      return json({ url: "https://billing.stripe.test/p/session/bps_1" });
    }
    return json({ detail: `not mocked ${method} ${url}` }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  const onNavigate = vi.fn();
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <BillingPanel userId="u-1" workspace={workspace} onNavigate={onNavigate} />
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { calls, onNavigate };
}

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
  window.history.replaceState({}, "", "/");
});

describe("BillingPanel", () => {
  it("shows the current plan, prices and starts monthly or yearly checkout", async () => {
    const { calls, onNavigate } = setup();
    const user = userEvent.setup();
    expect(await screen.findByText("Account plan: Free")).toBeInTheDocument();
    expect(screen.getByText("Status: active · Billing: none")).toBeInTheDocument();
    expect(
      screen.getByText("Account limits across owned workspaces: 1 members · 500 notes · 100 MB"),
    ).toBeInTheDocument();
    expect(screen.getByTestId("billing-owner")).toHaveTextContent(
      "Plan owner: volker · volker@kerkhoff.es",
    );
    expect(screen.getByTestId("billing-scope")).toHaveTextContent(
      "Applies to all 2 workspaces owned by this user.",
    );
    expect(screen.getByTestId("billing-usage")).toHaveTextContent(
      "Used across owned workspaces: 1 members · 12 notes · 1 MB",
    );
    expect(await screen.findByTestId("billing-plan-pro")).toBeInTheDocument();
    expect(screen.getAllByText("Save 16.7% yearly")).toHaveLength(2);
    expect(screen.getAllByText(/14-day trial/).length).toBeGreaterThan(0);

    await user.click(screen.getByRole("button", { name: "Choose Pro monthly" }));
    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith("https://checkout.stripe.test/c/pay/cs_1"));
    const monthly = calls.find((c) => c.url.endsWith("/billing/checkout"));
    expect(JSON.parse(monthly?.body as string)).toEqual({ plan: "pro", interval: "month" });

    await user.click(screen.getByRole("button", { name: "Choose Team yearly" }));
    await waitFor(() =>
      expect(
        calls.filter((c) => c.url.endsWith("/billing/checkout")).length,
      ).toBe(2),
    );
    const yearly = calls.filter((c) => c.url.endsWith("/billing/checkout"))[1];
    expect(JSON.parse(yearly.body as string)).toEqual({ plan: "team", interval: "year" });
  });

  it("opens the billing portal for a workspace with a Stripe customer", async () => {
    const { calls, onNavigate } = setup({
      plan: "pro",
      plan_label: "Pro",
      billing_interval: "month",
      has_stripe_customer: true,
      has_stripe_subscription: true,
      monthly_price_usd: 8,
      yearly_price_usd: 80,
    });
    const user = userEvent.setup();
    expect(await screen.findByText("Account plan: Pro")).toBeInTheDocument();
    expect(screen.getByText("Status: active · Billing: monthly · $8.00/month or $80.00/year")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Manage subscription" }));
    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith("https://billing.stripe.test/p/session/bps_1"));
    expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/billing/portal"))).toBe(true);
  });

  it("disables plan actions for members and when billing is not configured", async () => {
    const { onNavigate } = setup({ can_manage: false });
    expect(await screen.findByText("Account plan: Free")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Choose Pro monthly" })).toBeDisabled();
    expect(screen.getByText("Only the workspace owner can change the plan.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Manage subscription" })).not.toBeInTheDocument();
    expect(onNavigate).not.toHaveBeenCalled();
  });

  it("explains when Stripe is not configured and surfaces checkout errors", async () => {
    const first = setup({ billing_configured: false });
    expect(await screen.findByText("Payments are not configured on this deployment yet.")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Choose Pro monthly" })).toBeDisabled();
    first.onNavigate.mockReset();

    // A fresh render with configured billing but a failing checkout call.
    document.body.innerHTML = "";
    const second = setup({}, true);
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "Choose Pro monthly" });
    await user.click(screen.getByRole("button", { name: "Choose Pro monthly" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not configured");
    expect(second.onNavigate).not.toHaveBeenCalled();
  });

  it("shows the return notice after checkout redirects", async () => {
    window.history.replaceState({}, "", "/app/ws-1/settings?billing=success");
    setup();
    expect(
      await screen.findByText(/your subscription is being activated/),
    ).toBeInTheDocument();
  });

  it("shows an invitation-only plan to an eligible user and activates it without Stripe", async () => {
    const socios: PublicPlan = {
      id: "socios-aspathi",
      access_policy: "granted",
      eligible: true,
      label: "Socios ASPATHI",
      description: "Invitation-only plan.",
      max_members: 25,
      max_documents: 50000,
      storage_bytes: 50 * 1024 * 1024 * 1024,
      monthly_price_usd: 0,
      yearly_price_usd: 0,
      trial_days: 0,
      yearly_savings_percent: null,
    };
    const { calls } = setup({ billing_configured: false }, false, [socios]);
    const user = userEvent.setup();
    expect(await screen.findByTestId("billing-plan-socios-aspathi")).toBeInTheDocument();
    expect(screen.getByText("Invitation only")).toBeInTheDocument();
    expect(screen.getByText("Socios ASPATHI")).toBeInTheDocument();
    const activate = screen.getByRole("button", { name: "Activate Socios ASPATHI" });
    expect(activate).toBeEnabled();
    await user.click(activate);
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/billing/activate"))).toBe(true));
    const activation = calls.find((c) => c.url.endsWith("/billing/activate"));
    expect(JSON.parse(activation?.body as string)).toEqual({ plan: "socios-aspathi" });
    expect(await screen.findByText("Plan activated.")).toBeInTheDocument();
  });

  it("hides admin-only plans and invitation-only plans the user is not eligible for", async () => {
    const adminOnly: PublicPlan = {
      id: "partner-promo",
      access_policy: "admin_only",
      eligible: false,
      label: "Partner promo",
      description: "Assigned by an operator.",
      max_members: 2,
      max_documents: 1000,
      storage_bytes: 100 * 1024 * 1024,
      monthly_price_usd: 0,
      yearly_price_usd: 0,
      trial_days: 0,
      yearly_savings_percent: null,
    };
    const notGranted: PublicPlan = {
      ...adminOnly,
      id: "socios-aspathi",
      access_policy: "granted",
      label: "Socios ASPATHI",
    };
    setup({}, false, [adminOnly, notGranted]);
    expect(await screen.findByTestId("billing-plan-pro")).toBeInTheDocument();
    expect(screen.queryByTestId("billing-plan-partner-promo")).not.toBeInTheDocument();
    expect(screen.queryByTestId("billing-plan-socios-aspathi")).not.toBeInTheDocument();
  });

  it("shows the invitation-only badge on the current granted plan", async () => {
    setup({
      plan: "socios-aspathi",
      plan_label: "Socios ASPATHI",
      access_policy: "granted",
      plan_source: "self_service",
    });
    expect(await screen.findByText("Account plan: Socios ASPATHI")).toBeInTheDocument();
    expect(screen.getAllByText("Invitation only").length).toBeGreaterThan(0);
  });
});

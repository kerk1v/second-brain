import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdminSupportView } from "@/components/admin-support-view";
import { I18nProvider } from "@/lib/i18n";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function setup() {
  let status = "open";
  const messages = [
    {
      id: "m-1",
      author_role: "user",
      author_user_id: "u-1",
      author_name: "Sofia",
      body: "Upload fails on mobile.",
      created_at: "2026-12-21T10:00:00Z",
    },
  ];
  const ticket = () => ({
    id: "t-1",
    subject: "Cannot attach images",
    status,
    created_at: "2026-12-21T10:00:00Z",
    updated_at: "2026-12-21T10:00:00Z",
    message_count: messages.length,
    user_email: "sofia@example.test",
    tenant_id: "ws-9",
    tenant_name: "Personal",
  });
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ url, method, body: init?.body as string | undefined });
    if (url.endsWith("/v1/admin/support/tickets?status=all")) {
      return json({ items: [ticket()] });
    }
    if (url.endsWith("/v1/admin/support/tickets?status=closed")) {
      return json({ items: status === "closed" ? [ticket()] : [] });
    }
    if (url.endsWith("/v1/admin/support/tickets/t-1") && method === "GET") {
      return json({ ticket: ticket(), messages });
    }
    if (url.endsWith("/v1/admin/support/tickets/t-1/replies") && method === "POST") {
      const body = JSON.parse(init?.body as string);
      messages.push({
        id: "m-2",
        author_role: "support",
        author_user_id: "op-1",
        author_name: "volker",
        body: body.body,
        created_at: "2026-12-21T11:00:00Z",
      } as never);
      status = "answered";
      return json({ ticket: ticket(), messages });
    }
    if (url.endsWith("/v1/admin/support/tickets/t-1/close") && method === "POST") {
      status = "closed";
      return json({ ticket: ticket(), messages });
    }
    return json({ detail: `not mocked ${method} ${url}` }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <AdminSupportView />
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { calls };
}

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("AdminSupportView", () => {
  it("lists tickets with sender and workspace, replies and closes", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    const row = await screen.findByRole("button", { name: /Cannot attach images/ });
    expect(row).toHaveTextContent("sofia@example.test · Personal · Open");
    await user.click(row);
    expect(await screen.findByText("Upload fails on mobile.")).toBeInTheDocument();
    expect(screen.getByText(/From: sofia@example\.test · Workspace: Personal/)).toBeInTheDocument();

    await user.type(screen.getByLabelText("Reply as support"), "Can you send the device model?");
    await user.click(screen.getByRole("button", { name: "Send reply" }));
    expect(await screen.findByText("Reply sent.")).toBeInTheDocument();
    expect(await screen.findByText("Can you send the device model?")).toBeInTheDocument();
    expect(screen.getByText(/Support · volker/)).toBeInTheDocument();
    const post = calls.find((c) => c.url.endsWith("/t-1/replies"));
    expect(JSON.parse(post?.body as string)).toEqual({ body: "Can you send the device model?" });

    await user.click(screen.getByRole("button", { name: "Close conversation" }));
    expect(await screen.findByText("Conversation closed.")).toBeInTheDocument();
    expect(await screen.findByText(/This conversation is closed/)).toBeInTheDocument();
  });

  it("filters by status", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    await screen.findByRole("button", { name: /Cannot attach images/ });
    await user.selectOptions(screen.getByLabelText("Status"), "closed");
    await waitFor(() =>
      expect(calls.some((c) => c.url.endsWith("/tickets?status=closed"))).toBe(true),
    );
    expect(await screen.findByText("No support messages.")).toBeInTheDocument();
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BreakGlassForm, BreakGlassGrants } from "@/components/break-glass-admin";
import { BreakGlassView } from "@/components/break-glass-view";
import { I18nProvider } from "@/lib/i18n";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function wrap(node: React.ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">{node}</I18nProvider>
    </QueryClientProvider>,
  );
}

const future = new Date(Date.now() + 30 * 60 * 1000).toISOString();
const past = new Date(Date.now() - 10 * 60 * 1000).toISOString();

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("break-glass admin controls", () => {
  it("grants access with a reason and duration", async () => {
    const calls: Array<{ url: string; body?: string }> = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        calls.push({ url: String(input), body: init?.body as string | undefined });
        return json(
          {
            id: "g-1",
            user_id: "u-2",
            user_email: "bg-owner@example.test",
            user_name: "Break Glass Owner",
            operator_email: "volker@kerkhoff.es",
            reason: "Ticket 42 needs review",
            created_at: new Date().toISOString(),
            expires_at: future,
            revoked_at: null,
            last_used_at: null,
            active: true,
          },
          201,
        );
      }),
    );
    const onCreated = vi.fn();
    const onClose = vi.fn();
    const user = userEvent.setup();
    wrap(<BreakGlassForm userId="u-2" onClose={onClose} onCreated={onCreated} />);
    await user.type(screen.getByLabelText("Reason"), "Ticket 42 needs review");
    await user.clear(screen.getByLabelText("Minutes"));
    await user.type(screen.getByLabelText("Minutes"), "30");
    await user.click(screen.getByRole("button", { name: "Grant access" }));
    await waitFor(() => expect(onCreated).toHaveBeenCalled());
    expect(onClose).toHaveBeenCalled();
    expect(JSON.parse(calls[0].body as string)).toEqual({
      user_id: "u-2",
      reason: "Ticket 42 needs review",
      minutes: 30,
    });
  });

  it("lists grants, links active ones to the viewer and revokes", async () => {
    const calls: Array<{ url: string; method: string }> = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = (init?.method ?? "GET").toUpperCase();
        calls.push({ url, method });
        if (url.endsWith("/v1/admin/break-glass") && method === "GET") {
          return json({
            items: [
              {
                id: "g-active",
                user_id: "u-2",
                user_email: "bg-owner@example.test",
                user_name: "Break Glass Owner",
                operator_email: "volker@kerkhoff.es",
                reason: "Abuse report 42",
                created_at: new Date().toISOString(),
                expires_at: future,
                revoked_at: null,
                last_used_at: null,
                active: true,
              },
              {
                id: "g-old",
                user_id: "u-3",
                user_email: "other@example.test",
                user_name: "Other User",
                operator_email: "volker@kerkhoff.es",
                reason: "Old review",
                created_at: past,
                expires_at: past,
                revoked_at: null,
                last_used_at: null,
                active: false,
              },
            ],
          });
        }
        if (url.endsWith("/v1/admin/break-glass/g-active/revoke")) {
          return json({ id: "g-active", active: false, revoked_at: new Date().toISOString() });
        }
        return json({ detail: "not mocked" }, 404);
      }),
    );
    const user = userEvent.setup();
    wrap(<BreakGlassGrants />);
    expect(await screen.findByText("bg-owner@example.test · Active")).toBeInTheDocument();
    expect(screen.getByText("Break Glass Owner")).toBeInTheDocument();
    expect(screen.getByText("other@example.test · Expired")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Read notes" })).toHaveAttribute(
      "href",
      "/admin/break-glass/g-active",
    );
    expect(screen.getAllByRole("button", { name: "Revoke" })).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "Revoke" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url.endsWith("/g-active/revoke") && c.method === "POST")).toBe(true),
    );
  });

  it("reads notes inside a grant and reports missing grants", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/v1/admin/break-glass/g-1/documents")) {
        return json({
          grant: {
            id: "g-1",
            user_id: "u-2",
            user_email: "bg-owner@example.test",
            user_name: "Break Glass Owner",
            reason: "Ticket 42",
            expires_at: future,
            active: true,
          },
          items: [
            {
              id: "doc-1",
              title: "Private note",
              version: 2,
              updated_at: "2026-12-21T10:00:00Z",
              workspace_id: "ws-1",
              workspace_name: "Personal",
            },
          ],
        });
      }
      if (url.endsWith("/v1/admin/break-glass/g-1/documents/doc-1")) {
        return json({
          id: "doc-1",
          title: "Private note",
          plaintext: "Secret body text",
          version: 2,
          updated_at: "2026-12-21T10:00:00Z",
        });
      }
      return json(
        {
          type: "urn:secondbrain:problem:grant-expired",
          title: "Expired",
          status: 410,
          detail: "This break-glass grant has expired",
        },
        410,
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    const view = wrap(<BreakGlassView grantId="g-1" />);
    expect(await screen.findByText(/viewing notes with temporary break-glass access/)).toBeInTheDocument();
    expect(await screen.findByText(/Expires/)).toBeInTheDocument();
    expect(await screen.findByText(/Break Glass Owner \(bg-owner@example.test\)/)).toBeInTheDocument();
    expect(screen.getByText("Personal")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Private note/ }));
    expect(await screen.findByText("Secret body text")).toBeInTheDocument();
    view.unmount();

    wrap(<BreakGlassView grantId="g-missing" />);
    expect(await screen.findByText("This grant is missing, expired or revoked.")).toBeInTheDocument();
  });
});

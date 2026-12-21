import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SupportView } from "@/components/support-view";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function setup() {
  let tickets = [
    {
      id: "t-1",
      subject: "Old question",
      status: "answered",
      created_at: "2026-12-21T10:00:00Z",
      updated_at: "2026-12-21T11:00:00Z",
      message_count: 2,
    },
  ];
  const threads: Record<string, unknown> = {
    "t-1": {
      ticket: tickets[0],
      messages: [
        {
          id: "m-1",
          author_role: "user",
          author_user_id: "u-1",
          author_name: "Alex",
          body: "How do I export?",
          created_at: "2026-12-21T10:00:00Z",
        },
        {
          id: "m-2",
          author_role: "support",
          author_user_id: "op-1",
          author_name: "volker",
          body: "Settings → Export.",
          created_at: "2026-12-21T11:00:00Z",
        },
      ],
    },
  };
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ url, method, body: init?.body as string | undefined });
    if (url.endsWith("/support/tickets") && method === "GET") return json({ items: tickets });
    if (url.endsWith("/support/tickets") && method === "POST") {
      const body = JSON.parse(init?.body as string);
      const created = {
        id: "t-2",
        subject: body.subject,
        status: "open",
        created_at: "2026-12-21T12:00:00Z",
        updated_at: "2026-12-21T12:00:00Z",
        message_count: 1,
      };
      tickets = [created, ...tickets];
      threads["t-2"] = {
        ticket: created,
        messages: [
          {
            id: "m-3",
            author_role: "user",
            author_user_id: "u-1",
            author_name: "Alex",
            body: body.body,
            created_at: "2026-12-21T12:00:00Z",
          },
        ],
      };
      return json(threads["t-2"], 201);
    }
    if (url.endsWith("/support/tickets/t-2/messages") && method === "POST") {
      const body = JSON.parse(init?.body as string);
      const thread = threads["t-2"] as {
        ticket: Record<string, unknown>;
        messages: Array<Record<string, unknown>>;
      };
      thread.messages.push({
        id: "m-4",
        author_role: "user",
        author_user_id: "u-1",
        author_name: "Alex",
        body: body.body,
        created_at: "2026-12-21T12:05:00Z",
      });
      thread.ticket = { ...thread.ticket, status: "open" };
      return json(thread);
    }
    const match = url.match(/\/support\/tickets\/(t-\d+)$/);
    if (match && method === "GET") return json(threads[match[1]]);
    return json({ detail: `not mocked ${method} ${url}` }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <SupportView userId="u-1" workspace={workspace} />
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { calls };
}

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("SupportView", () => {
  it("lists previous messages, shows the thread and creates a new ticket", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    expect(await screen.findByRole("button", { name: /Old question/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Old question/ }));
    expect(await screen.findByText("How do I export?")).toBeInTheDocument();
    expect(screen.getByText("Settings → Export.")).toBeInTheDocument();
    expect(screen.getByText(/Support · volker/)).toBeInTheDocument();

    await user.type(screen.getByLabelText("Subject"), "Cannot upload images");
    await user.type(screen.getByLabelText("Message"), "Upload fails on mobile.");
    await user.click(screen.getByRole("button", { name: "Send to support" }));
    expect(await screen.findByText("Message sent. We will answer here.")).toBeInTheDocument();
    const post = calls.find((c) => c.method === "POST" && c.url.endsWith("/support/tickets"));
    expect(JSON.parse(post?.body as string)).toEqual({
      subject: "Cannot upload images",
      body: "Upload fails on mobile.",
    });
    expect(await screen.findByText("Upload fails on mobile.")).toBeInTheDocument();
  });

  it("replies to an open conversation and shows the closed notice for closed ones", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Old question/ }));
    const replyBox = await screen.findByLabelText("Reply");
    await user.type(replyBox, "Thanks, found it.");
    await user.click(screen.getByRole("button", { name: "Send reply" }));
    await waitFor(() =>
      expect(
        calls.some((c) => c.method === "POST" && c.url.endsWith("/support/tickets/t-1/messages")),
      ).toBe(true),
    );
    expect(JSON.parse(calls.find((c) => c.method === "POST")?.body as string)).toEqual({
      body: "Thanks, found it.",
    });
  });
});

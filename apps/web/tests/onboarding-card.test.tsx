import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { OnboardingCard } from "@/components/onboarding-card";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function setup(status: Record<string, unknown>) {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      calls.push({ url, method, body: init?.body as string | undefined });
      if (url.endsWith("/onboarding") && method === "GET") return json(status);
      if (url.endsWith("/preferences") && method === "PUT") {
        return json({ onboarding_dismissed: true });
      }
      return json({ detail: "not mocked" }, 404);
    }),
  );
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <OnboardingCard userId="u-1" workspace={workspace} />
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { calls };
}

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("OnboardingCard", () => {
  it("shows progress and links for a fresh workspace and dismisses", async () => {
    const { calls } = setup({
      has_document: false,
      has_pinned: false,
      member_count: 1,
      ai_configured: false,
      dismissed: false,
    });
    const user = userEvent.setup();
    expect(await screen.findByTestId("onboarding-card")).toBeInTheDocument();
    expect(screen.getByText("0 of 4 done")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "New note" })).toHaveAttribute(
      "href",
      "/app/ws-1/notes",
    );
    expect(screen.getByRole("link", { name: "Open search" })).toHaveAttribute(
      "href",
      "/app/ws-1/search",
    );
    expect(screen.getByRole("link", { name: "Open members" })).toHaveAttribute(
      "href",
      "/app/ws-1/settings#members",
    );
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PUT" && c.url.endsWith("/preferences"))).toBe(true),
    );
    expect(JSON.parse(calls.find((c) => c.method === "PUT")?.body as string)).toEqual({
      onboarding_dismissed: true,
    });
  });

  it("reflects completed steps and hides when dismissed", async () => {
    setup({
      has_document: true,
      has_pinned: true,
      member_count: 2,
      ai_configured: false,
      dismissed: false,
    });
    expect(await screen.findByText("3 of 4 done")).toBeInTheDocument();
    expect(screen.getAllByText("Done").length).toBeGreaterThanOrEqual(3);
    document.body.innerHTML = "";
    setup({
      has_document: false,
      has_pinned: false,
      member_count: 1,
      ai_configured: false,
      dismissed: true,
    });
    await waitFor(() =>
      expect(screen.queryByTestId("onboarding-card")).not.toBeInTheDocument(),
    );
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { WorkspaceShell } from "@/components/workspace-shell";
import { I18nProvider } from "@/lib/i18n";
import type { MeResponse, Workspace } from "@/lib/types";

const nav = vi.hoisted(() => ({
  push: vi.fn(),
  replace: vi.fn(),
  refresh: vi.fn(),
  pathname: "/app/ws-1",
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: nav.push, replace: nav.replace, refresh: nav.refresh }),
  usePathname: () => nav.pathname,
}));

const workspace: Workspace = {
  id: "ws-1",
  slug: "personal",
  name: "Personal",
  role: "owner",
};

const me: MeResponse = {
  user: { id: "user-1", email: "alex@example.test", display_name: "Alex" },
  workspaces: [workspace],
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderShell(
  initialTheme?: "quiet-rail" | "spotlight" | "command-deck" | "triage-desk",
  role: Workspace["role"] = "owner",
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const view = render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <WorkspaceShell
          me={me}
          workspace={{ ...workspace, role }}
          devMode={false}
          initialTheme={initialTheme}
        >
          <p>Page content</p>
        </WorkspaceShell>
      </I18nProvider>
    </QueryClientProvider>,
  );
  return view;
}

afterEach(() => {
  vi.restoreAllMocks();
  nav.push.mockReset();
  nav.replace.mockReset();
  nav.pathname = "/app/ws-1";
  window.localStorage.clear();
  delete document.documentElement.dataset.theme;
});

describe("WorkspaceShell themes", () => {
  it("uses Quiet Rail by default with stable sidebar navigation", () => {
    const { container } = renderShell();
    expect(container.querySelector('[data-theme="quiet-rail"]')).toBeTruthy();
    expect(screen.getByRole("complementary", { name: "Sidebar" })).toBeInTheDocument();
    expect(screen.getByText("Page content")).toBeInTheDocument();
    const nowLinks = screen.getAllByRole("link", { name: "Now" });
    expect(nowLinks.some((link) => link.getAttribute("aria-current") === "page")).toBe(true);
    expect(screen.getAllByLabelText("Theme")[0]).toHaveValue("quiet-rail");
  });

  it.each([
    ["spotlight", "Search notes or jump to a page…"],
    ["command-deck", "Command palette"],
    ["triage-desk", "Gentle layout: visible columns, no streaks, no red counters."],
  ] as const)("renders the %s shell", (theme, text) => {
    const { container } = renderShell(theme);
    expect(container.querySelector(`[data-theme="${theme}"]`)).toBeTruthy();
    expect(screen.getByText("Page content")).toBeInTheDocument();
    if (theme === "spotlight") {
      expect(screen.getAllByRole("link", { name: "Search" }).length).toBeGreaterThan(0);
      expect(screen.getByRole("button", { name: "Focus mode" })).toBeInTheDocument();
    } else if (theme === "command-deck") {
      expect(screen.getByRole("link", { name: /Search notes or jump to a page/ })).toBeInTheDocument();
      expect(screen.getByText(/Personal · Alex/)).toBeInTheDocument();
    } else {
      expect(screen.getByText(text)).toBeInTheDocument();
      expect(screen.getAllByRole("link", { name: "Inbox" }).length).toBeGreaterThan(0);
    }
  });

  it("saves a theme chosen from the shell select and switches the live layout", async () => {
    const calls: Array<{ url: string; init?: RequestInit }> = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        calls.push({ url: String(input), init });
        const body = JSON.parse((init?.body as string) ?? "{}");
        return json({
          quiet_hours_enabled: true,
          quiet_hours_start: "22:00",
          quiet_hours_end: "08:00",
          timezone: "UTC",
          theme: body.theme ?? "quiet-rail",
        });
      }),
    );
    const user = userEvent.setup();
    const { container } = renderShell();
    await user.selectOptions(screen.getAllByLabelText("Theme")[0], "spotlight");

    await waitFor(() =>
      expect(
        calls.some(
          (call) =>
            call.url === "/api/backend/v1/workspaces/ws-1/preferences" &&
            call.init?.method === "PUT" &&
            JSON.parse((call.init.body as string) ?? "{}").theme === "spotlight",
        ),
      ).toBe(true),
    );
    await waitFor(() =>
      expect(container.querySelector('[data-theme="spotlight"]')).toBeTruthy(),
    );
    expect(screen.getAllByRole("link", { name: "Search" }).length).toBeGreaterThan(0);
    expect(document.documentElement.dataset.theme).toBe("spotlight");
  });

  it("keeps the shell in Quiet Rail with an alert when saving fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        json(
          {
            type: "urn:secondbrain:problem:internal",
            title: "Server error",
            status: 500,
            detail: "Preferences unavailable",
          },
          500,
        ),
      ),
    );
    const user = userEvent.setup();
    const { container } = renderShell();
    await user.selectOptions(screen.getAllByLabelText("Theme")[0], "triage-desk");
    expect(await screen.findByRole("alert")).toHaveTextContent("Preferences unavailable");
    expect(container.querySelector('[data-theme="quiet-rail"]')).toBeTruthy();
  });

  it("supports f, g and / shortcuts outside text fields", () => {
    const { container } = renderShell();
    fireEvent.keyDown(window, { key: "g" });
    expect(nav.push).toHaveBeenCalledWith("/app/ws-1/graph");
    fireEvent.keyDown(window, { key: "/" });
    expect(nav.push).toHaveBeenCalledWith("/app/ws-1/search");

    fireEvent.keyDown(window, { key: "f" });
    expect(container.querySelector('[data-theme="quiet-rail"]')).toBeTruthy();
    expect(screen.getByRole("button", { name: "Exit focus mode" })).toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Sidebar" })).not.toBeInTheDocument();

    fireEvent.keyDown(window, { key: "f" });
    expect(screen.getByRole("complementary", { name: "Sidebar" })).toBeInTheDocument();
  });

  it("hides Trash from viewers", () => {
    renderShell(undefined, "viewer");
    expect(screen.queryByRole("link", { name: "Trash" })).not.toBeInTheDocument();
  });
});

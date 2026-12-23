import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { WorkspaceSwitcher } from "@/components/workspace-switcher";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const push = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, refresh }),
}));

afterEach(() => {
  push.mockReset();
  refresh.mockReset();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const workspaces: Workspace[] = [
  { id: "ws-1", slug: "personal", name: "Personal", role: "owner" },
  { id: "ws-2", slug: "team", name: "Team", role: "member" },
];

const ownedWorkspaces: Workspace[] = [
  { id: "ws-1", slug: "personal-aaaa1111", name: "Personal", role: "owner" },
  { id: "ws-2", slug: "personal-bbbb2222", name: "Personal", role: "owner" },
  { id: "ws-3", slug: "team", name: "Team", role: "member" },
];

function renderSwitcher(list: Workspace[], current: Workspace) {
  return render(
    <I18nProvider initialLocale="en">
      <WorkspaceSwitcher workspaces={list} current={current} />
    </I18nProvider>,
  );
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

describe("WorkspaceSwitcher", () => {
  it("offers workspace creation even with a single workspace", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      void init;
      const url = String(input);
      if (url.endsWith("/v1/workspaces")) {
        return json(
          { id: "ws-new", slug: "research-lab-abcd1234", name: "Research Lab", role: "owner" },
          201,
        );
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderSwitcher([workspaces[0]], workspaces[0]);
    const trigger = screen.getByRole("button", {
      name: "Switch workspace, current: Personal",
    });
    await user.click(trigger);
    await user.click(await screen.findByRole("menuitem", { name: "New workspace" }));
    const dialog = await screen.findByRole("dialog", { name: "Create workspace" });
    expect(dialog).toBeInTheDocument();
    await user.type(screen.getByLabelText("Workspace name"), "Research Lab");
    await user.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/app/ws-new"));
    const post = fetchMock.mock.calls.find((call) => String(call[0]).endsWith("/v1/workspaces"));
    expect(post).toBeTruthy();
    expect(JSON.parse((post?.[1] as RequestInit).body as string)).toEqual({
      name: "Research Lab",
    });
  });

  it("opens the menu by keyboard and switches workspace", async () => {
    const user = userEvent.setup();
    renderSwitcher(workspaces, workspaces[0]);
    const trigger = screen.getByRole("button", {
      name: "Switch workspace, current: Personal",
    });
    trigger.focus();
    await user.keyboard("{Enter}");
    const team = await screen.findByRole("menuitem", { name: /Team/ });
    await user.click(team);
    expect(push).toHaveBeenCalledWith("/app/ws-2");
  });

  it("shows slugs to tell same-named workspaces apart and deletes an owned one from the menu", async () => {
    const calls: Array<{ url: string; method: string }> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      calls.push({ url, method });
      if (url.endsWith("/v1/workspaces/ws-2") && method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderSwitcher(ownedWorkspaces, ownedWorkspaces[0]);
    await user.click(
      screen.getByRole("button", { name: "Switch workspace, current: Personal" }),
    );
    expect(await screen.findByText("personal-aaaa1111")).toBeInTheDocument();
    expect(screen.getByText("personal-bbbb2222")).toBeInTheDocument();
    // Only owned workspaces have a delete control.
    expect(
      screen.getByRole("button", { name: "Delete workspace personal-bbbb2222" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Delete workspace team" }),
    ).not.toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Delete workspace personal-bbbb2222" }),
    );
    const dialog = await screen.findByRole("dialog", { name: "Delete workspace?" });
    expect(dialog).toBeInTheDocument();
    expect(
      within(dialog).getByText(
        /Delete “Personal” \(personal-bbbb2222\) permanently\?/,
      ),
    ).toBeInTheDocument();
    // Nothing is sent before confirmation.
    expect(calls.some((call) => call.method === "DELETE")).toBe(false);

    await user.click(within(dialog).getByRole("button", { name: "Delete permanently" }));
    await waitFor(() =>
      expect(
        calls.some(
          (call) => call.method === "DELETE" && call.url.endsWith("/v1/workspaces/ws-2"),
        ),
      ).toBe(true),
    );
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(push).not.toHaveBeenCalled();
    expect(
      screen.queryByRole("dialog", { name: "Delete workspace?" }),
    ).not.toBeInTheDocument();
  });

  it("navigates to another workspace after deleting the current one", async () => {
    const calls: Array<{ url: string; method: string }> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      calls.push({ url, method });
      if (url.endsWith("/v1/workspaces/ws-1") && method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderSwitcher(ownedWorkspaces, ownedWorkspaces[0]);
    await user.click(
      screen.getByRole("button", { name: "Switch workspace, current: Personal" }),
    );
    await user.click(
      await screen.findByRole("button", { name: "Delete workspace personal-aaaa1111" }),
    );
    await user.click(
      within(await screen.findByRole("dialog", { name: "Delete workspace?" })).getByRole(
        "button",
        { name: "Delete permanently" },
      ),
    );
    await waitFor(() => expect(push).toHaveBeenCalledWith("/app/ws-2"));
    expect(refresh).toHaveBeenCalled();
  });

  it("shows the last-workspace error in the dialog", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      void init;
      const url = String(input);
      if (url.endsWith("/v1/workspaces/ws-1")) {
        return json(
          {
            type: "urn:secondbrain:problem:last-workspace",
            title: "Last workspace",
            status: 409,
            detail: "You cannot delete your only workspace",
          },
          409,
        );
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderSwitcher(ownedWorkspaces, ownedWorkspaces[0]);
    await user.click(
      screen.getByRole("button", { name: "Switch workspace, current: Personal" }),
    );
    await user.click(
      await screen.findByRole("button", { name: "Delete workspace personal-aaaa1111" }),
    );
    const dialog = await screen.findByRole("dialog", { name: "Delete workspace?" });
    await user.click(within(dialog).getByRole("button", { name: "Delete permanently" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "You cannot delete your only workspace",
    );
    expect(push).not.toHaveBeenCalled();
  });
});

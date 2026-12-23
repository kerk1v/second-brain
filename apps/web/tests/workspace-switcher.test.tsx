import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { WorkspaceSwitcher } from "@/components/workspace-switcher";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push }),
}));

afterEach(() => {
  push.mockReset();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const workspaces: Workspace[] = [
  { id: "ws-1", slug: "personal", name: "Personal", role: "owner" },
  { id: "ws-2", slug: "team", name: "Team", role: "member" },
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
});

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { WorkspaceSwitcher } from "@/components/workspace-switcher";
import type { Workspace } from "@/lib/types";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push }),
}));

afterEach(() => {
  push.mockReset();
});

const workspaces: Workspace[] = [
  { id: "ws-1", slug: "personal", name: "Personal", role: "owner" },
  { id: "ws-2", slug: "team", name: "Team", role: "member" },
];

describe("WorkspaceSwitcher", () => {
  it("renders a static label when there is only one workspace", () => {
    render(<WorkspaceSwitcher workspaces={[workspaces[0]]} current={workspaces[0]} />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByText("Personal")).toBeInTheDocument();
  });

  it("opens the menu by keyboard and switches workspace", async () => {
    const user = userEvent.setup();
    render(<WorkspaceSwitcher workspaces={workspaces} current={workspaces[0]} />);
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

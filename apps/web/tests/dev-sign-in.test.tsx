import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DevSignIn } from "@/components/dev-sign-in";

const replace = vi.fn();
const refresh = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, refresh, push: vi.fn() }),
}));

afterEach(() => {
  replace.mockReset();
  refresh.mockReset();
  vi.restoreAllMocks();
});

describe("DevSignIn", () => {
  it("submits email and optional display name, then navigates", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ user: { email: "demo@secondbrain.test" } }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<DevSignIn allowSignup demoEmail="demo@secondbrain.test" />);

    expect(screen.getByLabelText("Email")).toHaveValue("demo@secondbrain.test");
    await user.type(screen.getByLabelText(/Display name/i), "Demo");
    await user.click(screen.getByRole("button", { name: "Continue" }));

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/app"));
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/auth/dev-session",
      expect.objectContaining({ method: "POST" }),
    );
    const body = JSON.parse(
      (fetchMock.mock.calls[0][1] as RequestInit).body as string,
    );
    expect(body).toEqual({
      email: "demo@secondbrain.test",
      display_name: "Demo",
    });
    expect(refresh).toHaveBeenCalled();
  });

  it("shows the server error detail and stays on the page", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ detail: "Sign-up is disabled; use a seeded account" }),
          { status: 403, headers: { "content-type": "application/json" } },
        ),
      ),
    );
    const user = userEvent.setup();
    render(<DevSignIn allowSignup demoEmail={null} />);
    await user.type(screen.getByLabelText("Email"), "new@example.test");
    await user.click(screen.getByRole("button", { name: "Continue" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Sign-up is disabled",
    );
    expect(replace).not.toHaveBeenCalled();
  });

  it("has no serious accessibility violations", async () => {
    const { container } = render(
      <DevSignIn allowSignup demoEmail={null} />,
    );
    const results = await axe(container);
    expect(results.violations).toEqual([]);
  });
});

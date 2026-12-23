import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PasswordPanel } from "@/components/password-panel";
import { I18nProvider } from "@/lib/i18n";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderPanel() {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <PasswordPanel minPasswordLength={10} />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("PasswordPanel", () => {
  it("changes the password through the auth BFF and clears the form", async () => {
    const fetchMock = vi.fn(async () =>
      json({ user: { id: "u-1", email: "owner@example.test" } }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderPanel();

    await user.type(screen.getByLabelText("Current password"), "initial-password-1");
    await user.type(screen.getByLabelText("New password"), "second-password-2");
    await user.type(screen.getByLabelText("Confirm password"), "second-password-2");
    await user.click(screen.getByRole("button", { name: "Change password" }));

    expect(
      await screen.findByText("Password changed. Other sessions have been signed out."),
    ).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/auth/local/change-password",
      expect.objectContaining({
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          current_password: "initial-password-1",
          new_password: "second-password-2",
        }),
      }),
    );
    expect(screen.getByLabelText("Current password")).toHaveValue("");
    expect(screen.getByLabelText("New password")).toHaveValue("");
    expect(screen.getByLabelText("Confirm password")).toHaveValue("");
  });

  it("validates confirmation and length before calling the API", async () => {
    const fetchMock = vi.fn(async () => json({}, 200));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderPanel();

    await user.type(screen.getByLabelText("Current password"), "initial-password-1");
    await user.type(screen.getByLabelText("New password"), "short");
    await user.type(screen.getByLabelText("Confirm password"), "short");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Password must be at least 10 characters.",
    );

    await user.clear(screen.getByLabelText("New password"));
    await user.type(screen.getByLabelText("New password"), "second-password-2");
    await user.clear(screen.getByLabelText("Confirm password"));
    await user.type(screen.getByLabelText("Confirm password"), "different-password-3");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The passwords do not match.",
    );

    await user.clear(screen.getByLabelText("Current password"));
    await user.type(screen.getByLabelText("Current password"), "second-password-2");
    await user.clear(screen.getByLabelText("Confirm password"));
    await user.type(screen.getByLabelText("Confirm password"), "second-password-2");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Choose a password different from your current one.",
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("maps an incorrect current password response to a translated error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        json(
          {
            type: "urn:secondbrain:problem:invalid-current-password",
            title: "Invalid current password",
            status: 400,
            detail: "Current password is incorrect",
          },
          400,
        ),
      ),
    );
    const user = userEvent.setup();
    renderPanel();

    await user.type(screen.getByLabelText("Current password"), "wrong-password-1");
    await user.type(screen.getByLabelText("New password"), "second-password-2");
    await user.type(screen.getByLabelText("Confirm password"), "second-password-2");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Current password is incorrect.",
    );
    await waitFor(() =>
      expect(screen.queryByText("Password changed. Other sessions have been signed out.")).not.toBeInTheDocument(),
    );
  });
});

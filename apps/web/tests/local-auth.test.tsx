import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  AcceptInviteButton,
  ForgotPasswordForm,
  LocalSignIn,
  LocalSignUp,
  ResetPasswordForm,
  VerifyEmailPanel,
} from "@/components/local-auth";
import { I18nProvider } from "@/lib/i18n";

const nav = vi.hoisted(() => ({ replace: vi.fn(), refresh: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => nav }));

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderWithI18n(node: React.ReactNode) {
  return render(<I18nProvider initialLocale="en">{node}</I18nProvider>);
}

afterEach(() => {
  vi.restoreAllMocks();
  nav.replace.mockReset();
  nav.refresh.mockReset();
  window.localStorage.clear();
});

describe("local auth forms", () => {
  it("signs in with email and password", async () => {
    const fetchMock = vi.fn(async () => json({ user: { email: "a@example.test" } }));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithI18n(<LocalSignIn allowSignup />);

    await user.type(screen.getByLabelText("Email"), "a@example.test");
    await user.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/app"));
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/auth/local/login",
      expect.objectContaining({ method: "POST" }),
    );
    const body = JSON.parse((fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1].body as string);
    expect(body).toEqual({ email: "a@example.test", password: "correct-horse-battery" });
    expect(screen.getByRole("link", { name: "Forgot your password?" })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
    expect(screen.getByRole("link", { name: "Create account" })).toHaveAttribute("href", "/sign-up");
  });

  it("shows the API error on failed sign-in", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        json(
          {
            type: "urn:secondbrain:problem:account-locked",
            title: "Account locked",
            status: 429,
            detail: "Too many sign-in attempts. Try again later.",
          },
          429,
        ),
      ),
    );
    const user = userEvent.setup();
    renderWithI18n(<LocalSignIn allowSignup={false} />);
    expect(screen.queryByRole("link", { name: "Create account" })).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Email"), "a@example.test");
    await user.type(screen.getByLabelText("Password"), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many sign-in attempts");
    expect(nav.replace).not.toHaveBeenCalled();
  });

  it("registers after checking password length and confirmation", async () => {
    const fetchMock = vi.fn(async () => json({ user: { email: "new@example.test" } }, 201));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithI18n(<LocalSignUp allowSignup minPasswordLength={10} />);

    await user.type(screen.getByLabelText("Email"), "new@example.test");
    await user.type(screen.getByLabelText("Password"), "short");
    await user.type(screen.getByLabelText("Confirm password"), "short");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("at least 10 characters");
    expect(fetchMock).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText("Password"));
    await user.type(screen.getByLabelText("Password"), "long-enough-password");
    await user.clear(screen.getByLabelText("Confirm password"));
    await user.type(screen.getByLabelText("Confirm password"), "different-password");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("do not match");

    await user.clear(screen.getByLabelText("Confirm password"));
    await user.type(screen.getByLabelText("Confirm password"), "long-enough-password");
    await user.type(screen.getByLabelText(/Display name/), "New Person");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/app"));
    const call = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(call[0]).toBe("/api/auth/local/register");
    expect(JSON.parse(call[1].body as string)).toEqual({
      email: "new@example.test",
      password: "long-enough-password",
      display_name: "New Person",
    });
  });

  it("explains when sign-up is disabled", () => {
    renderWithI18n(<LocalSignUp allowSignup={false} minPasswordLength={10} />);
    expect(screen.getByText("Sign-up is currently disabled.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to sign in" })).toHaveAttribute("href", "/sign-in");
  });

  it("requests a password reset link", async () => {
    const fetchMock = vi.fn(async () => json({ status: "sent" }));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithI18n(<ForgotPasswordForm />);
    await user.type(screen.getByLabelText("Email"), "a@example.test");
    await user.click(screen.getByRole("button", { name: "Send reset link" }));
    expect(await screen.findByRole("status")).toHaveTextContent("reset link is on its way");
    const call = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(call[0]).toBe("/api/auth/local/forgot-password");
    expect(JSON.parse(call[1].body as string)).toEqual({ email: "a@example.test" });
  });

  it("resets the password with a token and handles a missing token", async () => {
    const fetchMock = vi.fn(async () => json({ status: "reset" }));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    const view = renderWithI18n(<ResetPasswordForm token="tok-123" />);
    await user.type(screen.getByLabelText("New password"), "new-long-password");
    await user.type(screen.getByLabelText("Confirm password"), "new-long-password");
    await user.click(screen.getByRole("button", { name: "Set new password" }));
    expect(await screen.findByText(/password has been changed/)).toBeInTheDocument();
    const call = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(call[0]).toBe("/api/auth/local/reset-password");
    expect(JSON.parse(call[1].body as string)).toEqual({
      token: "tok-123",
      password: "new-long-password",
    });
    view.unmount();

    renderWithI18n(<ResetPasswordForm token="" />);
    expect(screen.getByRole("alert")).toHaveTextContent("invalid or has expired");
  });

  it("verifies an email address and accepts an invitation", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/auth/local/verify-email") return json({ status: "verified" });
      if (url.endsWith("/invitations/inv-token/accept")) {
        return json({ tenant_id: "ws-9", role: "member" });
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    const view = renderWithI18n(<VerifyEmailPanel token="verify-tok" />);
    await user.click(screen.getByRole("button", { name: "Verify email" }));
    expect(await screen.findByText("Your email address is verified.")).toBeInTheDocument();
    const verifyCall = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(verifyCall[0]).toBe("/api/auth/local/verify-email");
    expect(JSON.parse(verifyCall[1].body as string)).toEqual({ token: "verify-tok" });
    view.unmount();

    renderWithI18n(<AcceptInviteButton token="inv-token" />);
    await user.click(screen.getByRole("button", { name: "Accept invitation" }));
    const link = await screen.findByRole("link", { name: "Open workspace" });
    expect(link).toHaveAttribute("href", "/app/ws-9");
  });
});

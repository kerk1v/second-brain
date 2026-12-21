import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { CookieConsent, CookieSettingsButton } from "@/components/cookie-consent";
import { I18nProvider } from "@/lib/i18n";

afterEach(() => {
  window.localStorage.clear();
});

describe("CookieConsent", () => {
  it("shows on first visit, stores the choice and stays hidden afterwards", async () => {
    const user = userEvent.setup();
    const first = render(
      <I18nProvider initialLocale="en">
        <CookieConsent />
      </I18nProvider>,
    );
    expect(await screen.findByRole("dialog", { name: "Cookies and local storage" })).toBeInTheDocument();
    expect(screen.getByText(/strictly necessary storage/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Cookie policy" })).toHaveAttribute(
      "href",
      "/legal/cookies",
    );
    await user.click(screen.getByRole("button", { name: "Accept necessary only" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    const stored = JSON.parse(window.localStorage.getItem("sb_cookie_consent_v1") ?? "{}");
    expect(stored).toMatchObject({ necessary: true, analytics: false, choice: "necessary" });
    expect(typeof stored.timestamp).toBe("string");
    first.unmount();

    render(
      <I18nProvider initialLocale="en">
        <CookieConsent />
      </I18nProvider>,
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("can be reopened from Cookie settings and accepts all", async () => {
    const user = userEvent.setup();
    render(
      <I18nProvider initialLocale="en">
        <CookieSettingsButton />
        <CookieConsent />
      </I18nProvider>,
    );
    await screen.findByRole("dialog");
    await user.click(screen.getByRole("button", { name: "Accept all" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(JSON.parse(window.localStorage.getItem("sb_cookie_consent_v1") ?? "{}").choice).toBe("all");

    await user.click(screen.getByRole("button", { name: "Cookie settings" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });
});

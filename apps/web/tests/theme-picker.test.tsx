import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ThemePicker } from "@/components/theme-picker";
import { ThemeProvider } from "@/components/theme-context";
import { I18nProvider } from "@/lib/i18n";
import { ThemeSelect } from "@/components/theme-context";
import type { ThemeId } from "@/lib/themes";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderPicker(initialTheme: ThemeId = "quiet-rail") {
  return render(
    <I18nProvider initialLocale="en">
      <ThemeProvider initialTheme={initialTheme} workspaceId="ws-1">
        <ThemePicker />
        <ThemeSelect />
      </ThemeProvider>
    </I18nProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  delete document.documentElement.dataset.theme;
});

describe("ThemePicker", () => {
  it("lists all four themes with Quiet Rail selected by default", () => {
    renderPicker();
    const quiet = screen.getByRole("button", { name: "Use the Quiet Rail theme" });
    expect(quiet).toHaveAttribute("aria-pressed", "true");
    expect(quiet).toHaveTextContent("Default");
    for (const name of ["Spotlight", "Command Deck", "Triage Desk"]) {
      expect(
        screen.getByRole("button", { name: `Use the ${name} theme` }),
      ).toHaveAttribute("aria-pressed", "false");
    }
    expect(screen.getByLabelText("Theme")).toHaveValue("quiet-rail");
  });

  it("saves the chosen theme through the preferences API and applies it", async () => {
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
          theme: body.theme,
        });
      }),
    );
    const user = userEvent.setup();
    renderPicker();

    await user.click(screen.getByRole("button", { name: "Use the Spotlight theme" }));
    await waitFor(() => expect(calls.length).toBe(1));
    expect(calls[0].url).toBe("/api/backend/v1/workspaces/ws-1/preferences");
    expect(calls[0].init?.method).toBe("PUT");
    expect(JSON.parse(calls[0].init?.body as string)).toEqual({ theme: "spotlight" });
    expect(
      screen.getByRole("button", { name: "Use the Spotlight theme" }),
    ).toHaveAttribute("aria-pressed", "true");
    expect(
      screen.getByRole("button", { name: "Use the Quiet Rail theme" }),
    ).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByLabelText("Theme")).toHaveValue("spotlight");
    expect(document.documentElement.dataset.theme).toBe("spotlight");
    expect(await screen.findByText("Theme saved.")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("reverts and reports an error when saving fails", async () => {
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
    renderPicker();
    await user.click(screen.getByRole("button", { name: "Use the Triage Desk theme" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Preferences unavailable");
    expect(
      screen.getByRole("button", { name: "Use the Quiet Rail theme" }),
    ).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByLabelText("Theme")).toHaveValue("quiet-rail");
    expect(document.documentElement.dataset.theme).toBe("quiet-rail");
  });

  it("switches theme from the compact select", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const body = JSON.parse((init?.body as string) ?? "{}");
      return json({
        quiet_hours_enabled: true,
        quiet_hours_start: "22:00",
        quiet_hours_end: "08:00",
        timezone: "UTC",
        theme: body.theme,
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderPicker();
    await user.selectOptions(screen.getByLabelText("Theme"), "command-deck");
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          (call) =>
            String(call[0]).endsWith("/v1/workspaces/ws-1/preferences") &&
            JSON.parse(
              ((call[1] as RequestInit | undefined)?.body as string) ?? "{}",
            ).theme === "command-deck",
        ),
      ).toBe(true),
    );
    expect(screen.getByLabelText("Theme")).toHaveValue("command-deck");
  });
});

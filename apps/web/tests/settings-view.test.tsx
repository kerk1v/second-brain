import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SettingsView } from "@/components/settings-view";
import { ThemeProvider } from "@/components/theme-context";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderSettings() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <ThemeProvider initialTheme="quiet-rail" workspaceId="ws-1">
          <SettingsView userId="user-1" workspace={workspace} />
        </ThemeProvider>
      </I18nProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("SettingsView", () => {
  it("loads and saves preferences, marks notifications read and creates a reminder", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/preferences") && method === "GET") {
        return json({
          quiet_hours_enabled: true,
          quiet_hours_start: "22:00",
          quiet_hours_end: "08:00",
          timezone: "UTC",
        });
      }
      if (url.endsWith("/preferences") && method === "PUT") {
        return json(JSON.parse((init?.body as string) ?? "{}"));
      }
      if (url.endsWith("/notifications") && method === "GET") {
        return json({
          unread_count: 1,
          items: [
            {
              id: "n-1",
              title: "Reminder",
              body: "Take a break",
              reminder_id: "r-1",
              created_at: "2026-12-18T10:00:00Z",
              read_at: null,
            },
          ],
        });
      }
      if (url.endsWith("/notifications/n-1/read") && method === "POST") {
        return json({ id: "n-1", title: "Reminder", body: "Take a break", read_at: "2026-12-18T10:01:00Z" });
      }
      if (url.endsWith("/reminders") && method === "GET") {
        return json([]);
      }
      if (url.endsWith("/reminders") && method === "POST") {
        return json(
          {
            id: "r-2",
            message: "Call Alex",
            remind_at: "2026-12-19T09:00:00Z",
            timezone: "UTC",
            status: "scheduled",
            document_id: null,
            created_at: "2026-12-18T10:00:00Z",
            delivered_at: null,
          },
          201,
        );
      }
      if (url.endsWith("/spaces") || url.endsWith("/tags")) return json([]);
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderSettings();

    expect(await screen.findByText("Take a break")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Appearance" })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Use the Quiet Rail theme" }),
    ).toHaveAttribute("aria-pressed", "true");
    const quietStart = await screen.findByLabelText("Quiet start");
    expect(quietStart).toHaveValue("22:00");
    expect(screen.getByLabelText("Quiet end")).toHaveValue("08:00");
    fireEvent.change(quietStart, { target: { value: "23:00" } });
    await user.click(screen.getByRole("button", { name: "Save preferences" }));
    await waitFor(() => {
      const put = fetchMock.mock.calls.find(
        (call) =>
          String(call[0]).endsWith("/preferences") &&
          (call[1] as RequestInit | undefined)?.method === "PUT",
      );
      expect(put).toBeTruthy();
      const body = JSON.parse((put?.[1] as RequestInit).body as string);
      expect(body.quiet_hours_start).toBe("23:00");
      expect(body.quiet_hours_end).toBe("08:00");
      expect(body.quiet_hours_enabled).toBe(true);
    });

    await user.click(screen.getByRole("button", { name: "Mark read" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          (call) =>
            String(call[0]).endsWith("/notifications/n-1/read") &&
            (call[1] as RequestInit | undefined)?.method === "POST",
        ),
      ).toBe(true),
    );

    await user.type(screen.getByLabelText("Message"), "Call Alex");
    await user.type(screen.getByLabelText("When"), "2026-12-19T09:00");
    await user.click(screen.getByRole("button", { name: "Add reminder" }));
    await waitFor(() => {
      const post = fetchMock.mock.calls.find(
        (call) =>
          String(call[0]).endsWith("/reminders") &&
          (call[1] as RequestInit | undefined)?.method === "POST",
      );
      expect(post).toBeTruthy();
      const body = JSON.parse((post?.[1] as RequestInit).body as string);
      expect(body.message).toBe("Call Alex");
      expect(new Date(body.remind_at).toString()).not.toBe("Invalid Date");
    });
  });
});

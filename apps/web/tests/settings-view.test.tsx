import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SettingsView } from "@/components/settings-view";

const push = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, refresh }),
}));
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
  push.mockReset();
  refresh.mockReset();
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

  it("renames and deletes the workspace for its owner", async () => {
    const calls: Array<{ url: string; method: string; body?: string }> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      calls.push({ url, method, body: init?.body as string | undefined });
      if (url.endsWith("/preferences") && method === "GET") {
        return json({
          quiet_hours_enabled: true,
          quiet_hours_start: "22:00",
          quiet_hours_end: "08:00",
          timezone: "UTC",
        });
      }
      if (url.endsWith("/notifications") && method === "GET") {
        return json({ unread_count: 0, items: [] });
      }
      if (url.endsWith("/reminders") && method === "GET") return json([]);
      if (url.endsWith("/spaces") || url.endsWith("/tags")) return json([]);
      if (url.endsWith("/api/backend/v1/workspaces/ws-1") && method === "PATCH") {
        const body = JSON.parse(init?.body as string);
        return json({ id: "ws-1", slug: "personal", name: body.name, role: "owner" });
      }
      if (url.endsWith("/api/backend/v1/workspaces/ws-1") && method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderSettings();

    const heading = await screen.findByRole("heading", { name: "Workspace settings" });
    expect(heading).toBeInTheDocument();
    const nameInput = screen.getByLabelText("Workspace name");
    await user.clear(nameInput);
    await user.type(nameInput, "Home Base");
    await user.click(screen.getByRole("button", { name: "Rename" }));
    await waitFor(() =>
      expect(
        calls.some(
          (call) => call.method === "PATCH" && call.url.endsWith("/v1/workspaces/ws-1"),
        ),
      ).toBe(true),
    );
    const patch = calls.find(
      (call) => call.method === "PATCH" && call.url.endsWith("/v1/workspaces/ws-1"),
    );
    expect(JSON.parse(patch?.body as string)).toEqual({ name: "Home Base" });
    expect(await screen.findByText("Workspace renamed.")).toBeInTheDocument();
    expect(refresh).toHaveBeenCalled();

    // Deleting needs an explicit confirmation before the request is sent.
    await user.click(screen.getByRole("button", { name: "Delete workspace" }));
    expect(
      screen.getByText(/Delete “Personal” permanently\?/),
    ).toBeInTheDocument();
    expect(calls.some((call) => call.method === "DELETE")).toBe(false);
    await user.click(screen.getByRole("button", { name: "Delete permanently" }));
    await waitFor(() =>
      expect(
        calls.some(
          (call) => call.method === "DELETE" && call.url.endsWith("/v1/workspaces/ws-1"),
        ),
      ).toBe(true),
    );
    await waitFor(() => expect(push).toHaveBeenCalledWith("/app"));
  });

  it("shows a clear error when the last workspace cannot be deleted", async () => {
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
      if (url.endsWith("/notifications") && method === "GET") {
        return json({ unread_count: 0, items: [] });
      }
      if (url.endsWith("/reminders") && method === "GET") return json([]);
      if (url.endsWith("/spaces") || url.endsWith("/tags")) return json([]);
      if (url.endsWith("/v1/workspaces/ws-1") && method === "DELETE") {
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
    renderSettings();
    await screen.findByRole("heading", { name: "Workspace settings" });
    await user.click(screen.getByRole("button", { name: "Delete workspace" }));
    await user.click(screen.getByRole("button", { name: "Delete permanently" }));
    expect(
      await screen.findByText("You cannot delete your only workspace"),
    ).toBeInTheDocument();
    expect(push).not.toHaveBeenCalled();
  });
});

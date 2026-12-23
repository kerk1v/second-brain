import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DataPanel } from "@/components/data-panel";
import { I18nProvider } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

const currentWorkspace: Workspace = {
  id: "ws-1",
  slug: "personal",
  name: "Personal",
  role: "owner",
};

const me = {
  user: { id: "u-1", email: "owner@example.test", display_name: "Owner", is_operator: false },
  workspaces: [
    currentWorkspace,
    { id: "ws-2", slug: "work", name: "Work", role: "member" },
    { id: "ws-3", slug: "readonly", name: "Read only", role: "viewer" },
  ],
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function renderPanel(workspace: Workspace = currentWorkspace) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <DataPanel userId="u-1" workspace={workspace} />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("DataPanel", () => {
  it("offers export links for all data and the current workspace", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        if (String(input) === "/api/backend/v1/me") return json(me);
        return json({ detail: "not mocked" }, 404);
      }),
    );
    renderPanel();
    const exportAll = await screen.findByRole("link", { name: "Export all my data" });
    expect(exportAll).toHaveAttribute("href", "/api/backend/v1/me/export.zip");
    expect(exportAll).toHaveAttribute("download");
    const exportWorkspace = screen.getByRole("link", {
      name: "Export this workspace",
    });
    expect(exportWorkspace).toHaveAttribute(
      "href",
      "/api/backend/v1/workspaces/ws-1/export.zip",
    );
    expect(exportWorkspace).toHaveAttribute("download");
  });

  it("imports a zip into a new workspace", async () => {
    const calls: Array<{ url: string; init?: RequestInit }> = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        calls.push({ url, init });
        if (url === "/api/backend/v1/me") return json(me);
        if (url.startsWith("/api/backend/v1/import/zip") && init?.method === "POST") {
          return json({
            workspace_id: "ws-new",
            workspace_name: "Restored archive",
            created_workspace: true,
            notes_imported: 4,
            attachments_imported: 2,
            spaces_created: 1,
          });
        }
        return json({ detail: "not mocked" }, 404);
      }),
    );
    const user = userEvent.setup();
    renderPanel();
    const target = await screen.findByLabelText("Import into");
    await user.selectOptions(target, "__new__");
    await user.type(screen.getByLabelText("New workspace name"), "Restored archive");
    const file = new File(["PKZIP"], "backup.zip", { type: "application/zip" });
    await user.upload(screen.getByLabelText("Export ZIP file"), file);
    await user.click(screen.getByRole("button", { name: "Import" }));
    expect(
      await screen.findByText("Imported 4 notes and 2 attachments into Restored archive."),
    ).toBeInTheDocument();
    const importCall = calls.find((call) => call.url.startsWith("/api/backend/v1/import/zip"));
    expect(importCall).toBeTruthy();
    const parsed = new URL(importCall!.url, "http://localhost");
    expect(parsed.searchParams.get("name")).toBe("Restored archive");
    expect(parsed.searchParams.get("workspace_id")).toBeNull();
    expect(importCall!.init?.method).toBe("POST");
    expect(importCall!.init?.body).toBe(file);
    expect(new Headers(importCall!.init?.headers).get("content-type")).toBe(
      "application/zip",
    );
  });

  it("imports a zip into an existing workspace chosen from the user's workspaces", async () => {
    const calls: Array<{ url: string; init?: RequestInit }> = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        calls.push({ url, init });
        if (url === "/api/backend/v1/me") return json(me);
        if (url.startsWith("/api/backend/v1/import/zip")) {
          return json({
            workspace_id: "ws-2",
            workspace_name: "Work",
            created_workspace: false,
            notes_imported: 1,
            attachments_imported: 0,
            spaces_created: 0,
          });
        }
        return json({ detail: "not mocked" }, 404);
      }),
    );
    const user = userEvent.setup();
    renderPanel();
    const target = await screen.findByLabelText("Import into");
    expect(screen.queryByRole("option", { name: "Read only" })).not.toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole("option", { name: "Work" })).toBeInTheDocument(),
    );
    await user.selectOptions(target, "ws-2");
    await user.upload(
      screen.getByLabelText("Export ZIP file"),
      new File(["PKZIP"], "backup.zip", { type: "application/zip" }),
    );
    await user.click(screen.getByRole("button", { name: "Import" }));
    expect(
      await screen.findByText("Imported 1 notes and 0 attachments into Work."),
    ).toBeInTheDocument();
    const importCall = calls.find((call) => call.url.startsWith("/api/backend/v1/import/zip"));
    const parsed = new URL(importCall!.url, "http://localhost");
    expect(parsed.searchParams.get("workspace_id")).toBe("ws-2");
    expect(parsed.searchParams.get("name")).toBeNull();
  });

  it("shows the API problem detail when import fails and hides export for viewers", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url === "/api/backend/v1/me") return json(me);
        if (url.startsWith("/api/backend/v1/import/zip")) {
          return json(
            {
              type: "urn:secondbrain:problem:invalid-export",
              title: "Invalid export",
              status: 422,
              detail: "The uploaded file is not a valid export archive",
            },
            422,
          );
        }
        return json({ detail: "not mocked" }, 404);
      }),
    );
    const user = userEvent.setup();
    renderPanel({ ...currentWorkspace, role: "viewer" });
    expect(
      await screen.findByRole("link", { name: "Export all my data" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Export this workspace" }),
    ).not.toBeInTheDocument();
    await user.upload(
      screen.getByLabelText("Export ZIP file"),
      new File(["bad"], "bad.zip", { type: "application/zip" }),
    );
    await user.click(screen.getByRole("button", { name: "Import" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The uploaded file is not a valid export archive",
    );
  });
});

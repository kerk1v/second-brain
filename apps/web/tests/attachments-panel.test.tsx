import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AttachmentsPanel } from "@/components/attachments-panel";
import { I18nProvider } from "@/lib/i18n";
import type { Attachment, Workspace } from "@/lib/types";

const workspace: Workspace = { id: "ws-1", slug: "personal", name: "Personal", role: "owner" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const readyAttachment: Attachment = {
  id: "att-1",
  document_id: "doc-1",
  filename: "photo.png",
  content_type: "image/png",
  size_bytes: 1234,
  status: "ready",
  sha256: null,
  created_at: "2026-12-18T10:00:00Z",
  download_url: "https://silo-api.test/download",
  preview_url: "https://silo-api.test/preview",
};

function renderPanel() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en">
        <AttachmentsPanel userId="user-1" workspace={workspace} documentId="doc-1" />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("AttachmentsPanel", () => {
  it("uploads through presign, direct PUT and confirm, then lists the attachment", async () => {
    let uploaded = false;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/attachments?document_id=doc-1") && method === "GET") {
        return json(uploaded ? [readyAttachment] : []);
      }
      if (url.endsWith("/attachments/presign") && method === "POST") {
        return json(
          {
            attachment_id: "att-1",
            upload_url: "https://silo-api.spainip.es/tenant/ws-1/attachments/att-1/original/photo.png?sig=1",
            headers: { "Content-Type": "image/png" },
            expires_in: 600,
          },
          201,
        );
      }
      if (url.startsWith("https://silo-api.spainip.es/") && method === "PUT") {
        uploaded = true;
        return new Response("", { status: 200 });
      }
      if (url.endsWith("/attachments/att-1/confirm") && method === "POST") {
        return json(readyAttachment);
      }
      return json({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderPanel();

    expect(await screen.findByText("No attachments yet.")).toBeInTheDocument();
    const file = new File(["fake-png"], "photo.png", { type: "image/png" });
    await user.upload(screen.getByLabelText("Upload file"), file);

    expect(await screen.findByText("photo.png")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download" })).toHaveAttribute(
      "href",
      "https://silo-api.test/download",
    );
    expect(screen.getByRole("img", { name: "photo.png" })).toHaveAttribute(
      "src",
      "https://silo-api.test/preview",
    );

    const presignCall = fetchMock.mock.calls.find((call) => String(call[0]).endsWith("/attachments/presign"));
    const presignBody = JSON.parse((presignCall?.[1] as RequestInit).body as string);
    expect(presignBody).toMatchObject({
      filename: "photo.png",
      content_type: "image/png",
      document_id: "doc-1",
    });
    expect(fetchMock).toHaveBeenCalledWith(
      "https://silo-api.spainip.es/tenant/ws-1/attachments/att-1/original/photo.png?sig=1",
      expect.objectContaining({
        method: "PUT",
        headers: { "Content-Type": "image/png" },
      }),
    );
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          (call) =>
            String(call[0]).endsWith("/attachments/att-1/confirm") &&
            (call[1] as RequestInit | undefined)?.method === "POST",
        ),
      ).toBe(true),
    );
  });

  it("rejects files over 100 MB before calling the API", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json([]));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderPanel();
    await screen.findByText("No attachments yet.");
    const big = new File(["x"], "big.pdf", { type: "application/pdf" });
    Object.defineProperty(big, "size", { value: 100 * 1024 * 1024 + 1 });
    await user.upload(screen.getByLabelText("Upload file"), big);
    expect(await screen.findByRole("alert")).toHaveTextContent("100 MB or smaller");
    expect(fetchMock.mock.calls.filter((call) => String(call[0]).includes("/presign"))).toHaveLength(0);
  });
});

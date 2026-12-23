import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ImageUploadError,
  attachmentContentUrl,
  attachmentDownloadUrl,
  attachmentFilesFrom,
  isAllowedAttachmentFile,
  isInlineImageFile,
  isSupportedImageFile,
  resolveAttachmentContentType,
  uploadAttachment,
  uploadImageAttachment,
} from "@/lib/attachments";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("attachment image upload", () => {
  it("uploads through presign, direct PUT and confirm", async () => {
    const presign = {
      attachment_id: "att-1",
      upload_url: "https://silo.test/put/att-1",
      headers: { "Content-Type": "image/png" },
      expires_in: 600,
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/attachments/presign") && method === "POST") {
        return jsonResponse(presign, 201);
      }
      if (url === presign.upload_url && method === "PUT") {
        return new Response(null, { status: 200 });
      }
      if (url.endsWith("/attachments/att-1/confirm") && method === "POST") {
        return jsonResponse({ id: "att-1", status: "ready" });
      }
      return jsonResponse({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const file = new File([new Uint8Array([1, 2, 3])], "photo.png", { type: "image/png" });

    const result = await uploadImageAttachment("ws-1", "doc-1", file);
    expect(result).toEqual({ attachmentId: "att-1", filename: "photo.png" });
    const calls = fetchMock.mock.calls;
    expect(calls).toHaveLength(3);
    expect(String(calls[0][0])).toBe("/api/backend/v1/workspaces/ws-1/attachments/presign");
    expect(JSON.parse((calls[0][1] as RequestInit).body as string)).toEqual({
      filename: "photo.png",
      content_type: "image/png",
      size_bytes: 3,
      document_id: "doc-1",
    });
    expect(calls[1][0]).toBe(presign.upload_url);
    expect((calls[1][1] as RequestInit).method).toBe("PUT");
    expect((calls[1][1] as RequestInit).headers).toEqual(presign.headers);
    expect(String(calls[2][0])).toBe("/api/backend/v1/workspaces/ws-1/attachments/att-1/confirm");
  });

  it("rejects unsupported files before any request", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const svg = new File(["<svg/>"], "x.svg", { type: "image/svg+xml" });
    await expect(uploadImageAttachment("ws-1", "doc-1", svg)).rejects.toBeInstanceOf(
      ImageUploadError,
    );
    expect(fetchMock).not.toHaveBeenCalled();
    expect(isSupportedImageFile(svg)).toBe(false);
    expect(isSupportedImageFile(new File([], "a.jpg", { type: "image/jpeg" }))).toBe(true);
  });

  it("fails when both the direct PUT and the API fallback fail, without confirming", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/attachments/presign")) {
        return jsonResponse(
          {
            attachment_id: "att-2",
            upload_url: "https://silo.test/put/att-2",
            headers: {},
            expires_in: 600,
          },
          201,
        );
      }
      if (url === "https://silo.test/put/att-2" && (init?.method ?? "GET") === "PUT") {
        return new Response("nope", { status: 503 });
      }
      if (url.endsWith("/attachments/att-2/content") && (init?.method ?? "GET") === "PUT") {
        return jsonResponse({ detail: "blocked" }, 502);
      }
      return jsonResponse({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const file = new File([new Uint8Array([1])], "p.png", { type: "image/png" });
    await expect(uploadImageAttachment("ws-1", "doc-1", file)).rejects.toMatchObject({
      code: "upload-failed",
    });
    expect(
      fetchMock.mock.calls.some((call) => String(call[0]).endsWith("/confirm")),
    ).toBe(false);
  });

  it("falls back to the authenticated API upload when the direct storage PUT is blocked (CORS)", async () => {
    const presign = {
      attachment_id: "att-cors",
      upload_url: "https://hel1.your-objectstorage.com/bucket/key?X-Amz-Signature=abc",
      headers: { "Content-Type": "image/png" },
      expires_in: 600,
    };
    const calls: Array<{ url: string; init?: RequestInit }> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      calls.push({ url, init });
      if (url.endsWith("/attachments/presign") && method === "POST") {
        return jsonResponse(presign, 201);
      }
      if (url === presign.upload_url && method === "PUT") {
        // What a browser throws when the bucket blocks cross-origin PUT.
        throw new TypeError("Failed to fetch");
      }
      if (
        url === "/api/backend/v1/workspaces/ws-1/attachments/att-cors/content" &&
        method === "PUT"
      ) {
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/attachments/att-cors/confirm") && method === "POST") {
        return jsonResponse({ id: "att-cors", status: "ready" });
      }
      return jsonResponse({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const file = new File([new Uint8Array([1, 2, 3])], "photo.png", { type: "image/png" });

    const result = await uploadAttachment("ws-1", "doc-1", file);
    expect(result).toEqual({
      attachmentId: "att-cors",
      filename: "photo.png",
      contentType: "image/png",
      sizeBytes: 3,
    });
    const fallbackIndex = calls.findIndex((call) =>
      call.url.endsWith("/attachments/att-cors/content"),
    );
    expect(fallbackIndex).toBeGreaterThan(0);
    const fallback = calls[fallbackIndex].init as RequestInit;
    expect(fallback.method).toBe("PUT");
    expect(fallback.headers).toEqual({ "content-type": "image/png" });
    expect(fallback.body).toBe(file);
    expect(
      calls.some((call) => call.url.endsWith("/attachments/att-cors/confirm")),
    ).toBe(true);
  });

  it("builds encoded content and download URLs", () => {
    expect(attachmentContentUrl("ws/1", "att 2")).toBe(
      "/api/backend/v1/workspaces/ws%2F1/attachments/att%202/content",
    );
    expect(attachmentDownloadUrl("ws/1", "att 2")).toBe(
      "/api/backend/v1/workspaces/ws%2F1/attachments/att%202/download",
    );
  });
});

describe("attachment upload for all allowed types", () => {
  it("resolves canonical content types from browser types or extensions", () => {
    expect(resolveAttachmentContentType(new File([], "main.py", { type: "" }))).toBe(
      "text/plain",
    );
    expect(
      resolveAttachmentContentType(new File([], "data.csv", { type: "application/vnd.ms-excel" })),
    ).toBe("text/csv");
    expect(
      resolveAttachmentContentType(new File([], "photo.heic", { type: "application/octet-stream" })),
    ).toBe("image/heic");
    expect(resolveAttachmentContentType(new File([], "bundle.zip", { type: "application/zip" }))).toBeNull();
    expect(resolveAttachmentContentType(new File([], "notes.rtf", { type: "" }))).toBe(
      "application/rtf",
    );
    expect(isAllowedAttachmentFile(new File([], "clip.mov", { type: "" }))).toBe(true);
    expect(isAllowedAttachmentFile(new File([], "tool.exe", { type: "" }))).toBe(false);
    expect(isInlineImageFile(new File([], "pic.webp", { type: "image/webp" }))).toBe(true);
    expect(isInlineImageFile(new File([], "logo.svg", { type: "image/svg+xml" }))).toBe(false);
    expect(isInlineImageFile(new File([], "page.html", { type: "text/html" }))).toBe(false);
  });

  it("extracts every allowed file from a drop and ignores unsupported ones", () => {
    const png = new File([], "a.png", { type: "image/png" });
    const pdf = new File([], "report.pdf", { type: "application/pdf" });
    const zip = new File([], "bundle.zip", { type: "application/zip" });
    const transfer = {
      files: [png, pdf, zip],
      items: [],
    } as unknown as DataTransfer;
    expect(attachmentFilesFrom(transfer)).toEqual([png, pdf]);
    expect(attachmentFilesFrom(null)).toEqual([]);
  });

  it("uploads a non-image file with the resolved content type", async () => {
    const presign = {
      attachment_id: "att-file",
      upload_url: "https://silo.test/put/att-file",
      headers: { "Content-Type": "text/plain" },
      expires_in: 600,
    };
    const calls: Array<[string, RequestInit | undefined]> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      calls.push([url, init]);
      if (url.endsWith("/attachments/presign") && method === "POST") {
        return jsonResponse(presign, 201);
      }
      if (url === presign.upload_url && method === "PUT") {
        return new Response(null, { status: 200 });
      }
      if (url.endsWith("/attachments/att-file/confirm") && method === "POST") {
        return jsonResponse({ id: "att-file" }, 200);
      }
      return jsonResponse({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const file = new File(["print(1)"], "main.py", { type: "" });
    const result = await uploadAttachment("ws-1", "doc-1", file);
    expect(result).toEqual({
      attachmentId: "att-file",
      filename: "main.py",
      contentType: "text/plain",
      sizeBytes: 8,
    });
    expect(JSON.parse(calls[0][1]?.body as string)).toEqual({
      filename: "main.py",
      content_type: "text/plain",
      size_bytes: 8,
      document_id: "doc-1",
    });
  });

  it("rejects unsupported files before any request", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    await expect(
      uploadAttachment("ws-1", "doc-1", new File(["x"], "bundle.zip", { type: "application/zip" })),
    ).rejects.toBeInstanceOf(ImageUploadError);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

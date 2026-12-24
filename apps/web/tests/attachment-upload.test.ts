import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ImageUploadError,
  attachmentContentUrl,
  attachmentDownloadUrl,
  attachmentFilesFrom,
  attachmentPreviewUrl,
  isAllowedAttachmentFile,
  isInlineImageFile,
  isInlineImageContentType,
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

describe("attachment upload through the API", () => {
  it("posts the file bytes to the API and returns the stored attachment", async () => {
    const calls: Array<{ url: string; init?: RequestInit }> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      calls.push({ url, init });
      if (url.startsWith("/api/backend/v1/workspaces/ws-1/attachments?") && method === "POST") {
        return jsonResponse(
          {
            id: "att-1",
            document_id: "doc-1",
            filename: "photo.png",
            content_type: "image/png",
            size_bytes: 3,
            status: "ready",
            created_at: "2026-12-23T10:00:00Z",
            has_preview: false,
          },
          201,
        );
      }
      return jsonResponse({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const file = new File([new Uint8Array([1, 2, 3])], "photo.png", { type: "image/png" });

    const result = await uploadImageAttachment("ws-1", "doc-1", file);
    expect(result).toEqual({ attachmentId: "att-1", filename: "photo.png" });
    expect(calls).toHaveLength(1);
    const { url, init } = calls[0];
    const parsed = new URL(url, "http://localhost");
    expect(parsed.pathname).toBe("/api/backend/v1/workspaces/ws-1/attachments");
    expect(parsed.searchParams.get("filename")).toBe("photo.png");
    expect(parsed.searchParams.get("document_id")).toBe("doc-1");
    expect(init?.method).toBe("POST");
    expect(init?.headers).toEqual({ "content-type": "image/png" });
    expect(init?.body).toBe(file);
    // The browser never receives a bucket URL.
    expect(url).not.toContain("http");
    for (const methodCall of fetchMock.mock.calls) {
      expect(String(methodCall[0])).not.toMatch(/your-objectstorage|silo-test|\.test\//);
    }
  });

  it("uploads a non-image file with the resolved content type and query metadata", async () => {
    const calls: Array<{ url: string; init?: RequestInit }> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push({ url, init });
      if (url.startsWith("/api/backend/v1/workspaces/ws-1/attachments?")) {
        return jsonResponse(
          {
            id: "att-file",
            filename: "main.py",
            content_type: "text/plain",
            size_bytes: 8,
            status: "ready",
            created_at: "2026-12-23T10:00:00Z",
          },
          201,
        );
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
    const parsed = new URL(calls[0].url, "http://localhost");
    expect(parsed.searchParams.get("filename")).toBe("main.py");
    expect(parsed.searchParams.get("document_id")).toBe("doc-1");
    expect(calls[0].init?.headers).toEqual({ "content-type": "text/plain" });
    expect(calls[0].init?.body).toBe(file);
  });

  it("sends accented and non-latin filenames encoded and keeps them intact", async () => {
    const calls: Array<{ url: string; init?: RequestInit }> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push({ url, init });
      if (url.startsWith("/api/backend/v1/workspaces/ws-1/attachments?")) {
        return jsonResponse(
          {
            id: "att-acc",
            filename: "Informe técnico — año.pdf",
            content_type: "application/pdf",
            size_bytes: 13,
            status: "ready",
            created_at: "2026-12-23T10:00:00Z",
          },
          201,
        );
      }
      return jsonResponse({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const name = "Informe técnico — año.pdf";
    const file = new File(["%PDF-1.4 tiny"], name, { type: "application/pdf" });
    const result = await uploadAttachment("ws-1", "doc-1", file);
    expect(result).toEqual({
      attachmentId: "att-acc",
      filename: name,
      contentType: "application/pdf",
      sizeBytes: 13,
    });
    const rawUrl = calls[0].url;
    expect(rawUrl).not.toContain(" ");
    expect(rawUrl).toContain("filename=Informe+t%C3%A9cnico+%E2%80%94+a%C3%B1o.pdf");
    const parsed = new URL(rawUrl, "http://localhost");
    expect(parsed.searchParams.get("filename")).toBe(name);
    expect(parsed.searchParams.get("document_id")).toBe("doc-1");
    expect(calls[0].init?.headers).toEqual({ "content-type": "application/pdf" });
  });

  it("reports unsupported files before any request", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const svg = new File(["<svg/>"], "x.svg", { type: "image/svg+xml" });
    await expect(uploadImageAttachment("ws-1", "doc-1", svg)).rejects.toBeInstanceOf(
      ImageUploadError,
    );
    await expect(
      uploadAttachment("ws-1", "doc-1", new File(["x"], "bundle.zip", { type: "application/zip" })),
    ).rejects.toMatchObject({ code: "unsupported-type" });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(isSupportedImageFile(svg)).toBe(false);
    expect(isSupportedImageFile(new File([], "a.jpg", { type: "image/jpeg" }))).toBe(true);
  });

  it("surfaces API errors and network failures as upload errors", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.startsWith("/api/backend/v1/workspaces/ws-1/attachments?")) {
        return jsonResponse(
          {
            type: "urn:secondbrain:problem:storage-quota-exceeded",
            title: "Quota",
            status: 409,
            detail: "Your workspaces have reached the storage quota",
          },
          409,
        );
      }
      return jsonResponse({ detail: "not mocked" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    const file = new File([new Uint8Array([1])], "p.png", { type: "image/png" });
    await expect(uploadAttachment("ws-1", "doc-1", file)).rejects.toMatchObject({
      code: "upload-failed",
      message: "Your workspaces have reached the storage quota",
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);

    const networkMock = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    });
    vi.stubGlobal("fetch", networkMock);
    await expect(uploadAttachment("ws-1", "doc-1", file)).rejects.toMatchObject({
      code: "network",
    });
  });

  it("maps malware rejection and scanner-unavailable errors to specific codes", async () => {
    const file = new File([new Uint8Array([1])], "report.pdf", { type: "application/pdf" });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          {
            type: "urn:secondbrain:problem:malware-detected",
            title: "Malware detected",
            status: 422,
            detail: "This file contains malware and was deleted.",
          },
          422,
        ),
      ),
    );
    await expect(uploadAttachment("ws-1", "doc-1", file)).rejects.toMatchObject({
      code: "malware-detected",
      message: "This file contains malware and was deleted.",
    });

    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          {
            type: "urn:secondbrain:problem:scanning-unavailable",
            title: "Scanning unavailable",
            status: 503,
            detail: "Virus scanning is unavailable. The file was not saved; try again later.",
          },
          503,
        ),
      ),
    );
    await expect(uploadAttachment("ws-1", "doc-1", file)).rejects.toMatchObject({
      code: "scanner-unavailable",
    });
  });

  it("builds encoded API proxy URLs and inline image checks", () => {
    expect(attachmentContentUrl("ws/1", "att 2")).toBe(
      "/api/backend/v1/workspaces/ws%2F1/attachments/att%202/content",
    );
    expect(attachmentDownloadUrl("ws/1", "att 2")).toBe(
      "/api/backend/v1/workspaces/ws%2F1/attachments/att%202/download",
    );
    expect(attachmentPreviewUrl("ws/1", "att 2")).toBe(
      "/api/backend/v1/workspaces/ws%2F1/attachments/att%202/preview",
    );
    expect(isInlineImageContentType("image/png")).toBe(true);
    expect(isInlineImageContentType("image/heic")).toBe(false);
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
});

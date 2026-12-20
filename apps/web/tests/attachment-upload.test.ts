import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ImageUploadError,
  attachmentContentUrl,
  imageFilesFrom,
  isSupportedImageFile,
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

  it("fails on a non-OK PUT without confirming", async () => {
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

  it("builds encoded content URLs and extracts image files", () => {
    expect(attachmentContentUrl("ws/1", "att 2")).toBe(
      "/api/backend/v1/workspaces/ws%2F1/attachments/att%202/content",
    );
    const png = new File([], "a.png", { type: "image/png" });
    const txt = new File([], "a.txt", { type: "text/plain" });
    const transfer = {
      files: [png, txt],
      items: [],
    } as unknown as DataTransfer;
    expect(imageFilesFrom(transfer)).toEqual([png]);
    expect(imageFilesFrom(null)).toEqual([]);
  });
});

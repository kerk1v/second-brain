import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/server", () => ({
  API_BASE_URL: "http://api.internal:8000",
  getServerToken: async () => "token-123",
}));

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("backend proxy route", () => {
  it("forwards attachment download headers from the API", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response("data", {
          status: 200,
          headers: {
            "content-type": "application/octet-stream",
            "content-disposition": 'attachment; filename="logo.svg"',
            "x-content-type-options": "nosniff",
            "content-security-policy": "sandbox",
          },
        }),
      ),
    );
    vi.resetModules();
    const { GET } = await import("@/app/api/backend/[...path]/route");
    const path = ["v1", "workspaces", "ws-1", "attachments", "att-1", "download"];
    const response = await GET(
      new NextRequest("http://localhost/api/backend/v1/workspaces/ws-1/attachments/att-1/download"),
      { params: Promise.resolve({ path }) } as never,
    );
    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toBe("application/octet-stream");
    expect(response.headers.get("content-disposition")).toBe(
      'attachment; filename="logo.svg"',
    );
    expect(response.headers.get("x-content-type-options")).toBe("nosniff");
    expect(response.headers.get("content-security-policy")).toBe("sandbox");
  });

  it("forwards attachment upload bytes and metadata to the API", async () => {
    const upstreamCalls: Array<{ url: string; init?: RequestInit }> = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        upstreamCalls.push({ url: String(input), init });
        return new Response(JSON.stringify({ id: "att-1", status: "ready" }), {
          status: 201,
          headers: { "content-type": "application/json" },
        });
      }),
    );
    vi.resetModules();
    const { POST } = await import("@/app/api/backend/[...path]/route");
    const path = ["v1", "workspaces", "ws-1", "attachments"];
    const bytes = new Uint8Array([1, 2, 3, 4]);
    const response = await POST(
      new NextRequest(
        "http://localhost/api/backend/v1/workspaces/ws-1/attachments?filename=photo.png&document_id=doc-1",
        {
          method: "POST",
          headers: { "content-type": "image/png" },
          body: bytes,
        },
      ),
      { params: Promise.resolve({ path }) } as never,
    );
    expect(response.status).toBe(201);
    expect(upstreamCalls).toHaveLength(1);
    expect(upstreamCalls[0].url).toBe(
      "http://api.internal:8000/v1/workspaces/ws-1/attachments?filename=photo.png&document_id=doc-1",
    );
    const upstreamInit = upstreamCalls[0].init as RequestInit;
    expect(upstreamInit.method).toBe("POST");
    const forwarded = new Headers(upstreamInit.headers);
    expect(forwarded.get("content-type")).toBe("image/png");
    expect(forwarded.get("authorization")).toBe("Bearer token-123");
    expect(Array.from(new Uint8Array(upstreamInit.body as ArrayBuffer))).toEqual([1, 2, 3, 4]);
  });
});

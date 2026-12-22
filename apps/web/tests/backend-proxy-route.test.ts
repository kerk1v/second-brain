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
});

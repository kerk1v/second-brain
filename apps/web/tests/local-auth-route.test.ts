import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/server", () => ({
  API_BASE_URL: "http://api.internal:8000",
  SESSION_COOKIE: "sb_session",
  getServerToken: vi.fn(async () => "cookie-token" as string | null),
}));

import { getServerToken } from "@/lib/server";

const env = process.env;

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

async function callRoute(action: string, body: unknown, mode: string) {
  process.env = { ...env, AUTH_MODE: mode };
  vi.resetModules();
  const { POST } = await import("@/app/api/auth/local/[action]/route");
  const request = new Request(`http://localhost/api/auth/local/${action}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  return POST(request as never, { params: Promise.resolve({ action }) } as never);
}

beforeEach(() => {
  vi.restoreAllMocks();
});

afterEach(() => {
  process.env = env;
  vi.unstubAllGlobals();
});

describe("POST /api/auth/local/[action]", () => {
  it("logs in, forwards the body and sets the session cookie", async () => {
    const fetchMock = vi.fn(async () =>
      jsonResponse({
        access_token: "session-token-123",
        expires_in: 3600,
        user: { id: "u-1", email: "a@example.test", display_name: "A" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const response = await callRoute("login", { email: "a@example.test", password: "pw" }, "local");
    expect(response.status).toBe(200);
    const upstream = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(upstream[0]).toBe("http://api.internal:8000/v1/auth/login");
    expect(JSON.parse(upstream[1].body as string)).toEqual({
      email: "a@example.test",
      password: "pw",
    });
    expect(response.headers.get("set-cookie")).toContain("sb_session=session-token-123");
    expect(await response.json()).toEqual({
      user: { id: "u-1", email: "a@example.test", display_name: "A" },
    });
  });

  it("relays password flows without a session cookie", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ status: "sent" }));
    vi.stubGlobal("fetch", fetchMock);
    const response = await callRoute(
      "forgot-password",
      { email: "a@example.test" },
      "local",
    );
    expect(response.status).toBe(200);
    const upstream = fetchMock.mock.calls[0] as unknown as [string];
    expect(upstream[0]).toBe("http://api.internal:8000/v1/auth/forgot-password");
    expect(response.headers.get("set-cookie")).toBeNull();
    expect(await response.json()).toEqual({ status: "sent" });
  });

  it("forwards the session token for password changes and refreshes the cookie", async () => {
    vi.mocked(getServerToken).mockResolvedValueOnce("cookie-token");
    const fetchMock = vi.fn(async () =>
      jsonResponse({
        access_token: "fresh-session-token",
        expires_in: 3600,
        user: { id: "u-1", email: "a@example.test", display_name: "A" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const response = await callRoute(
      "change-password",
      { current_password: "old-password-1", new_password: "new-password-2" },
      "local",
    );
    expect(response.status).toBe(200);
    const upstream = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(upstream[0]).toBe("http://api.internal:8000/v1/auth/change-password");
    expect((upstream[1].headers as Record<string, string>).authorization).toBe(
      "Bearer cookie-token",
    );
    expect(JSON.parse(upstream[1].body as string)).toEqual({
      current_password: "old-password-1",
      new_password: "new-password-2",
    });
    expect(response.headers.get("set-cookie")).toContain("sb_session=fresh-session-token");
  });

  it("rejects a password change without a session before calling the API", async () => {
    vi.mocked(getServerToken).mockResolvedValueOnce(null);
    const fetchMock = vi.fn(async () => jsonResponse({}, 200));
    vi.stubGlobal("fetch", fetchMock);
    const response = await callRoute(
      "change-password",
      { current_password: "old-password-1", new_password: "new-password-2" },
      "local",
    );
    expect(response.status).toBe(401);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("relays upstream errors and rejects unknown actions or non-local modes", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          {
            type: "urn:secondbrain:problem:invalid-credentials",
            title: "Invalid credentials",
            status: 401,
            detail: "Wrong email or password",
          },
          401,
        ),
      ),
    );
    const failed = await callRoute("login", { email: "a@example.test", password: "bad" }, "local");
    expect(failed.status).toBe(401);
    expect((await failed.json()).detail).toBe("Wrong email or password");

    const unknown = await callRoute("nope", {}, "local");
    expect(unknown.status).toBe(404);
    const disabled = await callRoute("login", { email: "a@example.test", password: "pw" }, "dev");
    expect(disabled.status).toBe(404);
  });
});

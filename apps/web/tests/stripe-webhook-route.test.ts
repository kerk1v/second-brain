import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/server", () => ({
  API_BASE_URL: "http://api.internal:8000",
}));

import { POST } from "@/app/api/webhooks/stripe/route";

function request(body: string, signature: string | null): Request {
  const headers = new Headers({ "content-type": "application/json" });
  if (signature) headers.set("stripe-signature", signature);
  return new Request("http://localhost/api/webhooks/stripe", {
    method: "POST",
    headers,
    body,
  });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("POST /api/webhooks/stripe", () => {
  it("forwards the raw body and signature to the API without user auth", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ received: true }), {
      status: 200,
      headers: { "content-type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchMock);
    const body = '{"id":"evt_1","type":"checkout.session.completed"}';
    const response = await POST(request(body, "t=1,v1=abc") as never);
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ received: true });
    const call = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(call[0]).toBe("http://api.internal:8000/v1/webhooks/stripe");
    expect((call[1].headers as Record<string, string>)["stripe-signature"]).toBe("t=1,v1=abc");
    expect((call[1].headers as Record<string, string>).authorization).toBeUndefined();
    expect(new TextDecoder().decode(call[1].body as ArrayBuffer)).toBe(body);
  });

  it("rejects requests without a signature and relays API errors", async () => {
    const fetchMock = vi.fn(async () => new Response(
      JSON.stringify({ type: "urn:secondbrain:problem:invalid-signature", detail: "bad" }),
      { status: 400, headers: { "content-type": "application/json" } },
    ));
    vi.stubGlobal("fetch", fetchMock);
    const missing = await POST(request("{}", null) as never);
    expect(missing.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();

    const relayed = await POST(request("{}", "t=1,v1=bad") as never);
    expect(relayed.status).toBe(400);
    expect((await relayed.json()).type).toContain("invalid-signature");
  });
});

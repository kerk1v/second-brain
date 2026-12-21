import { NextResponse, type NextRequest } from "next/server";
import { API_BASE_URL } from "@/lib/server";

export const dynamic = "force-dynamic";

function problem(status: number, code: string, detail: string) {
  return NextResponse.json(
    {
      type: `urn:secondbrain:problem:${code}`,
      title: code.replace(/-/g, " "),
      status,
      detail,
    },
    { status, headers: { "content-type": "application/problem+json" } },
  );
}

export async function POST(request: NextRequest) {
  const signature = request.headers.get("stripe-signature");
  if (!signature) {
    return problem(400, "invalid-signature", "Missing Stripe signature");
  }
  let payload: ArrayBuffer;
  try {
    payload = await request.arrayBuffer();
  } catch {
    return problem(400, "invalid-webhook", "Could not read webhook body");
  }
  let upstream: Response;
  try {
    upstream = await fetch(`${API_BASE_URL}/v1/webhooks/stripe`, {
      method: "POST",
      headers: {
        "content-type": request.headers.get("content-type") ?? "application/json",
        "stripe-signature": signature,
      },
      body: payload,
      cache: "no-store",
    });
  } catch {
    return problem(503, "upstream-unavailable", "The API is not reachable. Try again.");
  }
  const text = await upstream.text();
  return new NextResponse(text, {
    status: upstream.status,
    headers: {
      "content-type": upstream.headers.get("content-type") ?? "application/json",
    },
  });
}

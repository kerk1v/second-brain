import { NextResponse } from "next/server";
import { getAuthMode } from "@/lib/auth-mode";
import { API_BASE_URL, SESSION_COOKIE } from "@/lib/server";

export const dynamic = "force-dynamic";

interface DevSessionPayload {
  access_token: string;
  user: { id: string; email: string; display_name: string };
}

export async function POST(request: Request) {
  if (getAuthMode() !== "dev") {
    return NextResponse.json(
      {
        type: "urn:secondbrain:problem:not-found",
        title: "Dev auth is not enabled",
        status: 404,
        detail: "Dev auth is not enabled",
      },
      { status: 404, headers: { "content-type": "application/problem+json" } },
    );
  }
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      {
        type: "urn:secondbrain:problem:validation-error",
        title: "Validation failed",
        status: 422,
        detail: "Invalid JSON body",
      },
      { status: 422, headers: { "content-type": "application/problem+json" } },
    );
  }
  let upstream: Response;
  try {
    upstream = await fetch(`${API_BASE_URL}/v1/dev/session`, {
      method: "POST",
      headers: { "content-type": "application/json", accept: "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(
      {
        type: "urn:secondbrain:problem:upstream-unavailable",
        title: "API unavailable",
        status: 503,
        detail: "The API is not reachable. Try again.",
      },
      { status: 503, headers: { "content-type": "application/problem+json" } },
    );
  }
  const text = await upstream.text();
  if (!upstream.ok) {
    return new NextResponse(text, {
      status: upstream.status,
      headers: {
        "content-type": upstream.headers.get("content-type") ?? "application/problem+json",
      },
    });
  }
  const payload = JSON.parse(text) as DevSessionPayload;
  const response = NextResponse.json({ user: payload.user });
  response.cookies.set(SESSION_COOKIE, payload.access_token, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: 8 * 3600,
  });
  return response;
}

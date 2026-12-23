import { NextResponse, type NextRequest } from "next/server";
import { getAuthMode } from "@/lib/auth-mode";
import { API_BASE_URL, getServerToken, SESSION_COOKIE } from "@/lib/server";

export const dynamic = "force-dynamic";

interface LocalAction {
  path: string;
  session: boolean;
  auth?: boolean;
}

const AUTH_BASE = "/v1/auth";

const ACTIONS: Record<string, LocalAction> = {
  register: { path: `${AUTH_BASE}/register`, session: true },
  login: { path: `${AUTH_BASE}/login`, session: true },
  "forgot-password": { path: "/v1/auth/forgot-password", session: false },
  "reset-password": { path: "/v1/auth/reset-password", session: false },
  "change-password": {
    path: `${AUTH_BASE}/change-password`,
    session: true,
    auth: true,
  },
  "verify-email": { path: `${AUTH_BASE}/verify-email`, session: false },
};

function problem(status: number, code: string, detail: string): NextResponse {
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

interface RouteContext {
  params: Promise<{ action: string }>;
}

export async function POST(request: NextRequest, context: RouteContext) {
  if (getAuthMode() !== "local") {
    return problem(404, "not-found", "Local auth is not enabled");
  }
  const { action } = await context.params;
  const target = ACTIONS[action];
  if (!target) {
    return problem(404, "not-found", "Unknown auth action");
  }
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return problem(422, "validation-error", "Invalid JSON body");
  }
  const headers: Record<string, string> = {
    "content-type": "application/json",
    accept: "application/json",
  };
  if (target.auth) {
    const token = await getServerToken();
    if (!token) {
      return problem(401, "unauthorized", "Sign in to continue");
    }
    headers.authorization = `Bearer ${token}`;
  }
  let upstream: Response;
  try {
    upstream = await fetch(`${API_BASE_URL}${target.path}`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    return problem(503, "upstream-unavailable", "The API is not reachable. Try again.");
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
  const payload = JSON.parse(text) as {
    access_token?: string;
    expires_in?: number;
    user?: unknown;
    status?: string;
  };
  if (!target.session) {
    return NextResponse.json(payload);
  }
  const response = NextResponse.json({ user: payload.user });
  if (payload.access_token) {
    response.cookies.set(SESSION_COOKIE, payload.access_token, {
      httpOnly: true,
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production",
      path: "/",
      maxAge: payload.expires_in ?? 8 * 3600,
    });
  }
  return response;
}

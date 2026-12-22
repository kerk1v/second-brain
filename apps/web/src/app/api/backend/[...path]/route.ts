import { NextResponse, type NextRequest } from "next/server";
import { API_BASE_URL, getServerToken } from "@/lib/server";

export const dynamic = "force-dynamic";

const ALLOWED_PREFIX = "/v1/";
const FORWARDED_REQUEST_HEADERS = ["content-type", "accept", "idempotency-key"];

interface RouteContext {
  params: Promise<{ path: string[] }>;
}

function problem(status: number, code: string, title: string, detail: string) {
  return NextResponse.json(
    {
      type: `urn:secondbrain:problem:${code}`,
      title,
      status,
      detail,
    },
    { status, headers: { "content-type": "application/problem+json" } },
  );
}

async function proxy(request: NextRequest, context: RouteContext): Promise<Response> {
  const { path } = await context.params;
  const joined = `/${path.join("/")}`;
  if (!joined.startsWith(ALLOWED_PREFIX) || joined.includes("..")) {
    return problem(404, "not-found", "Not found", "Unknown endpoint");
  }
  const token = await getServerToken();
  if (!token) {
    return problem(401, "unauthorized", "Unauthorized", "Sign in to continue");
  }
  const search = request.nextUrl.search;
  const headers = new Headers();
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  headers.set("authorization", `Bearer ${token}`);

  const method = request.method.toUpperCase();
  const hasBody = method !== "GET" && method !== "HEAD";
  let upstream: Response;
  try {
    upstream = await fetch(`${API_BASE_URL}${joined}${search}`, {
      method,
      headers,
      body: hasBody ? await request.arrayBuffer() : undefined,
      cache: "no-store",
      redirect: "manual",
    });
  } catch {
    return problem(
      503,
      "upstream-unavailable",
      "API unavailable",
      "The API is not reachable. Try again.",
    );
  }
  const body = await upstream.arrayBuffer();
  const responseHeaders = new Headers();
  const contentType = upstream.headers.get("content-type");
  if (contentType) responseHeaders.set("content-type", contentType);
  const requestId = upstream.headers.get("x-request-id");
  if (requestId) responseHeaders.set("x-request-id", requestId);
  for (const name of [
    "content-disposition",
    "x-content-type-options",
    "content-security-policy",
  ]) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  return new NextResponse(upstream.status === 204 ? null : body, {
    status: upstream.status,
    headers: responseHeaders,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PATCH = proxy;
export const PUT = proxy;
export const DELETE = proxy;

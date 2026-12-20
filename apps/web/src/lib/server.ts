import "server-only";

import { cookies } from "next/headers";
import { getAuthMode } from "@/lib/auth-mode";

export const SESSION_COOKIE = "sb_session";

export const API_BASE_URL =
  process.env.API_BASE_URL ?? "http://localhost:8000";

export const CLERK_JWT_TEMPLATE =
  process.env.CLERK_JWT_TEMPLATE ?? "second-brain-api";

export async function getDevToken(): Promise<string | null> {
  const store = await cookies();
  return store.get(SESSION_COOKIE)?.value ?? null;
}

export async function getServerToken(): Promise<string | null> {
  if (getAuthMode() === "clerk") {
    try {
      const { auth } = await import("@clerk/nextjs/server");
      const { userId, getToken } = await auth();
      if (!userId) return null;
      return await getToken({ template: CLERK_JWT_TEMPLATE });
    } catch {
      return null;
    }
  }
  return getDevToken();
}

export async function isAuthenticatedServer(): Promise<boolean> {
  return Boolean(await getServerToken());
}

export async function apiServerFetch(
  path: string,
  init: RequestInit = {},
  token?: string | null,
): Promise<Response> {
  const bearer = token === undefined ? await getServerToken() : token;
  return fetch(`${API_BASE_URL}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      accept: "application/json",
      ...(bearer ? { authorization: `Bearer ${bearer}` } : {}),
      ...(init.headers ?? {}),
    },
  });
}

export async function getMeServer(): Promise<import("@/lib/types").MeResponse | null> {
  try {
    const response = await apiServerFetch("/v1/me");
    if (!response.ok) return null;
    return (await response.json()) as import("@/lib/types").MeResponse;
  } catch {
    return null;
  }
}

export async function getWorkspaceThemeServer(
  workspaceId: string,
): Promise<import("@/lib/themes").ThemeId> {
  const { DEFAULT_THEME, resolveTheme } = await import("@/lib/themes");
  try {
    const response = await apiServerFetch(
      `/v1/workspaces/${encodeURIComponent(workspaceId)}/preferences`,
    );
    if (!response.ok) return DEFAULT_THEME;
    const body = (await response.json()) as { theme?: unknown };
    return resolveTheme(body.theme);
  } catch {
    return DEFAULT_THEME;
  }
}

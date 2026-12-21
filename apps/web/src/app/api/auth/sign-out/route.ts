import { NextResponse } from "next/server";
import { getAuthMode } from "@/lib/auth-mode";
import { SESSION_COOKIE } from "@/lib/server";

export const dynamic = "force-dynamic";

export async function POST() {
  const response = NextResponse.json({ status: "signed-out" });
  if (getAuthMode() !== "clerk") {
    response.cookies.set(SESSION_COOKIE, "", {
      httpOnly: true,
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production",
      path: "/",
      maxAge: 0,
    });
  }
  return response;
}

export type AuthMode = "dev" | "clerk" | "local";

export function getAuthMode(): AuthMode {
  const mode = process.env.AUTH_MODE ?? process.env.NEXT_PUBLIC_AUTH_MODE;
  if (mode === "clerk" || mode === "local") return mode;
  return "dev";
}

export function isClerkEnabled(): boolean {
  return (
    getAuthMode() === "clerk" &&
    Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY)
  );
}

export type AuthMode = "dev" | "clerk";

export function getAuthMode(): AuthMode {
  return process.env.AUTH_MODE === "clerk" ||
    process.env.NEXT_PUBLIC_AUTH_MODE === "clerk"
    ? "clerk"
    : "dev";
}

export function isClerkEnabled(): boolean {
  return (
    getAuthMode() === "clerk" &&
    Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY)
  );
}

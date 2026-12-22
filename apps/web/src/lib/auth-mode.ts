export type AuthMode = "dev" | "local";

export function getAuthMode(): AuthMode {
  const mode = process.env.AUTH_MODE ?? process.env.NEXT_PUBLIC_AUTH_MODE;
  return mode === "local" ? "local" : "dev";
}

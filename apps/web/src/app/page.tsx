import { redirect } from "next/navigation";
import { isAuthenticatedServer } from "@/lib/server";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  if (await isAuthenticatedServer()) {
    redirect("/app");
  }
  redirect("/sign-in");
}

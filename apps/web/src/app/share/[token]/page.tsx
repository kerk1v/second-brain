import type { Metadata } from "next";
import { SharedNoteView } from "@/components/shared-note-view";
import { API_BASE_URL } from "@/lib/server";
import type { SharedDocument } from "@/lib/types";

export const dynamic = "force-dynamic";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ token: string }>;
}): Promise<Metadata> {
  const { token } = await params;
  return { title: "Shared note · Second Brain", description: `Shared note ${token.slice(0, 6)}…` };
}

export default async function SharedNotePage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;
  let document: SharedDocument | null = null;
  try {
    const response = await fetch(
      `${API_BASE_URL}/v1/share/${encodeURIComponent(token)}`,
      { cache: "no-store" },
    );
    if (response.ok) {
      document = (await response.json()) as SharedDocument;
    }
  } catch {
    document = null;
  }
  return <SharedNoteView document={document} />;
}

import { ShareCapture } from "@/components/share-capture";

export const dynamic = "force-dynamic";

interface CapturePageProps {
  searchParams: Promise<{ title?: string; text?: string; url?: string }>;
}

export default async function CapturePage({ searchParams }: CapturePageProps) {
  const params = await searchParams;
  return (
    <main className="mx-auto max-w-lg px-4 py-10">
      <ShareCapture
        initialTitle={params.title ?? ""}
        initialText={params.text ?? ""}
        initialUrl={params.url ?? ""}
      />
    </main>
  );
}

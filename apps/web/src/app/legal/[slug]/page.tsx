import { notFound } from "next/navigation";
import { LegalDocumentView } from "@/components/legal-pages";
import { isLegalSlug, LEGAL_SLUGS } from "@/lib/legal";

export const dynamic = "force-dynamic";

export function generateStaticParams() {
  return LEGAL_SLUGS.map((slug) => ({ slug }));
}

export default async function LegalDocumentPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  if (!isLegalSlug(slug)) notFound();
  return <LegalDocumentView slug={slug} />;
}

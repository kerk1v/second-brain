import { notFound } from "next/navigation";
import { cookies } from "next/headers";
import { MockupFrame } from "@/components/mockups/mockup-frame";
import { getMockupMeta, MOCKUPS, MOCKUP_CHOICE_COOKIE } from "@/components/mockups/mockup-meta";
import { VariantCommandDeck } from "@/components/mockups/variant-command-deck";
import { VariantQuietRail } from "@/components/mockups/variant-quiet-rail";
import { VariantSpotlight } from "@/components/mockups/variant-spotlight";
import { VariantTriageDesk } from "@/components/mockups/variant-triage-desk";

export const dynamic = "force-dynamic";

const VARIANTS = {
  "quiet-rail": VariantQuietRail,
  spotlight: VariantSpotlight,
  "command-deck": VariantCommandDeck,
  "triage-desk": VariantTriageDesk,
} as const;

type VariantId = keyof typeof VARIANTS;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ variant: string }>;
}) {
  const { variant } = await params;
  const meta = getMockupMeta(variant);
  return { title: meta ? `${meta.name} mockup · Second Brain` : "Mockup · Second Brain" };
}

export default async function MockupVariantPage({
  params,
}: {
  params: Promise<{ variant: string }>;
}) {
  const { variant } = await params;
  if (!(variant in VARIANTS)) notFound();
  const meta = getMockupMeta(variant);
  if (!meta) notFound();
  const store = await cookies();
  const raw = store.get(MOCKUP_CHOICE_COOKIE)?.value;
  let choice: string | null = null;
  try {
    choice = raw ? decodeURIComponent(raw) : null;
  } catch {
    choice = null;
  }
  if (choice && !MOCKUPS.some((item) => item.id === choice)) choice = null;
  const Component = VARIANTS[variant as VariantId];
  return (
    <MockupFrame meta={meta} selected={choice === variant}>
      <Component />
    </MockupFrame>
  );
}

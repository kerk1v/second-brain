import { en, type MessageKey } from "@/lib/messages/en";

type Translate = (key: MessageKey, vars?: Record<string, string | number>) => string;

function hasKey(key: string): key is MessageKey {
  return Object.prototype.hasOwnProperty.call(en, key);
}

export function planLabel(t: Translate, planId: string, fallback: string): string {
  const key = `plan.${planId}.label`;
  return hasKey(key) ? t(key) : fallback;
}

export function planDescription(
  t: Translate,
  planId: string,
  fallback: string,
): string {
  const key = `plan.${planId}.description`;
  return hasKey(key) ? t(key) : fallback;
}

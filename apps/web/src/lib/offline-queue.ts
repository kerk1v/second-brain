export interface QueuedCapture {
  id: string;
  workspaceId: string;
  userId: string;
  text: string;
  title?: string;
  tagNames?: string[];
  sourceUrl?: string;
  spaceId?: string | null;
  createdAt: string;
}

const QUEUE_KEY = "sb_capture_queue";
const QUEUE_EVENT = "sb-queue-change";

function isClient(): boolean {
  return typeof window !== "undefined";
}

export function readQueue(): QueuedCapture[] {
  if (!isClient()) return [];
  try {
    const raw = window.localStorage.getItem(QUEUE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (item): item is QueuedCapture =>
        Boolean(item) &&
        typeof item === "object" &&
        typeof (item as QueuedCapture).id === "string" &&
        typeof (item as QueuedCapture).text === "string" &&
        typeof (item as QueuedCapture).workspaceId === "string",
    );
  } catch {
    return [];
  }
}

function writeQueue(items: QueuedCapture[]): void {
  if (!isClient()) return;
  window.localStorage.setItem(QUEUE_KEY, JSON.stringify(items));
  window.dispatchEvent(new Event(QUEUE_EVENT));
}

export function enqueueCapture(
  item: Omit<QueuedCapture, "id" | "createdAt">,
): QueuedCapture {
  const queued: QueuedCapture = {
    ...item,
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    createdAt: new Date().toISOString(),
  };
  writeQueue([...readQueue(), queued]);
  return queued;
}

export function removeQueuedCapture(id: string): void {
  writeQueue(readQueue().filter((item) => item.id !== id));
}

export function subscribeQueue(listener: () => void): () => void {
  if (!isClient()) return () => {};
  const handler = () => listener();
  window.addEventListener(QUEUE_EVENT, handler);
  window.addEventListener("storage", handler);
  return () => {
    window.removeEventListener(QUEUE_EVENT, handler);
    window.removeEventListener("storage", handler);
  };
}

export interface FlushResult {
  flushed: number;
  failed: number;
}

export async function flushQueue(
  workspaceId: string,
  userId: string,
  post: (item: QueuedCapture) => Promise<void>,
): Promise<FlushResult> {
  const items = readQueue().filter(
    (item) => item.workspaceId === workspaceId && item.userId === userId,
  );
  let flushed = 0;
  let failed = 0;
  for (const item of items) {
    try {
      await post(item);
      removeQueuedCapture(item.id);
      flushed += 1;
    } catch {
      failed += 1;
    }
  }
  return { flushed, failed };
}

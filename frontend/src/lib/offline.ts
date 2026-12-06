/** Offline library + sync queue. Premium content is kept ONLY in per-user IndexedDB (never in the service-worker cache),
 *  stamped with a licence expiry: min(subscription/trial end, 7 days). It is wiped on sign-out and unreadable after expiry. */
import { get as idbGet, set as idbSet, del as idbDel, keys as idbKeys, createStore } from "idb-keyval";
import { api, ApiError } from "./api";

const store = createStore("pharmd-offline", "items");
const queueStore = createStore("pharmd-queue", "ops");
export const MAX_OFFLINE_DAYS = 7;

export type OfflineItem = {
  key: string; kind: "topic" | "pdf"; slug: string; title: string; savedAt: number; licenceUntil: number; userId: string;
  data?: unknown; pdf?: Blob;
};

export function licenceUntil(accessEndsAt: string | null | undefined, now = Date.now()): number {
  const cap = now + MAX_OFFLINE_DAYS * 86400_000;
  const end = accessEndsAt ? new Date(accessEndsAt).getTime() : cap;
  return Math.min(cap, end);
}

export async function saveTopicOffline(userId: string, slug: string, accessEndsAt: string | null, withPdf: boolean) {
  const topic = await api<any>(`/api/topics/${slug}`);
  const until = licenceUntil(accessEndsAt);
  const item: OfflineItem = { key: `${userId}:topic:${slug}`, kind: "topic", slug, title: topic.title, savedAt: Date.now(), licenceUntil: until, userId, data: topic };
  await idbSet(item.key, item, store);
  if (withPdf && (topic.pdf || topic.content_level !== "outline")) {
    try {
      const blob = await api<Blob>(`/api/topics/${slug}/pdf`);
      await idbSet(`${userId}:pdf:${slug}`, { key: `${userId}:pdf:${slug}`, kind: "pdf", slug, title: topic.title, savedAt: Date.now(), licenceUntil: until, userId, pdf: blob } as OfflineItem, store);
    } catch (e) { if (!(e instanceof ApiError) || e.status !== 404) throw e; }
  }
}

export async function readOffline(userId: string, kind: "topic" | "pdf", slug: string, now = Date.now()): Promise<OfflineItem | null> {
  const k = `${userId}:${kind}:${slug}`;
  const it = await idbGet<OfflineItem>(k, store);
  if (!it) return null;
  if (it.licenceUntil < now) { await idbDel(k, store); return null; } // expired licence: unreadable and purged
  return it;
}

export async function listOffline(userId: string, now = Date.now()): Promise<OfflineItem[]> {
  const out: OfflineItem[] = [];
  for (const k of await idbKeys(store)) {
    if (typeof k !== "string" || !k.startsWith(userId + ":")) continue;
    const it = await idbGet<OfflineItem>(k, store);
    if (!it) continue;
    if (it.licenceUntil < now) { await idbDel(k, store); continue; }
    out.push(it);
  }
  return out.sort((a, b) => b.savedAt - a.savedAt);
}

export async function removeOffline(userId: string, kind: "topic" | "pdf", slug: string) { await idbDel(`${userId}:${kind}:${slug}`, store); }

/** Wipes downloaded material AND any queued, not-yet-synced operations, so nothing of one user can be applied to the next account on this device. */
export async function clearOfflineData() {
  for (const k of await idbKeys(store)) await idbDel(k, store);
  for (const k of await idbKeys(queueStore)) await idbDel(k, queueStore);
}

// ---------------------------------------------------------------- sync queue (progress and bookmarks)
export type QueuedOp = { op_id: string; type: "progress" | "bookmark_add" | "bookmark_remove"; topic_slug?: string; kind?: string; ref_id?: string; completed?: boolean; sections_read?: string[]; client_ts: string };

export async function enqueue(op: Omit<QueuedOp, "op_id" | "client_ts">) {
  const full: QueuedOp = { ...op, op_id: crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`, client_ts: new Date().toISOString() };
  await idbSet(full.op_id, full, queueStore);
  if (navigator.onLine) void flushQueue();
}
export async function pendingOps(): Promise<QueuedOp[]> {
  const ops: QueuedOp[] = [];
  for (const k of await idbKeys(queueStore)) { const v = await idbGet<QueuedOp>(k as string, queueStore); if (v) ops.push(v); }
  return ops.sort((a, b) => a.client_ts.localeCompare(b.client_ts));
}
let flushing = false;
export async function flushQueue(): Promise<number> {
  if (flushing) return 0;
  flushing = true;
  try {
    const ops = await pendingOps();
    if (!ops.length) return 0;
    const r = await api<{ results: Record<string, string> }>("/api/sync", { method: "POST", body: { ops } });
    for (const id of Object.keys(r.results)) await idbDel(id, queueStore); // applied / duplicate / invalid are all final
    return ops.length;
  } catch (e) {
    if (e instanceof ApiError && e.status === 402) return 0; // keep queued until access returns
    return 0; // offline: retry on the next 'online' event
  } finally { flushing = false; }
}

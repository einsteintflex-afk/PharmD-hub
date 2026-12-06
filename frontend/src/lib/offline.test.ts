import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "./api";
import { clearOfflineData, enqueue, flushQueue, licenceUntil, listOffline, pendingOps, readOffline, saveTopicOffline, MAX_OFFLINE_DAYS } from "./offline";

const DAY = 86400_000;
beforeEach(async () => { await clearOfflineData(); vi.restoreAllMocks(); });

describe("offline licence", () => {
  it("is capped at 7 days even when access lasts longer", () => {
    const now = 1_000_000; expect(licenceUntil(new Date(now + 30 * DAY).toISOString(), now)).toBe(now + MAX_OFFLINE_DAYS * DAY);
  });
  it("ends when access ends if sooner than 7 days", () => {
    const now = 1_000_000; const end = new Date(now + 2 * DAY); expect(licenceUntil(end.toISOString(), now)).toBe(end.getTime());
  });
  it("saves a topic per user and refuses to read it after the licence expires (and purges it)", async () => {
    vi.spyOn(api, "api").mockResolvedValue({ title: "T", content_level: "outline" } as any);
    await saveTopicOffline("u1", "t1", new Date(Date.now() + DAY).toISOString(), false);
    expect(await readOffline("u1", "topic", "t1")).not.toBeNull();
    expect(await readOffline("u2", "topic", "t1")).toBeNull(); // other users cannot read it
    expect(await readOffline("u1", "topic", "t1", Date.now() + 2 * DAY)).toBeNull(); // licence over
    expect(await listOffline("u1")).toHaveLength(0); // purged
  });
  it("clearOfflineData wipes every item (sign-out)", async () => {
    vi.spyOn(api, "api").mockResolvedValue({ title: "T", content_level: "outline" } as any);
    await saveTopicOffline("u1", "a", null, false); await saveTopicOffline("u1", "b", null, false);
    expect(await listOffline("u1")).toHaveLength(2); await clearOfflineData(); expect(await listOffline("u1")).toHaveLength(0);
  });
});

describe("sync queue", () => {
  it("keeps operations while the network is down, then sends them once and removes them when the server acknowledges", async () => {
    const down = vi.spyOn(api, "api").mockRejectedValue(new api.ApiError(0, "offline"));
    await enqueue({ type: "progress", topic_slug: "x", completed: true }); await flushQueue();
    const ops = await pendingOps(); expect(ops).toHaveLength(1); expect(ops[0].op_id).toBeTruthy(); down.mockRestore();
    const up = vi.spyOn(api, "api").mockResolvedValue({ results: { [ops[0].op_id]: "applied" } } as any);
    expect(await flushQueue()).toBe(1); expect(up).toHaveBeenCalledTimes(1); expect(await pendingOps()).toHaveLength(0);
  });
  it("keeps queued operations when access has lapsed (402) so they sync after renewal", async () => {
    vi.spyOn(api, "api").mockRejectedValue(new api.ApiError(402, "locked", { state: "trial_expired" }));
    await enqueue({ type: "bookmark_add", kind: "topic", ref_id: "r" }); await flushQueue(); expect(await pendingOps()).toHaveLength(1);
  });
  it("sign-out clears the queue so one user's offline changes can never sync into another account", async () => {
    vi.spyOn(api, "api").mockRejectedValue(new api.ApiError(0, "offline"));
    await enqueue({ type: "progress", topic_slug: "x", completed: true }); expect(await pendingOps()).toHaveLength(1); await clearOfflineData(); expect(await pendingOps()).toHaveLength(0);
  });
});

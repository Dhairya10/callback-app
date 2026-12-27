/**
 * Sliding-window in-memory IP rate limiter for POST /api/token (Spec §7.2).
 * Lives inside the single persistent Next.js Node server (15 calls/hour/IP).
 */
const WINDOW_MS = 60 * 60 * 1000;
const MAX_CALLS_PER_WINDOW = 15;

const buckets = new Map<string, number[]>();

export interface RateLimitResult {
  allowed: boolean;
  remaining: number;
  retryAfterSeconds: number;
}

export function checkRateLimit(ip: string, nowMs: number = Date.now()): RateLimitResult {
  const key = ip || "unknown";
  const cutoff = nowMs - WINDOW_MS;
  const recent = (buckets.get(key) ?? []).filter((ts) => ts > cutoff);

  if (recent.length >= MAX_CALLS_PER_WINDOW) {
    const oldest = recent[0];
    const retryAfterSeconds = Math.max(1, Math.ceil((oldest + WINDOW_MS - nowMs) / 1000));
    buckets.set(key, recent);
    return { allowed: false, remaining: 0, retryAfterSeconds };
  }

  recent.push(nowMs);
  buckets.set(key, recent);

  // Light opportunistic pruning so the Map stays tiny over weeks
  if (buckets.size > 5000) {
    for (const [k, list] of buckets.entries()) {
      const kept = list.filter((ts) => ts > cutoff);
      if (kept.length === 0) buckets.delete(k);
      else buckets.set(k, kept);
    }
  }

  return {
    allowed: true,
    remaining: Math.max(0, MAX_CALLS_PER_WINDOW - recent.length),
    retryAfterSeconds: 0,
  };
}

import { NextRequest, NextResponse } from "next/server";
import { checkRateLimit } from "./rateLimit";

/** Helpers for the API routes. Never import this from a component. */

export const SESSION_ID_RE = /^sess_[0-9A-Z]{26}$/;

export function agentUrl(path: string): string {
  const base = (process.env.AGENT_INTERNAL_URL || "http://127.0.0.1:8082").replace(/\/+$/, "");
  return `${base}${path}`;
}

export async function readJson(req: NextRequest): Promise<Record<string, unknown> | null> {
  try {
    const body = await req.json();
    return body && typeof body === "object" && !Array.isArray(body) ? body : null;
  } catch {
    return null;
  }
}

export function text(value: unknown, max: number): string {
  return typeof value === "string" ? value.slice(0, max) : "";
}

export function noStore(body: unknown, status = 200): NextResponse {
  return NextResponse.json(body, { status, headers: { "Cache-Control": "no-store" } });
}

export function tooManyRequests(req: NextRequest): NextResponse | null {
  const ip =
    req.headers.get("fly-client-ip")?.trim() ||
    req.headers.get("x-forwarded-for")?.split(",")[0].trim() ||
    "127.0.0.1";
  const limit = checkRateLimit(ip);
  if (limit.allowed) return null;
  return NextResponse.json(
    {
      error: "You’ve made quite a few calls this hour. Take a short break and try again soon.",
      retryAfterSeconds: limit.retryAfterSeconds,
    },
    { status: 429, headers: { "Retry-After": String(limit.retryAfterSeconds) } }
  );
}

/** Passes a request on to the agent's private server. */
export async function postToAgent(path: string, body: unknown, timeoutMs: number): Promise<NextResponse> {
  try {
    const res = await fetch(agentUrl(path), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (!res.ok) return noStore({ error: "The agent couldn’t do this." }, res.status === 404 ? 404 : 502);
    return noStore(await res.json());
  } catch {
    return noStore({ error: "Could not reach the agent." }, 502);
  }
}

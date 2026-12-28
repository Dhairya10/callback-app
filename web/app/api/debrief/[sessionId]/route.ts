import { NextRequest } from "next/server";
import { SESSION_ID_RE, agentUrl, noStore } from "@/lib/server";

/** The saved result of a call or a created character, for when the live connection dropped. */
export async function GET(_req: NextRequest, context: { params: Promise<{ sessionId: string }> }) {
  const { sessionId } = await context.params;
  if (!SESSION_ID_RE.test(sessionId || "")) return noStore({ error: "Invalid session ID." }, 400);
  try {
    const res = await fetch(agentUrl(`/sessions/${sessionId}`), {
      cache: "no-store",
      signal: AbortSignal.timeout(4000),
    });
    if (res.status === 404) return noStore({ error: "Not ready yet." }, 404);
    if (!res.ok) return noStore({ error: "Upstream unavailable." }, 502);
    return noStore(await res.json());
  } catch {
    return noStore({ error: "Could not reach session store." }, 502);
  }
}

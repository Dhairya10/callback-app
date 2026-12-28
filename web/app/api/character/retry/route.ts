import { NextRequest } from "next/server";
import { SESSION_ID_RE, noStore, postToAgent, readJson, text, tooManyRequests } from "@/lib/server";

/** "Try again" after a character couldn't be written. The agent still has the conversation. */
export async function POST(req: NextRequest) {
  const body = await readJson(req);
  const sessionId = text(body?.sessionId, 40);
  if (!SESSION_ID_RE.test(sessionId)) return noStore({ error: "Invalid session ID." }, 400);
  const limited = tooManyRequests(req);
  if (limited) return limited;
  return postToAgent("/characters/retry", { sessionId }, 40_000);
}

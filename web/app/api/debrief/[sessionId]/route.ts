import { NextRequest, NextResponse } from "next/server";

const SESSION_ID_RE = /^sess_[0-9A-Z]{26}$/;

export async function GET(
  _req: NextRequest,
  context: { params: Promise<{ sessionId: string }> }
) {
  const { sessionId } = await context.params;
  if (!SESSION_ID_RE.test(sessionId || "")) {
    return NextResponse.json({ error: "Invalid session ID." }, { status: 400 });
  }

  const baseUrl = (process.env.AGENT_INTERNAL_URL || "http://127.0.0.1:8082").replace(/\/+$/, "");

  try {
    const res = await fetch(`${baseUrl}/sessions/${sessionId}`, {
      method: "GET",
      cache: "no-store",
      signal: AbortSignal.timeout(4000),
    });

    if (res.status === 404) {
      return NextResponse.json({ error: "Not ready yet." }, { status: 404 });
    }
    if (!res.ok) {
      return NextResponse.json({ error: "Upstream unavailable." }, { status: 502 });
    }

    const data = await res.json();
    return NextResponse.json(data, {
      status: 200,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json({ error: "Could not reach session store." }, { status: 502 });
  }
}

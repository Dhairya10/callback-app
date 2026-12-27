import { NextRequest, NextResponse } from "next/server";
import { AccessToken, RoomAgentDispatch, RoomConfiguration } from "livekit-server-sdk";
import { ulid } from "ulid";
import { checkRateLimit } from "@/lib/rateLimit";

const VALID_SCENARIOS = new Set(["raise", "papa", "deposit"]);
const VALID_CHARACTERS = new Set(["aditi", "rohan"]);

function extractClientIp(req: NextRequest): string {
  const flyIp = req.headers.get("fly-client-ip");
  if (flyIp) return flyIp.trim();
  const forwarded = req.headers.get("x-forwarded-for");
  if (forwarded) return forwarded.split(",")[0].trim();
  return "127.0.0.1";
}

export async function POST(req: NextRequest) {
  let body: Record<string, unknown>;
  try {
    body = (await req.json()) as Record<string, unknown>;
  } catch {
    return NextResponse.json({ error: "Invalid JSON body." }, { status: 400 });
  }

  const scenarioId = typeof body.scenarioId === "string" ? body.scenarioId : "";
  const character = typeof body.character === "string" ? body.character : "";
  const distinctId = typeof body.distinctId === "string" ? body.distinctId.slice(0, 80) : "";

  if (!VALID_SCENARIOS.has(scenarioId) || !VALID_CHARACTERS.has(character)) {
    return NextResponse.json(
      { error: "Invalid scenarioId or character." },
      { status: 400 }
    );
  }

  const ip = extractClientIp(req);
  const limit = checkRateLimit(ip);
  if (!limit.allowed) {
    return NextResponse.json(
      {
        error: "You’ve made quite a few calls this hour. Take a short breather and try again soon.",
        retryAfterSeconds: limit.retryAfterSeconds,
      },
      {
        status: 429,
        headers: { "Retry-After": String(limit.retryAfterSeconds) },
      }
    );
  }

  const livekitUrl = process.env.LIVEKIT_URL;
  const apiKey = process.env.LIVEKIT_API_KEY;
  const apiSecret = process.env.LIVEKIT_API_SECRET;
  const agentName = process.env.LIVEKIT_AGENT_NAME || "callback-agent";

  if (!livekitUrl || !apiKey || !apiSecret) {
    return NextResponse.json(
      { error: "Voice service is not configured on this server." },
      { status: 500 }
    );
  }

  const sessionId = `sess_${ulid()}`;
  const roomName = `call_${sessionId}`;
  const metadata = JSON.stringify({
    session_id: sessionId,
    scenario_id: scenarioId,
    character,
    distinct_id: distinctId || sessionId,
  });

  const at = new AccessToken(apiKey, apiSecret, {
    identity: `player_${sessionId}`,
    name: character === "aditi" ? "Aditi" : "Rohan",
    ttl: "15m",
    metadata,
  });

  at.addGrant({
    room: roomName,
    roomJoin: true,
    canPublish: true,
    canSubscribe: true,
    canPublishData: true,
  });

  at.roomConfig = new RoomConfiguration({
    agents: [
      new RoomAgentDispatch({
        agentName,
        metadata,
      }),
    ],
  });

  const token = await at.toJwt();

  return NextResponse.json(
    {
      sessionId,
      livekitUrl,
      token,
    },
    {
      status: 200,
      headers: { "Cache-Control": "no-store" },
    }
  );
}

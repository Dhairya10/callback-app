import { NextRequest } from "next/server";
import { AccessToken, AgentDispatchClient } from "livekit-server-sdk";
import { ulid } from "ulid";
import { BUILT_IN_PEOPLE, MAX_DESCRIPTION_CHARS, MAX_NAME_CHARS, isCustomFaceId } from "@/lib/characters";
import { noStore, readJson, text, tooManyRequests } from "@/lib/server";
import { copy } from "@/lib/copy";

const MAX_SEALED_CHARS = 24_000;

function readCustomCharacter(raw: unknown) {
  if (!raw || typeof raw !== "object") return null;
  const c = raw as Record<string, unknown>;
  const sealedSheet = text(c.sealedSheet, MAX_SEALED_CHARS + 1);
  const id = text(c.id, 80);
  const name = text(c.name, MAX_NAME_CHARS).trim();
  if (!id.startsWith("custom_") || !name || !isCustomFaceId(c.faceId)) return null;
  if (!sealedSheet || sealedSheet.length > MAX_SEALED_CHARS) return null;
  return {
    id,
    name,
    roleLabel: text(c.roleLabel, 40),
    faceId: c.faceId,
    description: text(c.description, MAX_DESCRIPTION_CHARS),
    sealedSheet,
  };
}

/**
 * Starts a call or a create-a-character conversation. The agent gets everything about it from
 * server to server, so the browser's token holds nothing but the room.
 */
export async function POST(req: NextRequest) {
  const body = await readJson(req);
  const mode = body?.mode;
  if (!body || (mode !== "call" && mode !== "create")) return noStore({ error: "Invalid request." }, 400);

  const sessionId = `sess_${ulid()}`;
  const metadata: Record<string, unknown> = {
    mode,
    session_id: sessionId,
    distinct_id: text(body.distinctId, 80) || sessionId,
    player_name: text(body.playerName, MAX_NAME_CHARS).trim(),
    player_gender: body.playerGender === "woman" || body.playerGender === "man" ? body.playerGender : "none",
  };

  if (mode === "create") {
    metadata.used_face_ids = Array.isArray(body.usedFaceIds) ? body.usedFaceIds.filter(isCustomFaceId).slice(0, 6) : [];
  } else if (BUILT_IN_PEOPLE.some((p) => p.id === body.characterId)) {
    metadata.character_id = body.characterId;
  } else {
    const custom = readCustomCharacter(body.customCharacter);
    if (!custom || custom.id !== body.characterId) return noStore({ error: "Invalid character." }, 400);
    metadata.character_id = custom.id;
    metadata.custom_character = custom;
  }

  const limited = tooManyRequests(req);
  if (limited) return limited;

  const livekitUrl = process.env.LIVEKIT_URL;
  const apiKey = process.env.LIVEKIT_API_KEY;
  const apiSecret = process.env.LIVEKIT_API_SECRET;
  const agentName = process.env.LIVEKIT_AGENT_NAME || "callback-agent";
  if (!livekitUrl || !apiKey || !apiSecret) {
    return noStore({ error: "Voice service is not configured on this server." }, 500);
  }

  const roomName = `${mode}_${sessionId}`;
  try {
    const dispatch = new AgentDispatchClient(livekitUrl.replace(/^ws/, "http"), apiKey, apiSecret);
    await dispatch.createDispatch(roomName, agentName, { metadata: JSON.stringify(metadata) });
  } catch (err) {
    console.error("Could not dispatch the agent:", err instanceof Error ? err.message : err);
    return noStore({ error: copy.callProblems.noAnswer }, 502);
  }

  const at = new AccessToken(apiKey, apiSecret, { identity: `player_${sessionId}`, ttl: "30m" });
  at.addGrant({ room: roomName, roomJoin: true, canPublish: true, canSubscribe: true, canPublishData: true });
  return noStore({ sessionId, livekitUrl, token: await at.toJwt() });
}

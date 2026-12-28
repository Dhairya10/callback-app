import { NextRequest } from "next/server";
import { MAX_DESCRIPTION_CHARS, isCustomFaceId } from "@/lib/characters";
import { noStore, postToAgent, readJson, text, tooManyRequests } from "@/lib/server";

/** The text about a created character changed. Returns `{ homeLine, sealedSheet }`. */
export async function POST(req: NextRequest) {
  const body = await readJson(req);
  const newDescription = text(body?.newDescription, MAX_DESCRIPTION_CHARS).trim();
  const sealedSheet = text(body?.sealedSheet, 24_000);
  if (!body || !newDescription || !sealedSheet || !isCustomFaceId(body.faceId)) {
    return noStore({ error: "Invalid request." }, 400);
  }
  const limited = tooManyRequests(req);
  if (limited) return limited;

  const intake = Array.isArray(body.intake) ? body.intake.slice(-40) : [];
  return postToAgent(
    "/characters/resynthesize",
    {
      faceId: body.faceId,
      oldDescription: text(body.oldDescription, MAX_DESCRIPTION_CHARS),
      newDescription,
      homeLine: text(body.homeLine, 80),
      intake: intake.map((i) => ({ who: i?.who === "app" ? "app" : "you", text: text(i?.text, 1200) })),
      sealedSheet,
    },
    40_000
  );
}

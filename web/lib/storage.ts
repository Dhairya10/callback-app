"use client";

import {
  MAX_DESCRIPTION_CHARS,
  MAX_NAME_CHARS,
  isCustomFaceId,
  type CustomCharacter,
  type PlayerProfile,
} from "./characters";

/** There is no account: the profile and created characters live in this browser. */
const PROFILE_KEY = "callback_profile_v2";
const CUSTOM_KEY = "callback_custom_characters_v2";

function read(key: string): unknown {
  try {
    return JSON.parse(window.localStorage.getItem(key) ?? "null");
  } catch {
    return null;
  }
}

function write(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Private mode or full storage: the app still works until the tab closes.
  }
}

export function loadProfile(): PlayerProfile | null {
  const raw = read(PROFILE_KEY) as Partial<PlayerProfile> | null;
  const name = typeof raw?.name === "string" ? raw.name.trim().slice(0, MAX_NAME_CHARS) : "";
  if (!name) return null;
  return { name, gender: raw?.gender === "woman" || raw?.gender === "man" ? raw.gender : "none" };
}

export function saveProfile(profile: PlayerProfile): void {
  write(PROFILE_KEY, profile);
}

/** Checks a character from storage or from the agent. Null if it can't be used. */
export function parseCustomCharacter(raw: unknown): CustomCharacter | null {
  if (!raw || typeof raw !== "object") return null;
  const c = raw as Record<string, unknown>;
  const str = (key: string) => (typeof c[key] === "string" ? (c[key] as string) : "");
  if (!str("id") || !str("name") || !str("sealedSheet") || !isCustomFaceId(c.faceId)) return null;
  const intake = Array.isArray(c.intake) ? c.intake : [];
  return {
    id: str("id"),
    name: str("name").slice(0, MAX_NAME_CHARS),
    roleLabel: str("roleLabel"),
    homeLine: str("homeLine"),
    description: str("description").slice(0, MAX_DESCRIPTION_CHARS),
    faceId: c.faceId,
    gender: c.gender === "woman" || c.gender === "man" ? c.gender : "unclear",
    sealedSheet: str("sealedSheet"),
    intake: intake
      .filter((i) => i && typeof i.text === "string")
      .map((i) => ({ who: i.who === "app" ? "app" : "you", text: i.text })),
    ...(typeof c.sheetText === "string" ? { sheetText: c.sheetText } : {}),
  };
}

/** Newest first. */
export function loadCustomCharacters(): CustomCharacter[] {
  const raw = read(CUSTOM_KEY);
  if (!Array.isArray(raw)) return [];
  return raw.map(parseCustomCharacter).filter((c): c is CustomCharacter => c !== null);
}

export function saveCustomCharacters(list: CustomCharacter[]): void {
  write(CUSTOM_KEY, list);
}

/** The people you can call, the tricks, and the shapes shared across the app. */

export type FaceExpression = "listening" | "unmoved" | "hurt" | "surprised" | "won_over" | "pleased";
export type BuiltInId = "meera" | "papa" | "rajesh";
export type CustomFaceId =
  | "woman_young"
  | "woman_middle"
  | "woman_older"
  | "man_young"
  | "man_middle"
  | "man_older";
export type FaceId = BuiltInId | CustomFaceId;
export type PlayerGender = "woman" | "man" | "none";
export type TrickId = "label" | "ask_how_what" | "exact_numbers" | "hold_silence";
export type OutcomeColor = "green" | "amber" | "red";
export type MomentMark = "green" | "amber" | "red";

export interface PlayerProfile {
  name: string;
  gender: PlayerGender;
}

export interface IntakeLine {
  who: "app" | "you";
  text: string;
}

/** A character the player made. Saved in this browser only. */
export interface CustomCharacter {
  id: string;
  name: string;
  roleLabel: string;
  homeLine: string;
  description: string;
  faceId: CustomFaceId;
  gender: "woman" | "man" | "unclear";
  /** Encrypted by the agent. The browser only carries it. */
  sealedSheet: string;
  intake: IntakeLine[];
  /** Set while the sheet is behind the text: the text the sheet was last written from. */
  sheetText?: string;
}

/** What every screen needs to show a person, built in or created. */
export interface Person {
  id: string;
  name: string;
  /** How they read on Home, like a saved contact. */
  title: string;
  homeLine: string;
  callLabel: string;
  faceId: FaceId;
  color: string;
  custom: CustomCharacter | null;
}

export interface TrickCardData {
  id: TrickId;
  title: string;
  description: string;
  videoSrc: string;
  posterSrc: string;
  videoAriaLabel: string;
}

export interface CallResultPayload {
  outcome: string;
  color: OutcomeColor;
  headline: string;
  durationSec: number;
  debriefEligible: boolean;
  waitFaces: FaceExpression[];
}

export interface DebriefMoment {
  turn_index: number;
  mark: MomentMark;
  player_quote: string;
  thoughts: [string, string, string];
}

export interface DebriefPayload {
  moments: DebriefMoment[];
  nextTimeTrick: TrickId | null;
}

export const NO_NAME = "No name yet";
export const MAX_NAME_CHARS = 20;
export const MAX_DESCRIPTION_CHARS = 1000;
export const CUSTOM_COLOR = "#35525A";

export const CUSTOM_CHARACTERS_ENABLED = process.env.NEXT_PUBLIC_ENABLE_CUSTOM_CHARACTERS !== "0";

export const BUILT_IN_PEOPLE: Person[] = [
  {
    id: "meera",
    name: "Meera",
    title: "Meera (HR)",
    homeLine: "Always nice, never says yes",
    callLabel: "Call Meera, your HR. Always nice, never says yes",
    faceId: "meera",
    color: "#3B4A5E",
    custom: null,
  },
  {
    id: "papa",
    name: "Papa",
    title: "Papa",
    homeLine: "Always worried, never admits it",
    callLabel: "Call Papa. Always worried, never admits it",
    faceId: "papa",
    color: "#51435A",
    custom: null,
  },
  {
    id: "rajesh",
    name: "Rajesh",
    title: "Rajesh (Boss)",
    homeLine: "Everything is urgent",
    callLabel: "Call Rajesh, your boss. Everything is urgent",
    faceId: "rajesh",
    color: "#564E49",
    custom: null,
  },
];

export const CUSTOM_FACE_LABELS: Record<CustomFaceId, string> = {
  woman_young: "Young woman",
  woman_middle: "Middle-aged woman",
  woman_older: "Older woman",
  man_young: "Young man",
  man_middle: "Middle-aged man",
  man_older: "Older man",
};

export function isCustomFaceId(value: unknown): value is CustomFaceId {
  return typeof value === "string" && Object.prototype.hasOwnProperty.call(CUSTOM_FACE_LABELS, value);
}

/** All six, starting with the three of the gender we guessed. */
export function facesFor(gender: CustomCharacter["gender"], current: CustomFaceId): CustomFaceId[] {
  const first = gender === "unclear" ? current.split("_")[0] : gender;
  const all = Object.keys(CUSTOM_FACE_LABELS) as CustomFaceId[];
  const isFirst = (id: CustomFaceId) => id.startsWith(`${first}_`);
  return [...all.filter(isFirst), ...all.filter((id) => !isFirst(id))];
}

export function customToPerson(c: CustomCharacter): Person {
  const role = c.roleLabel.trim();
  const showRole = role !== "" && c.name !== NO_NAME && role.toLowerCase() !== c.name.toLowerCase();
  return {
    id: c.id,
    name: c.name,
    title: showRole ? `${c.name} (${role})` : c.name,
    homeLine: c.homeLine,
    callLabel: `Call ${spokenName(c.name)}${showRole ? `, your ${role.toLowerCase()}` : ""}. ${c.homeLine}`,
    faceId: c.faceId,
    color: CUSTOM_COLOR,
    custom: c,
  };
}

/** The name inside a sentence. "No name yet" becomes "them". */
export function spokenName(name: string): string {
  return name === NO_NAME ? "them" : name;
}

/** "Meera’s", or "Their" when there is no name. */
export function ownerName(name: string): string {
  return name === NO_NAME ? "Their" : `${name}’s`;
}

export function pronoun(gender: CustomCharacter["gender"]): string {
  return gender === "woman" ? "her" : gender === "man" ? "him" : "them";
}

export const TRICKS: TrickCardData[] = [
  {
    id: "label",
    title: "Label",
    description: "Name the feeling you hear. “It sounds like…”",
    videoSrc: "/videos/1-label.mp4",
    posterSrc: "/videos/1-label.jpg",
    videoAriaLabel:
      "On the phone, Mummy says you must have been very busy. You say: It sounds like you missed me. She softens.",
  },
  {
    id: "ask_how_what",
    title: "Ask how or what",
    description: "Turn their demand into a “how” or “what” question.",
    videoSrc: "/videos/2-ask-how-or-what.mp4",
    posterSrc: "/videos/2-ask-how-or-what.jpg",
    videoAriaLabel:
      "A client wants the website by Wednesday. You ask: How do we test the payments by then? The deadline moves to Friday.",
  },
  {
    id: "exact_numbers",
    title: "Use exact numbers",
    description: "Go line by line. A round figure is a guess, so ask what’s in it.",
    videoSrc: "/videos/3-use-exact-numbers.mp4",
    posterSrc: "/videos/3-use-exact-numbers.jpg",
    videoAriaLabel:
      "A scooter is for sale at 60,000. You add up the tyres and the service and say 53,300. The price drops to 54,000.",
  },
  {
    id: "hold_silence",
    title: "Hold the silence",
    description: "After they make an offer, say nothing. Let them fill the gap.",
    videoSrc: "/videos/4-hold-the-silence.mp4",
    posterSrc: "/videos/4-hold-the-silence.jpg",
    videoAriaLabel:
      "A shopkeeper offers a sofa for 18,000. You stay silent for three seconds. He drops the price to 16,500.",
  },
];

export const TRICKS_BY_ID: Record<TrickId, TrickCardData> = TRICKS.reduce(
  (acc, t) => {
    acc[t.id] = t;
    return acc;
  },
  {} as Record<TrickId, TrickCardData>
);

export function outcomeBackground(color: OutcomeColor): string {
  if (color === "green") return "#0F2E26";
  if (color === "amber") return "#38280C";
  return "#3A1214";
}

export function formatTimer(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const mins = Math.floor(s / 60);
  const secs = s % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

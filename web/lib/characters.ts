/** The people you can call, the tricks, and the shapes shared across the app. The words are in copy.json. */

import { copy, fill } from "./copy";

export const FACE_EXPRESSIONS = ["listening", "unmoved", "hurt", "surprised", "won_over", "pleased"] as const;
export type FaceExpression = (typeof FACE_EXPRESSIONS)[number];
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

/** A character that is still being written. */
export type CharacterDraft = Pick<CustomCharacter, "name" | "faceId" | "description">;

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

export const NO_NAME = copy.people.noName;
export const MAX_NAME_CHARS = 20;
export const MAX_DESCRIPTION_CHARS = 1000;
export const CUSTOM_COLOR = "#35525A";

export const CUSTOM_CHARACTERS_ENABLED = process.env.NEXT_PUBLIC_ENABLE_CUSTOM_CHARACTERS !== "0";

function callLabel(name: string, role: string, line: string): string {
  return fill(role ? copy.people.callLabel : copy.people.callLabelNoRole, { name, role, line });
}

const BUILT_IN_COLORS: Record<BuiltInId, string> = { meera: "#3B4A5E", papa: "#51435A", rajesh: "#564E49" };

export const BUILT_IN_PEOPLE: Person[] = (["meera", "papa", "rajesh"] as const).map((id) => {
  const { name, title, line, role } = copy.people[id];
  return {
    id,
    name,
    title,
    homeLine: line,
    callLabel: callLabel(name, role, line),
    faceId: id,
    color: BUILT_IN_COLORS[id],
    custom: null,
  };
});

export const CUSTOM_FACE_LABELS: Record<CustomFaceId, string> = copy.avatars;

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
    callLabel: callLabel(spokenName(c.name), showRole ? role.toLowerCase() : "", c.homeLine),
    faceId: c.faceId,
    color: CUSTOM_COLOR,
    custom: c,
  };
}

/** The name inside a sentence. "No name yet" becomes "them". */
export function spokenName(name: string): string {
  return name === NO_NAME ? "them" : name;
}

const TRICK_FILES: Record<TrickId, string> = {
  label: "1-label",
  ask_how_what: "2-ask-how-or-what",
  exact_numbers: "3-use-exact-numbers",
  hold_silence: "4-hold-the-silence",
};

export const TRICKS: TrickCardData[] = (Object.keys(TRICK_FILES) as TrickId[]).map((id) => ({
  id,
  title: copy.tricks[id].title,
  description: copy.tricks[id].description,
  videoSrc: `/videos/${TRICK_FILES[id]}.mp4`,
  posterSrc: `/videos/${TRICK_FILES[id]}.jpg`,
  videoAriaLabel: copy.tricks[id].video,
}));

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

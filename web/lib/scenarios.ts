export type ScenarioId = "raise" | "papa" | "deposit";
export type CharacterId = "aditi" | "rohan";
export type FaceExpression =
  | "listening"
  | "unmoved"
  | "hurt"
  | "surprised"
  | "won_over"
  | "pleased";
export type TrickId = "label" | "ask_how_what" | "exact_numbers" | "hold_silence";
export type OutcomeColor = "green" | "amber" | "red";
export type MomentMark = "green" | "amber" | "red";

export interface BillLineItem {
  label: string;
  sublabel?: string;
  amount: string;
}

export interface ChatBubble {
  id: string;
  sender: "player" | "npc";
  text?: string;
  bill?: {
    items: BillLineItem[];
    totalLabel: string;
    totalAmount: string;
  };
}

export interface ScenarioMeta {
  id: ScenarioId;
  npcName: string;
  displayName: string;
  inboxPreview: string;
  inboxTime: string;
  goal: string;
  dateLabel: string;
  messages: ChatBubble[];
  missedCallTime: string;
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
  minDebriefSec: number;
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

export const SCENARIO_ORDER: ScenarioId[] = ["raise", "papa", "deposit"];

export const SCENARIOS: Record<ScenarioId, ScenarioMeta> = {
  raise: {
    id: "raise",
    npcName: "Meera",
    displayName: "Meera (HR)",
    inboxPreview: "I know, I know. Let’s talk about your raise.",
    inboxTime: "4:10 pm",
    goal: "Get a 20% raise",
    dateLabel: "Today",
    missedCallTime: "4:10 pm",
    messages: [
      {
        id: "r1",
        sender: "player",
        text: "Hi Meera, can we talk about my salary? My last raise was 14 months ago.",
      },
      {
        id: "r2",
        sender: "npc",
        text: "Hi! Everyone is getting 5% this year.",
      },
      {
        id: "r3",
        sender: "player",
        text: "I’ve been here 3 years, and I led 3 of our 5 big releases.",
      },
      {
        id: "r4",
        sender: "npc",
        text: "I know, I know. Let’s talk about your raise.",
      },
    ],
  },
  papa: {
    id: "papa",
    npcName: "Papa",
    displayName: "Papa",
    inboxPreview: "Phone uthao. Naukri ke baare mein baat karni hai.",
    inboxTime: "1:35 pm",
    goal: "Get Papa on your side",
    dateLabel: "Today",
    missedCallTime: "1:35 pm",
    messages: [
      {
        id: "p1",
        sender: "player",
        text: "Papa, I’m leaving my job. I’m starting my own company.",
      },
      {
        id: "p2",
        sender: "npc",
        text: "Itni acchi naukri kaun chhodta hai?",
      },
      {
        id: "p3",
        sender: "player",
        text: "I have 12 months of savings. If it fails in a year, I’ll go back to a job.",
      },
      {
        id: "p4",
        sender: "npc",
        text: "Phone uthao. Naukri ke baare mein baat karni hai.",
      },
    ],
  },
  deposit: {
    id: "deposit",
    npcName: "Mr. Murthy",
    displayName: "Mr. Murthy (Landlord)",
    inboxPreview: "So many repairs. Pick up, we will settle the deposit.",
    inboxTime: "Yesterday",
    goal: "Get your deposit back",
    dateLabel: "Yesterday",
    missedCallTime: "Yesterday",
    messages: [
      {
        id: "d1",
        sender: "player",
        text: "Sir, I’m moving out this week. When can I get my ₹2,10,000 deposit back?",
      },
      {
        id: "d2",
        sender: "npc",
        bill: {
          items: [
            { label: "Painting", sublabel: "(as per agreement)", amount: "35,000" },
            { label: "Cleaning", amount: "8,000" },
            { label: "Repairs", amount: "47,000" },
          ],
          totalLabel: "I will return",
          totalAmount: "₹1,20,000",
        },
      },
      {
        id: "d3",
        sender: "player",
        text: "₹47,000 for repairs?",
      },
      {
        id: "d4",
        sender: "npc",
        text: "So many repairs. Pick up, we will settle the deposit.",
      },
    ],
  },
};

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

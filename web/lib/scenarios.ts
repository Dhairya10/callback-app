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
  posterCaption: string;
  dialogue: { speaker: string; line: string }[];
  visualHint: string;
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
    videoSrc: "/videos/trick-label.mp4",
    posterCaption: "Dining table at night",
    dialogue: [
      { speaker: "Mummy", line: "“Hello! Finally time mil gaya? You must have been very busy.”" },
      { speaker: "You", line: "“It sounds like you missed me.”" },
      { speaker: "Mummy", line: "“…Bahut.”" },
    ],
    visualHint: "Name the feeling behind the tone, and their guard drops.",
  },
  {
    id: "ask_how_what",
    title: "Ask how or what",
    description: "Turn their demand into a “how” or “what” question.",
    videoSrc: "/videos/trick-ask_how_what.mp4",
    posterCaption: "Client in a café",
    dialogue: [
      { speaker: "Them", line: "“I need the website live by tomorrow morning.”" },
      { speaker: "You", line: "“How do we test the payments by then?”" },
      { speaker: "Them", line: "“…Okay. Friday. But not later.”" },
    ],
    visualHint: "A good “how” question gets them solving your problem.",
  },
  {
    id: "exact_numbers",
    title: "Use exact numbers",
    description: "Go line by line. A round figure is a guess, so ask what’s in it.",
    videoSrc: "/videos/trick-exact_numbers.mp4",
    posterCaption: "Second-hand scooter",
    dialogue: [
      { speaker: "Them", line: "“Around sixty thousand, bas.”" },
      { speaker: "You", line: "“New tyres are 4,500 and service is 2,200. So 53,300.”" },
      { speaker: "Them", line: "“…Fifty-four. Final.”" },
    ],
    visualHint: "Break round numbers into real line items.",
  },
  {
    id: "hold_silence",
    title: "Hold the silence",
    description: "After they make an offer, say nothing. Let them fill the gap.",
    videoSrc: "/videos/trick-hold_silence.mp4",
    posterCaption: "Furniture shop at closing",
    dialogue: [
      { speaker: "Them", line: "“Okay, eighteen thousand.”" },
      { speaker: "You", line: "(3 seconds of silence…)" },
      { speaker: "Them", line: "“…Chalo, sixteen five. Delivery free.”" },
    ],
    visualHint: "Count to three after an offer. Let them speak next.",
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

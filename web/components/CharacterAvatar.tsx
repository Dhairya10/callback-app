import React from "react";
import type { FaceExpression, FaceId, PlayerProfile } from "@/lib/characters";
import { FACES, PLAYER_FACES } from "@/lib/faces";

const HEAD_TILT: Record<FaceExpression, string> = {
  listening: "none",
  unmoved: "none",
  pleased: "none",
  hurt: "rotate(-5deg) translateY(1px)",
  surprised: "translateY(-2.5px)",
  won_over: "rotate(4deg)",
};

const ROUND = "0 0 120 120";
export const PORTRAIT = "8 8 104 104"; // panels on Home and the countdown
export const HERO = "4 10 112 100"; // the big pictures

/** The art is our own, generated from the wireframes, so it is safe to put in as it is. */
function Art({ svg, className, style }: { svg: string; className?: string; style?: React.CSSProperties }) {
  return svg ? <g className={className} style={style} dangerouslySetInnerHTML={{ __html: svg }} /> : null;
}

/** One person, any size. With no `size` it fills its box. */
export function FaceArtwork({
  faceId,
  face = "listening",
  viewBox = ROUND,
  blink = false,
  background = true,
  ...svgProps
}: {
  faceId: FaceId;
  face?: FaceExpression;
  viewBox?: string;
  blink?: boolean;
  background?: boolean;
} & Omit<React.SVGProps<SVGSVGElement>, "viewBox">) {
  const art = FACES[faceId];
  const expression = art.expressions[face];
  const tilt = { transform: HEAD_TILT[face] };
  return (
    <svg viewBox={viewBox} aria-hidden="true" {...svgProps}>
      {background && <rect x="-20" y="-60" width="160" height="260" fill={art.bg} />}
      <Art svg={art.hairBack} className="face-head" style={tilt} />
      <Art svg={art.body} />
      <g className="face-head" style={tilt}>
        <Art svg={art.head} />
        <Art svg={expression.eyes} className={blink && face !== "won_over" ? "face-eyes-blink" : undefined} />
        <Art svg={expression.rest} />
        <Art svg={art.overFace} />
      </g>
    </svg>
  );
}

export function RoundFace({
  size,
  className = "",
  ...props
}: { faceId: FaceId; face?: FaceExpression; size: number; blink?: boolean; className?: string }) {
  return <FaceArtwork {...props} width={size} height={size} className={`round-face ${className}`} />;
}

/** The player's picture, or the first letter of their name. */
export function PlayerAvatar({ profile, size }: { profile: PlayerProfile; size: number }) {
  if (profile.gender === "none") {
    return (
      <span
        className="player-initial round-face"
        aria-hidden="true"
        style={{ width: size, height: size, fontSize: Math.round(size * 0.476) }}
      >
        {initial(profile.name)}
      </span>
    );
  }
  return (
    <PlayerArtwork gender={profile.gender} viewBox={ROUND} width={size} height={size} className="round-face" />
  );
}

export function PlayerArtwork({
  gender,
  ...svgProps
}: { gender: "woman" | "man" } & React.SVGProps<SVGSVGElement>) {
  const { bg, art } = PLAYER_FACES[gender];
  return (
    <svg aria-hidden="true" {...svgProps}>
      <rect x="-20" y="-60" width="160" height="240" fill={bg} />
      <Art svg={art} />
    </svg>
  );
}

export function initial(name: string): string {
  return (Array.from(name.trim())[0] ?? "").toUpperCase();
}

/** The two faces next to "Someone else?". Always the same two, whoever is saved. */
export function SomeoneElseBadge() {
  return (
    <span className="someone-badge" aria-hidden="true">
      <FaceArtwork faceId="man_young" background={false} viewBox={PORTRAIT} className="someone-badge-back" />
      <FaceArtwork faceId="woman_older" background={false} viewBox={PORTRAIT} className="someone-badge-front" />
    </span>
  );
}

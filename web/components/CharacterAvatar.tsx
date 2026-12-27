"use client";

import React, { useId } from "react";
import type { CharacterId, FaceExpression, ScenarioId } from "@/lib/scenarios";

const HEAD_TILT: Record<FaceExpression, string> = {
  listening: "rotate(0deg) translateY(0px)",
  unmoved: "rotate(0deg) translateY(0px)",
  pleased: "rotate(0deg) translateY(0px)",
  hurt: "rotate(-5deg) translateY(1px)",
  surprised: "rotate(0deg) translateY(-2.5px)",
  won_over: "rotate(4deg) translateY(0px)",
};

export function PlayerAvatar({
  character,
  variant = "card",
  size,
}: {
  character: CharacterId;
  variant?: "card" | "circle";
  size?: number;
}) {
  const isCircle = variant === "circle";
  const viewBox = isCircle ? "10 0 100 100" : "16 -42 88 208";
  const style: React.CSSProperties = isCircle
    ? {
        display: "block",
        width: size ?? 40,
        height: size ?? 40,
        borderRadius: "50%",
        overflow: "hidden",
      }
    : {
        display: "block",
        width: "100%",
        flex: 1,
        minHeight: 0,
      };

  if (character === "aditi") {
    return (
      <svg
        viewBox={viewBox}
        preserveAspectRatio="xMidYMid slice"
        aria-hidden="true"
        style={style}
      >
        <rect x="-20" y="-60" width="160" height="240" fill="#2B4166" />
        <path
          d="M32 58c-4-28 9-43 29-43 21 0 32 15 29 43-1 14 1 28 6 44 2 8-2 12-8 12H33c-7 0-10-5-8-12 5-16 8-30 7-44z"
          fill="#241713"
        />
        <path d="M10 150c0-36 20-57 50-57s50 21 50 57z" fill="#D29A45" />
        {!isCircle && <rect x="10" y="149" width="100" height="40" fill="#D29A45" />}
        <path d="M51 74h18v21c0 5-4 10-9 10s-9-5-9-10z" fill="#A66E4A" />
        <path d="M42 51c0-14 7-23 18-23s18 9 18 23c0 17-8 30-18 30S42 68 42 51z" fill="#BE845C" />
        <path
          d="M44 47.5c2.5-1.8 6-1.8 8.5-.5M76 47.5c-2.5-1.8-6-1.8-8.5-.5"
          fill="none"
          stroke="#241713"
          strokeWidth="2"
          strokeLinecap="round"
          transform="translate(0 3)"
        />
        <path
          d="M40 60c-1-24 6-35 21-35 13 0 21 10 19 35-3-12-8-21-16-28-5 11-14 20-24 28z"
          fill="#241713"
        />
        <circle cx="52.5" cy="56" r="1.9" fill="#15110F" />
        <circle cx="67.5" cy="56" r="1.9" fill="#15110F" />
        <path
          d="M53 67c4.5 4.5 9.5 4.5 14 0"
          fill="none"
          stroke="#70402B"
          strokeWidth="2.2"
          strokeLinecap="round"
        />
        <circle cx="41.5" cy="66" r="2.2" fill="#F0D9A0" />
        <circle cx="78.5" cy="66" r="2.2" fill="#F0D9A0" />
        <path d="M47 96l13 24 13-24" fill="none" stroke="#9C6A22" strokeWidth="3" />
        <path d={isCircle ? "M60 120v30" : "M60 120v60"} stroke="#9C6A22" strokeWidth="2.5" />
      </svg>
    );
  }

  return (
    <svg
      viewBox={viewBox}
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
      style={style}
    >
      <rect x="-20" y="-60" width="160" height="240" fill="#4A3A66" />
      <path d="M6 150c0-37 22-58 54-58s54 21 54 58z" fill="#7FA3B5" />
      {!isCircle && <rect x="6" y="149" width="108" height="40" fill="#7FA3B5" />}
      <path d="M44 93l16 20 16-20 6 3-13 94H51l-13-94z" fill="#F1ECE2" />
      <path d="M50 74h20v21c0 6-5 10-10 10s-10-4-10-10z" fill="#8F5E3E" />
      <circle cx="38" cy="56" r="5.5" fill="#9C6846" />
      <circle cx="82" cy="56" r="5.5" fill="#9C6846" />
      <path d="M39 50c0-15 8-24 21-24s21 9 21 24c0 19-9 32-21 32S39 69 39 50z" fill="#A9734E" />
      <path
        d="M39.5 58c1 14 8 24 20.5 24s19.5-10 20.5-24c-2 6-5 9-9 9-3-2.5-7-3-11.5-3s-8.5.5-11.5 3c-4 0-7-3-9-9z"
        fill="#2A1D18"
        opacity="0.42"
      />
      <path
        d="M37 53c-4-18 3-33 19-35 14-5 29 4 27 35-2-5-4-9-5-14-8 1-22 0-31-6-4 5-8 12-10 20z"
        fill="#1A1210"
      />
      <path
        d="M45 48.5c3-1.8 7-1.8 10 0M75 48.5c-3-1.8-7-1.8-10 0"
        fill="none"
        stroke="#1A1210"
        strokeWidth="2.8"
        strokeLinecap="round"
      />
      <circle cx="51.5" cy="55" r="1.9" fill="#15110F" />
      <circle cx="68.5" cy="55" r="1.9" fill="#15110F" />
      <path
        d="M53.5 71c4 3 9 3 13 0"
        fill="none"
        stroke="#4A291B"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <path d="M44 93l-6 3 8 22 14-5zM76 93l6 3-8 22-14-5z" fill="#A5C3D1" />
    </svg>
  );
}

function MeeraExpression({ face, blink }: { face: FaceExpression; blink: boolean }) {
  const eyeClass = blink && face !== "won_over" ? "avatar-eyes-blink" : undefined;
  switch (face) {
    case "unmoved":
      return (
        <>
          <g className={eyeClass}>
            <circle cx="54.7" cy="53" r="1.9" fill="#15110F" />
            <circle cx="69.7" cy="53" r="1.9" fill="#15110F" />
          </g>
          <path d="M55 68.5h9" fill="none" stroke="#7E4A34" strokeWidth="2.2" strokeLinecap="round" />
        </>
      );
    case "hurt":
      return (
        <>
          <g className={eyeClass}>
            <circle cx="50.1" cy="55.6" r="1.9" fill="#15110F" />
            <circle cx="65.1" cy="55.6" r="1.9" fill="#15110F" />
          </g>
          <path
            d="M49.5 50.8l5.5 0.9M70.5 50.8l-5.5 0.9"
            fill="none"
            stroke="#15110F"
            strokeWidth="1.7"
            strokeLinecap="round"
          />
          <path
            d="M55 69.5c3-2.2 7-2.2 10 0"
            fill="none"
            stroke="#7E4A34"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
        </>
      );
    case "surprised":
      return (
        <>
          <g className={eyeClass}>
            <circle cx="52.5" cy="54.6" r="2.5" fill="#15110F" />
            <circle cx="67.5" cy="54.6" r="2.5" fill="#15110F" />
          </g>
          <path
            d="M49.5 49.8c1.5-1.8 4-1.8 5.5-0.6M65 48.2c1.5-1.5 4-1.5 5.5 0.3"
            fill="none"
            stroke="#15110F"
            strokeWidth="1.7"
            strokeLinecap="round"
          />
          <ellipse cx="60" cy="69" rx="2.6" ry="3" fill="#7E4A34" />
        </>
      );
    case "won_over":
      return (
        <>
          <path
            d="M49.5 55.8c1.5-2.6 4.5-2.6 6 0M64.5 55.8c1.5-2.6 4.5-2.6 6 0"
            fill="none"
            stroke="#15110F"
            strokeWidth="1.7"
            strokeLinecap="round"
          />
          <path d="M52.5 66c4.5 6 10.5 6 15 0z" fill="#7E4A34" />
        </>
      );
    case "pleased":
      return (
        <>
          <g className={eyeClass}>
            <circle cx="52.5" cy="55" r="1.9" fill="#15110F" />
            <circle cx="67.5" cy="55" r="1.9" fill="#15110F" />
          </g>
          <path
            d="M53 66.5c4.5 4.8 9.5 4.8 14 0"
            fill="none"
            stroke="#7E4A34"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
        </>
      );
    case "listening":
    default:
      return (
        <>
          <g className={eyeClass}>
            <circle cx="52.5" cy="55" r="1.9" fill="#15110F" />
            <circle cx="67.5" cy="55" r="1.9" fill="#15110F" />
          </g>
          <path
            d="M54 67c4 3.5 8 3.5 12 0"
            fill="none"
            stroke="#7E4A34"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
        </>
      );
  }
}

function PapaExpression({ face, blink }: { face: FaceExpression; blink: boolean }) {
  const eyeClass = blink && face !== "won_over" ? "avatar-eyes-blink" : undefined;
  switch (face) {
    case "unmoved":
      return (
        <>
          <g className={eyeClass}>
            <circle cx="51.3" cy="53.9" r="1.9" fill="#1C1715" />
            <circle cx="72.3" cy="53.9" r="1.9" fill="#1C1715" />
          </g>
          <path d="M43 43.5h12M77 43.5h-12" fill="none" stroke="#3B3532" strokeWidth="3" strokeLinecap="round" />
          <path d="M55 75.5h10" fill="none" stroke="#6B3B28" strokeWidth="2.2" strokeLinecap="round" />
        </>
      );
    case "hurt":
      return (
        <>
          <g className={eyeClass}>
            <circle cx="47.7" cy="56.1" r="1.9" fill="#1C1715" />
            <circle cx="68.7" cy="56.1" r="1.9" fill="#1C1715" />
          </g>
          <path d="M43 42l12 3.5M77 42l-12 3.5" fill="none" stroke="#3B3532" strokeWidth="3" strokeLinecap="round" />
          <path
            d="M54.5 77c3-2.6 8-2.6 11 0"
            fill="none"
            stroke="#6B3B28"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
        </>
      );
    case "surprised":
      return (
        <>
          <g className={eyeClass}>
            <circle cx="49.5" cy="55.5" r="2.6" fill="#1C1715" />
            <circle cx="70.5" cy="55.5" r="2.6" fill="#1C1715" />
          </g>
          <path
            d="M43 41.5l12-2.5M77 41.5l-12-2.5"
            fill="none"
            stroke="#3B3532"
            strokeWidth="3"
            strokeLinecap="round"
          />
          <ellipse cx="60" cy="76" rx="2.8" ry="3.2" fill="#6B3B28" />
        </>
      );
    case "won_over":
      return (
        <>
          <path
            d="M46.5 56.3c1.5-2.6 4.5-2.6 6 0M67.5 56.3c1.5-2.6 4.5-2.6 6 0"
            fill="none"
            stroke="#1C1715"
            strokeWidth="1.7"
            strokeLinecap="round"
          />
          <path d="M43 45l12-2M77 45l-12-2" fill="none" stroke="#3B3532" strokeWidth="3" strokeLinecap="round" />
          <path d="M53 73.5c4.5 6.5 9.5 6.5 14 0z" fill="#6B3B28" />
        </>
      );
    case "pleased":
      return (
        <>
          <g className={eyeClass}>
            <circle cx="49.5" cy="55.5" r="1.9" fill="#1C1715" />
            <circle cx="70.5" cy="55.5" r="1.9" fill="#1C1715" />
          </g>
          <path d="M43 45l12-2M77 45l-12-2" fill="none" stroke="#3B3532" strokeWidth="3" strokeLinecap="round" />
          <path
            d="M53 74c4.5 4 9.5 4 14 0"
            fill="none"
            stroke="#6B3B28"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
        </>
      );
    case "listening":
    default:
      return (
        <>
          <g className={eyeClass}>
            <circle cx="49.5" cy="55.5" r="1.9" fill="#1C1715" />
            <circle cx="70.5" cy="55.5" r="1.9" fill="#1C1715" />
          </g>
          <path d="M43 45l12-2M77 45l-12-2" stroke="#3B3532" strokeWidth="3" strokeLinecap="round" />
        </>
      );
  }
}

function MurthyExpression({ face, blink }: { face: FaceExpression; blink: boolean }) {
  const eyeClass = blink && face !== "won_over" ? "avatar-eyes-blink" : undefined;
  switch (face) {
    case "unmoved":
      return (
        <>
          <g className={eyeClass}>
            <circle cx="53.8" cy="52.4" r="1.9" fill="#1C1510" />
            <circle cx="69.8" cy="52.4" r="1.9" fill="#1C1510" />
          </g>
          <path d="M46 46.5h9M74 46.5h-9" fill="none" stroke="#E4DFD6" strokeWidth="2.8" strokeLinecap="round" />
          <path d="M55 75.5h10" fill="none" stroke="#5E3820" strokeWidth="2.2" strokeLinecap="round" />
        </>
      );
    case "hurt":
      return (
        <>
          <g className={eyeClass}>
            <circle cx="50.2" cy="54.6" r="1.9" fill="#1C1510" />
            <circle cx="66.2" cy="54.6" r="1.9" fill="#1C1510" />
          </g>
          <path d="M46 44.5l9 3.2M74 44.5l-9 3.2" fill="none" stroke="#E4DFD6" strokeWidth="2.8" strokeLinecap="round" />
          <path
            d="M54.5 77c3-2.6 8-2.6 11 0"
            fill="none"
            stroke="#5E3820"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
        </>
      );
    case "surprised":
      return (
        <>
          <g className={eyeClass}>
            <circle cx="52" cy="54" r="2.6" fill="#1C1510" />
            <circle cx="68" cy="54" r="2.6" fill="#1C1510" />
          </g>
          <path
            d="M46 44.5c3-2.6 7-2.6 9-1.4M74 44.5c-3-2.6-7-2.6-9-1.4"
            fill="none"
            stroke="#E4DFD6"
            strokeWidth="2.8"
            strokeLinecap="round"
          />
          <ellipse cx="60" cy="76" rx="2.8" ry="3.2" fill="#5E3820" />
        </>
      );
    case "won_over":
      return (
        <>
          <path
            d="M49 54.8c1.5-2.6 4.5-2.6 6 0M65 54.8c1.5-2.6 4.5-2.6 6 0"
            fill="none"
            stroke="#1C1510"
            strokeWidth="1.7"
            strokeLinecap="round"
          />
          <path
            d="M46 47c3-2 7-2 9-1M74 47c-3-2-7-2-9-1"
            fill="none"
            stroke="#E4DFD6"
            strokeWidth="2.8"
            strokeLinecap="round"
          />
          <path d="M53 73.5c4.5 6.5 9.5 6.5 14 0z" fill="#5E3820" />
        </>
      );
    case "pleased":
      return (
        <>
          <g className={eyeClass}>
            <circle cx="52" cy="54" r="1.9" fill="#1C1510" />
            <circle cx="68" cy="54" r="1.9" fill="#1C1510" />
          </g>
          <path
            d="M46 47c3-2 7-2 9-1M74 47c-3-2-7-2-9-1"
            fill="none"
            stroke="#E4DFD6"
            strokeWidth="2.8"
            strokeLinecap="round"
          />
          <path
            d="M53 74c4.5 4 9.5 4 14 0"
            fill="none"
            stroke="#5E3820"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
        </>
      );
    case "listening":
    default:
      return (
        <>
          <g className={eyeClass}>
            <circle cx="52" cy="54" r="1.9" fill="#1C1510" />
            <circle cx="68" cy="54" r="1.9" fill="#1C1510" />
          </g>
          <path
            d="M46 47c3-2 7-2 9-1M74 47c-3-2-7-2-9-1"
            fill="none"
            stroke="#E4DFD6"
            strokeWidth="2.8"
            strokeLinecap="round"
          />
          <path
            d="M54 74c4 2.5 8 2.5 12 0"
            fill="none"
            stroke="#5E3820"
            strokeWidth="2"
            strokeLinecap="round"
          />
        </>
      );
  }
}

export function NpcAvatar({
  scenarioId,
  face = "listening",
  size = 56,
  blink = false,
  className,
}: {
  scenarioId: ScenarioId;
  face?: FaceExpression;
  size?: number;
  blink?: boolean;
  className?: string;
}) {
  const uid = useId();
  const clipId = `npc-clip-${uid.replace(/:/g, "")}`;
  const headTransform = HEAD_TILT[face] ?? HEAD_TILT.listening;
  const headStyle: React.CSSProperties = {
    transformOrigin: "60px 92px",
    transform: headTransform,
    transition: "transform 280ms cubic-bezier(0.22, 1, 0.36, 1)",
  };

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 120 120"
      aria-hidden="true"
      className={className}
      style={{ display: "block", borderRadius: "50%", flexShrink: 0 }}
    >
      <defs>
        <clipPath id={clipId}>
          <circle cx="60" cy="60" r="60" />
        </clipPath>
      </defs>

      <g clipPath={`url(#${clipId})`}>
        {scenarioId === "raise" && (
          <>
            <rect width="120" height="120" fill="#2B4A3D" />
            <g style={headStyle}>
              <path
                d="M33 62c-3-30 10-44 28-44s30 14 27 44c-1 12 2 20 4 26H29c3-7 5-14 4-26z"
                fill="#15110F"
              />
            </g>
            <path d="M14 124c2-24 18-33 46-33s44 9 46 33z" fill="#8FB8A4" />
            <path d="M51 74h18v20c0 5-4 9-9 9s-9-4-9-9z" fill="#B57B57" />
            <g style={headStyle}>
              <path d="M42 50c0-14 7-22 18-22s18 8 18 22c0 17-8 30-18 30S42 67 42 50z" fill="#C98E68" />
              <path
                d="M41 52c0-17 8-25 19-25s20 8 20 25c-5-3-9-9-11-15-6 8-17 12-28 15z"
                fill="#15110F"
              />
              <MeeraExpression face={face} blink={blink} />
            </g>
            <path d="M46 94l14 22 14-22" fill="none" stroke="#1E3A2F" strokeWidth="3" />
          </>
        )}

        {scenarioId === "papa" && (
          <>
            <rect width="120" height="120" fill="#5A2F33" />
            <path d="M10 124c2-25 20-34 50-34s48 9 50 34z" fill="#D8C6A6" />
            <path d="M40 91l20 33 20-33 9 4-8 29H39l-8-29z" fill="#8C4A44" />
            <path d="M50 74h20v19l-10 10-10-10z" fill="#9E6844" />
            <g style={headStyle}>
              <circle cx="37" cy="56" r="5.5" fill="#B0784F" />
              <circle cx="83" cy="56" r="5.5" fill="#B0784F" />
              <path d="M38 50c0-15 9-24 22-24s22 9 22 24c0 19-9 32-22 32S38 69 38 50z" fill="#B9805A" />
              <path
                d="M36 52c-3-21 8-33 25-33 15 0 26 11 23 33-2-6-4-11-7-15-9 2-23 1-31-3-4 5-8 11-10 18z"
                fill="#3B3532"
              />
              <path
                d="M36 52c0-6 2-10 5-14l1 12zM84 52c0-6-2-10-5-14l-1 12z"
                fill="#8E8781"
              />
              <g fill="none" stroke="#1C1715" strokeWidth="2.6">
                <rect x="42" y="49" width="15" height="12" rx="4" />
                <rect x="63" y="49" width="15" height="12" rx="4" />
                <path d="M57 54h6" />
              </g>
              <PapaExpression face={face} blink={blink} />
              <path
                d="M60 66c-4-3-12-2-16 6 6 1 12 1 16-2 4 3 10 3 16 2-4-8-12-9-16-6z"
                fill="#3B3532"
              />
            </g>
          </>
        )}

        {scenarioId === "deposit" && (
          <>
            <rect width="120" height="120" fill="#5A4A22" />
            <path d="M12 124c2-24 19-33 48-33s46 9 48 33z" fill="#EDE8DC" />
            <path d="M50 75h20v17l-10 9-10-9z" fill="#80512F" />
            <path d="M46 90l14 13 14-13 5 4-10 14-9-6-9 6-10-14z" fill="#FFFDF6" />
            <g style={headStyle}>
              <circle cx="36.5" cy="57" r="5.5" fill="#8C5A36" />
              <circle cx="83.5" cy="57" r="5.5" fill="#8C5A36" />
              <path d="M38 50c0-17 9-27 22-27s22 10 22 27c0 19-9 32-22 32S38 69 38 50z" fill="#96633D" />
              <path
                d="M38 60c-6-7-6-19-1-26 2 5 3 10 3 16zM82 60c6-7 6-19 1-26-2 5-3 10-3 16z"
                fill="#E4DFD6"
              />
              <MurthyExpression face={face} blink={blink} />
              <path
                d="M60 66c-3-2-9-1-12 3 4 2 9 1 12-1 3 2 8 3 12 1-3-4-9-5-12-3z"
                fill="#E4DFD6"
              />
            </g>
            <path d="M80 104v12M86 104v12" stroke="#33518A" strokeWidth="2.5" />
          </>
        )}
      </g>
    </svg>
  );
}

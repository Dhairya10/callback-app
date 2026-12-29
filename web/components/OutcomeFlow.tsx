"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  NO_NAME,
  TRICKS_BY_ID,
  formatTimer,
  outcomeBackground,
  ownerName,
  pronoun,
  spokenName,
  type CallResultPayload,
  type DebriefMoment,
  type DebriefPayload,
  type FaceExpression,
  type MomentMark,
  type OutcomeColor,
  type Person,
  type TrickId,
} from "@/lib/characters";
import type { DebriefStatus } from "@/hooks/useCallSession";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import { trackEvent } from "@/lib/telemetry";
import { RoundFace } from "./CharacterAvatar";
import { RightChevronIcon, ThoughtArrowIcon } from "./Icons";

const RING_LENGTH = 628.3;
const FACE_MS = 900;
const RING_CLOSE_MS = 400;
const MORPH_MS = 900;
/** The small face in the header of the thoughts: its center from the top left, and its size. */
const HEADER_FACE = { x: 52, y: 64, scale: 64 / 180 };

const MARKS: Record<MomentMark, { color: string; className: string; spoken: string }> = {
  green: { color: "#7BD88F", className: "mark-green", spoken: "(worked) " },
  amber: { color: "#F2C46D", className: "mark-amber", spoken: "(missed) " },
  red: { color: "#F2827C", className: "mark-red", spoken: "(hurt) " },
};

const they = (person: Person) => (person.name === NO_NAME ? "they were" : `${person.name} was`);

/** Call again is always left, Home always right. The outcome decides which one is solid. */
function AgainOrHome({
  color,
  onCallAgain,
  onGoHome,
}: {
  color: OutcomeColor;
  onCallAgain: () => void;
  onGoHome: () => void;
}) {
  const won = color === "green";
  return (
    <div className="btn-row-2">
      <button type="button" className={won ? "btn-outline" : "btn-primary"} onClick={onCallAgain}>
        Call again
      </button>
      <button type="button" className={won ? "btn-primary" : "btn-outline"} onClick={onGoHome}>
        Home
      </button>
    </div>
  );
}

export function ResultScreen({
  person,
  result,
  onSeeThoughts,
  onCallAgain,
  onGoHome,
}: {
  person: Person;
  result: CallResultPayload;
  onSeeThoughts: () => void;
  onCallAgain: () => void;
  onGoHome: () => void;
}) {
  return (
    // A color says how the call went. With too little said there is nothing to say, so it stays black.
    <main
      className="screen outcome"
      style={{ backgroundColor: result.debriefEligible ? outcomeBackground(result.color) : undefined }}
    >
      <p className="outcome-timer">Call ended · {formatTimer(result.durationSec)}</p>
      <div className="outcome-center">
        <RoundFace faceId={person.faceId} size={180} blink />
        <h1 role="status">{result.headline}</h1>
      </div>
      <div className="outcome-actions">
        {result.debriefEligible ? (
          <button type="button" className="btn-primary btn-tight" onClick={onSeeThoughts}>
            See what {they(person)} thinking
          </button>
        ) : (
          <>
            <p className="outcome-short">Say a little more next time to see what {they(person)} thinking.</p>
            <AgainOrHome color={result.color} onCallAgain={onCallAgain} onGoHome={onGoHome} />
          </>
        )}
      </div>
    </main>
  );
}

/**
 * The ring fills to about 85% in 3 seconds, then keeps creeping. The face goes through the faces
 * from the call. Once the thoughts are ready, the ring closes and the face flies up into their header.
 */
export function WaitReactScreen({
  person,
  result,
  debrief,
  debriefStatus,
  onReady,
  onFailed,
}: {
  person: Person;
  result: CallResultPayload;
  debrief: DebriefPayload | null;
  debriefStatus: DebriefStatus;
  onReady: () => void;
  onFailed: () => void;
}) {
  const reducedMotion = useReducedMotion();
  const [face, setFace] = useState<FaceExpression>("listening");
  const [opening, setOpening] = useState(false);
  const [flight, setFlight] = useState<string | null>(null);
  const ringRef = useRef<SVGCircleElement | null>(null);
  const faceRef = useRef<HTMLDivElement | null>(null);
  const callbacksRef = useRef({ onReady, onFailed });
  callbacksRef.current = { onReady, onFailed };

  useEffect(() => {
    if (opening) return;
    if (reducedMotion) {
      setFace(result.waitFaces[result.waitFaces.length - 1]);
      return;
    }
    const timers = result.waitFaces.map((f, i) => setTimeout(() => setFace(f), 400 + i * FACE_MS));
    return () => timers.forEach(clearTimeout);
  }, [opening, reducedMotion, result.waitFaces]);

  useEffect(() => {
    const ring = ringRef.current;
    if (!ring || opening) return;
    const draw = (progress: number) => ring.setAttribute("stroke-dashoffset", String(RING_LENGTH * (1 - progress)));
    if (reducedMotion) {
      draw(0.85);
      return;
    }
    const started = performance.now();
    let frame = 0;
    const tick = (now: number) => {
      const s = (now - started) / 1000;
      draw(s <= 3 ? 0.85 * (1 - (1 - s / 3) ** 2) : 0.85 + 0.11 * (1 - Math.exp(-(s - 3) / 7.5)));
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [opening, reducedMotion]);

  useEffect(() => {
    if (debriefStatus === "failed") callbacksRef.current.onFailed();
    if (debriefStatus !== "ready") return;
    if (reducedMotion) {
      callbacksRef.current.onReady();
      return;
    }
    setOpening(true);
    ringRef.current?.setAttribute("stroke-dashoffset", "0");
    const fly = setTimeout(() => {
      const box = faceRef.current?.getBoundingClientRect();
      const screen = faceRef.current?.closest(".screen")?.getBoundingClientRect();
      if (!box || !screen) return;
      const dx = screen.left + HEADER_FACE.x - (box.left + box.width / 2);
      const dy = screen.top + HEADER_FACE.y - (box.top + box.height / 2);
      setFace("listening");
      setFlight(`translate(${dx}px, ${dy}px) scale(${HEADER_FACE.scale})`);
    }, RING_CLOSE_MS);
    const done = setTimeout(() => callbacksRef.current.onReady(), RING_CLOSE_MS + MORPH_MS);
    return () => {
      clearTimeout(fly);
      clearTimeout(done);
    };
  }, [debriefStatus, reducedMotion]);

  const flying = flight !== null;
  return (
    <main className="screen outcome" style={{ backgroundColor: outcomeBackground(result.color) }}>
      <p className={`outcome-timer fades ${flying ? "is-gone" : ""}`}>Call ended · {formatTimer(result.durationSec)}</p>
      <div className="outcome-center">
        <div ref={faceRef} className="wait-face" style={{ transform: flight ?? undefined }}>
          <svg
            className={`wait-ring fades ${flying ? "is-gone" : ""}`}
            width="208"
            height="208"
            viewBox="0 0 208 208"
            fill="none"
            strokeWidth="6"
            aria-hidden="true"
          >
            <circle cx="104" cy="104" r="100" stroke="rgba(242,242,240,0.2)" />
            <circle
              ref={ringRef}
              cx="104"
              cy="104"
              r="100"
              stroke="#F2F2F0"
              strokeDasharray={RING_LENGTH}
              strokeDashoffset={RING_LENGTH}
              style={{ transition: opening ? `stroke-dashoffset ${RING_CLOSE_MS}ms ease-in-out` : undefined }}
            />
          </svg>
          <RoundFace faceId={person.faceId} face={face} size={180} blink />
        </div>
        <p className={`wait-text fades ${flying ? "is-gone" : ""}`} role="status">
          {ownerName(person.name)} thoughts are coming up…
        </p>
      </div>
      <div className="outcome-actions" style={{ height: 80 }} />
      {flying && debrief && (
        <div className="wait-opening" aria-hidden="true">
          <DebriefHeader person={person} color={result.color} hideFace />
          <div className="wait-opening-body">
            <Moments person={person} moments={debrief.moments} />
          </div>
        </div>
      )}
    </main>
  );
}

export function WaitFailedScreen({
  person,
  result,
  onCallAgain,
  onGoHome,
}: {
  person: Person;
  result: CallResultPayload;
  onCallAgain: () => void;
  onGoHome: () => void;
}) {
  return (
    <main className="screen outcome" style={{ backgroundColor: outcomeBackground(result.color) }}>
      <p className="outcome-timer">Call ended · {formatTimer(result.durationSec)}</p>
      <div className="outcome-center">
        <RoundFace faceId={person.faceId} face="unmoved" size={180} blink />
        <p className="wait-text" role="status">
          We couldn’t read {person.name === NO_NAME ? "their" : `${person.name}’s`} mind this time.
        </p>
      </div>
      <div className="outcome-actions">
        <AgainOrHome color={result.color} onCallAgain={onCallAgain} onGoHome={onGoHome} />
      </div>
    </main>
  );
}

function DebriefHeader({ person, color, hideFace = false }: { person: Person; color: OutcomeColor; hideFace?: boolean }) {
  return (
    <header className="debrief-header" style={{ backgroundColor: outcomeBackground(color) }}>
      <span style={{ visibility: hideFace ? "hidden" : undefined, flex: "none" }}>
        <RoundFace faceId={person.faceId} size={64} />
      </span>
      <h1>What {they(person)} thinking</h1>
    </header>
  );
}

function Moments({ person, moments }: { person: Person; moments: DebriefMoment[] }) {
  return (
    <div className="moments">
      {moments.map((moment) => {
        const mark = MARKS[moment.mark] ?? MARKS.amber;
        return (
          <article key={moment.turn_index} className="moment">
            <p className="moment-quote">
              <span className="sr-only">{mark.spoken}</span>
              <span className={mark.className}>“{moment.player_quote}”</span>
            </p>
            <div className="thoughts">
              <div className="thought thought-1">
                <RoundFace faceId={person.faceId} size={36} />
                <p>{moment.thoughts[0]}</p>
              </div>
              <div className="thought thought-2">
                <ThoughtArrowIcon color="#8F8F8A" />
                <p>{moment.thoughts[1]}</p>
              </div>
              <div className="thought thought-3" style={{ color: mark.color }}>
                <ThoughtArrowIcon color={mark.color} />
                <p>{moment.thoughts[2]}</p>
              </div>
            </div>
          </article>
        );
      })}
    </div>
  );
}

function Callout({ kicker, title, onClick }: { kicker: string; title: string; onClick: () => void }) {
  return (
    <button type="button" className="callout" onClick={onClick}>
      <span>
        <span className="callout-kicker">{kicker}</span>
        <span className="callout-title">{title}</span>
      </span>
      <RightChevronIcon color="#A6A6A2" />
    </button>
  );
}

export function DebriefScreen({
  person,
  sessionId,
  result,
  debrief,
  initialScrollY,
  onOpenTrick,
  onOpenDetails,
  onCallAgain,
  onGoHome,
}: {
  person: Person;
  sessionId: string | null;
  result: CallResultPayload;
  debrief: DebriefPayload;
  initialScrollY: number;
  onOpenTrick: (trickId: TrickId, scrollY: number) => void;
  onOpenDetails: () => void;
  onCallAgain: () => void;
  onGoHome: () => void;
}) {
  const trick = result.color !== "green" && debrief.nextTimeTrick ? TRICKS_BY_ID[debrief.nextTimeTrick] : null;
  const eventId = person.custom ? "custom" : person.id;

  useEffect(() => {
    window.scrollTo({ top: initialScrollY, behavior: "instant" });
  }, [initialScrollY]);

  useEffect(() => {
    trackEvent("debrief_viewed", { character_id: eventId, call_session_id: sessionId, outcome: result.outcome });
  }, [eventId, result.outcome, sessionId]);

  return (
    <main className="debrief">
      <DebriefHeader person={person} color={result.color} />
      <Moments person={person} moments={debrief.moments} />
      <div className="debrief-gap" />
      <div className="callouts">
        {trick && (
          <Callout kicker="Next time, try" title={trick.title} onClick={() => onOpenTrick(trick.id, window.scrollY)} />
        )}
        {person.custom && (
          <Callout
            kicker={`Not quite like ${spokenName(person.name)}?`}
            title={`Add more about ${pronoun(person.custom.gender)}`}
            onClick={onOpenDetails}
          />
        )}
      </div>
      <div className="debrief-footer">
        <AgainOrHome
          color={result.color}
          onCallAgain={() => {
            trackEvent("try_again_clicked", {
              character_id: eventId,
              call_session_id: sessionId,
              outcome: result.outcome,
            });
            onCallAgain();
          }}
          onGoHome={onGoHome}
        />
      </div>
    </main>
  );
}

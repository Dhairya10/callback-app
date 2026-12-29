"use client";

import React from "react";
import { FACE_EXPRESSIONS, formatTimer, type Person } from "@/lib/characters";
import { copy, fill } from "@/lib/copy";
import type { CallStatus } from "@/hooks/useCallSession";
import { useRandomFaces } from "@/hooks/useRandomFaces";
import { RoundFace } from "./CharacterAvatar";
import { PhoneIcon } from "./Icons";
import { Sheet } from "./Sheet";

export function EndButton({ onClick }: { onClick: () => void }) {
  return (
    <div className="end-wrap">
      <button type="button" className="end-btn" onClick={onClick} aria-label={copy.call.end}>
        <PhoneIcon size={30} rotated />
      </button>
    </div>
  );
}

/** Calling, on the call, and the moment after it while the AI reads it. */
export function CallScreen({
  person,
  status,
  message,
  elapsedSec,
  asking,
  onEnd,
  onKeepTalking,
  onConfirmEnd,
  onCallAgain,
  onGoHome,
}: {
  person: Person;
  status: CallStatus;
  message: string;
  elapsedSec: number;
  /** "End the call?" is open. */
  asking: boolean;
  onEnd: () => void;
  onKeepTalking: () => void;
  onConfirmEnd: () => void;
  onCallAgain: () => void;
  onGoHome: () => void;
}) {
  const over = status === "ending" || status === "ended";
  const waitingFace = useRandomFaces(FACE_EXPRESSIONS, over);

  if (over) {
    return (
      <main className="screen outcome" style={{ backgroundColor: "#0A0A0A" }}>
        <p className="outcome-timer" role="status">
          {fill(copy.result.callEnded, { time: formatTimer(elapsedSec) })}
        </p>
        <div className="outcome-center">
          <RoundFace faceId={person.faceId} face={waitingFace} size={180} blink />
        </div>
        <div className="outcome-actions" style={{ height: 80 }} />
      </main>
    );
  }

  const failed = status === "failed";
  const ringing = status === "calling" && !message;
  return (
    <main className="screen call">
      <div className="call-top">
        <h1>{person.name}</h1>
        {status === "live" && !message ? (
          <span className="call-status" role="timer" aria-label={copy.call.time}>
            {formatTimer(elapsedSec)}
          </span>
        ) : (
          <span className="call-status" role="status">
            {message || copy.call.calling}
          </span>
        )}
      </div>
      <div className="call-face">
        <div className="call-face-box">
          {ringing && <span className="call-ring" />}
          <RoundFace faceId={person.faceId} size={180} blink={!failed} />
        </div>
      </div>
      {failed ? (
        <div className="call-failed btn-row-2">
          <button type="button" className="btn-primary" onClick={onCallAgain}>
            {copy.buttons.callAgain}
          </button>
          <button type="button" className="btn-outline" onClick={onGoHome}>
            {copy.buttons.home}
          </button>
        </div>
      ) : (
        <EndButton onClick={onEnd} />
      )}
      {asking && status === "live" && (
        <Sheet
          title={copy.call.endQuestion}
          keepLabel={copy.call.keepTalking}
          goLabel={copy.call.endConfirm}
          onKeep={onKeepTalking}
          onGo={onConfirmEnd}
        />
      )}
    </main>
  );
}

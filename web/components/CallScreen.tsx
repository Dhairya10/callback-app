"use client";

import React from "react";
import { formatTimer, type FaceExpression, type Person } from "@/lib/characters";
import type { CallStatus } from "@/hooks/useCallSession";
import { RoundFace } from "./CharacterAvatar";
import { PhoneIcon } from "./Icons";
import { Sheet } from "./Sheet";

export function EndButton({ onClick }: { onClick: () => void }) {
  return (
    <div className="end-wrap">
      <button type="button" className="end-btn" onClick={onClick} aria-label="End the call">
        <PhoneIcon size={30} rotated />
      </button>
    </div>
  );
}

/** Calling, on the call, and the moment after it while the result is being written. */
export function CallScreen({
  person,
  status,
  message,
  elapsedSec,
  face,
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
  face: FaceExpression;
  /** "End the call?" is open. */
  asking: boolean;
  onEnd: () => void;
  onKeepTalking: () => void;
  onConfirmEnd: () => void;
  onCallAgain: () => void;
  onGoHome: () => void;
}) {
  if (status === "ending" || status === "ended") {
    return (
      <main className="screen outcome" style={{ backgroundColor: "#0A0A0A" }}>
        <p className="outcome-timer" role="status">
          Call ended · {formatTimer(elapsedSec)}
        </p>
        <div className="outcome-center">
          <RoundFace faceId={person.faceId} face={face} size={180} blink />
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
          <span className="call-status" role="timer" aria-label="Time on the call">
            {formatTimer(elapsedSec)}
          </span>
        ) : (
          <span className="call-status" role="status">
            {message || "Calling…"}
          </span>
        )}
      </div>
      <div className="call-face">
        <div className="call-face-box">
          {ringing && <span className="call-ring" />}
          <RoundFace faceId={person.faceId} face={face} size={180} blink={!failed} />
        </div>
      </div>
      {failed ? (
        <div className="call-failed btn-row-2">
          <button type="button" className="btn-primary" onClick={onCallAgain}>
            Call again
          </button>
          <button type="button" className="btn-outline" onClick={onGoHome}>
            Home
          </button>
        </div>
      ) : (
        <EndButton onClick={onEnd} />
      )}
      {asking && status === "live" && (
        <Sheet
          title="End the call?"
          keepLabel="Keep talking"
          goLabel="End"
          onKeep={onKeepTalking}
          onGo={onConfirmEnd}
        />
      )}
    </main>
  );
}

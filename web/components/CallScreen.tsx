"use client";

import React from "react";
import { SCENARIOS, formatTimer, type ScenarioId } from "@/lib/scenarios";
import type { CallStatusKind } from "@/hooks/useCallSession";
import { NpcAvatar } from "./CharacterAvatar";
import { ChatBubbleIcon, PhoneIcon } from "./Icons";

export function CallScreen({
  scenarioId,
  status,
  statusText,
  elapsedSec,
  onOpenChat,
  onRequestEndCall,
  onCallAgain,
  onGoHome,
}: {
  scenarioId: ScenarioId;
  status: CallStatusKind;
  statusText: string;
  elapsedSec: number;
  onOpenChat: () => void;
  onRequestEndCall: () => void;
  onCallAgain: () => void;
  onGoHome: () => void;
}) {
  const sc = SCENARIOS[scenarioId];
  const isTerminalError =
    status === "mic_blocked" ||
    status === "mic_missing" ||
    status === "reconnect_failed" ||
    status === "error";

  const showTimer = status === "connected" && !statusText;
  const displaySlot = showTimer ? formatTimer(elapsedSec) : statusText || "Calling…";
  const isAlertLine =
    status === "no_sound" ||
    status === "reconnecting" ||
    status === "reconnected" ||
    isTerminalError;

  return (
    <main className="call-screen">
      <div className="call-identity">
        <NpcAvatar scenarioId={scenarioId} face="listening" size={180} blink={!isTerminalError} />
        <h1 className="call-name">{sc.displayName}</h1>
        <div
          className={`call-status-slot ${isAlertLine ? "call-status-alert" : ""}`}
          role="status"
          aria-live="polite"
        >
          {displaySlot}
        </div>
      </div>

      {isTerminalError ? (
        <div className="btn-row-2">
          <button type="button" className="btn-primary" onClick={onCallAgain}>
            Call again
          </button>
          <button type="button" className="btn-outline" onClick={onGoHome}>
            Home
          </button>
        </div>
      ) : (
        <div className="call-controls">
          <div className="call-action-wrap">
            <button
              type="button"
              className="call-circle-btn call-circle-chat"
              onClick={onOpenChat}
              aria-label="Open chat while call continues"
            >
              <ChatBubbleIcon size={26} />
            </button>
            <span className="call-action-label">Chat</span>
          </div>

          <div className="call-action-wrap">
            <button
              type="button"
              className="call-circle-btn call-circle-end"
              onClick={onRequestEndCall}
              aria-label="End call"
            >
              <PhoneIcon size={26} color="#FFFFFF" rotated />
            </button>
            <span className="call-action-label">End</span>
          </div>
        </div>
      )}
    </main>
  );
}

export function EndCallConfirmModal({
  open,
  onKeepTalking,
  onConfirmEnd,
}: {
  open: boolean;
  onKeepTalking: () => void;
  onConfirmEnd: () => void;
}) {
  if (!open) return null;
  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="end-call-title">
      <div className="modal-sheet">
        <h2 id="end-call-title" className="modal-title">
          End the call?
        </h2>
        <p className="modal-sub">You’ll see how it went.</p>
        <button type="button" className="btn-primary" onClick={onKeepTalking}>
          Keep talking
        </button>
        <button type="button" className="btn-danger" onClick={onConfirmEnd}>
          End
        </button>
      </div>
    </div>
  );
}

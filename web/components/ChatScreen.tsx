"use client";

import React from "react";
import { SCENARIOS, formatTimer, type ScenarioId } from "@/lib/scenarios";
import { NpcAvatar } from "./CharacterAvatar";
import { BackChevronIcon, GoalPinIcon, PhoneIcon } from "./Icons";

export function ChatScreen({
  scenarioId,
  inCall,
  elapsedSec,
  hangupBanner,
  onBack,
  onStartCall,
  onReturnToCall,
  onRequestEndCall,
}: {
  scenarioId: ScenarioId;
  inCall: boolean;
  elapsedSec: number;
  hangupBanner: string | null;
  onBack: () => void;
  onStartCall: () => void;
  onReturnToCall: () => void;
  onRequestEndCall: () => void;
}) {
  const sc = SCENARIOS[scenarioId];

  return (
    <main className="chat-screen">
      {inCall && (
        <div className="incall-topbar" role="region" aria-label="Ongoing voice call">
          <button type="button" className="incall-topbar-return" onClick={onReturnToCall}>
            <span className="incall-topbar-label">
              {hangupBanner || "Tap to return to call"}
            </span>
            {!hangupBanner && (
              <span className="incall-topbar-time">{formatTimer(elapsedSec)}</span>
            )}
          </button>
          <button
            type="button"
            className="incall-end-btn"
            onClick={onRequestEndCall}
            aria-label="End call"
          >
            <PhoneIcon size={20} color="#FFFFFF" rotated />
          </button>
        </div>
      )}

      <header className="chat-header">
        <button
          type="button"
          className="icon-btn"
          onClick={inCall ? onReturnToCall : onBack}
          aria-label={inCall ? "Return to call" : "Back to Home"}
        >
          <BackChevronIcon />
        </button>
        <NpcAvatar scenarioId={scenarioId} face="listening" size={42} />
        <h1 className="chat-header-title">{sc.displayName}</h1>
        <button
          type="button"
          className="chat-call-btn"
          onClick={onStartCall}
          disabled={inCall}
          aria-label={`Call ${sc.npcName}`}
        >
          <PhoneIcon size={20} color="#0A0A0A" />
        </button>
      </header>

      <div className="goal-banner">
        <GoalPinIcon />
        <div>
          <div className="goal-label">Goal</div>
          <div className="goal-text">{sc.goal}</div>
        </div>
      </div>

      <div className="chat-thread">
        <div className="chat-date">{sc.dateLabel}</div>

        {sc.messages.map((msg) => {
          const cls =
            msg.sender === "player"
              ? "chat-bubble chat-bubble-player"
              : "chat-bubble chat-bubble-npc";
          if (msg.bill) {
            return (
              <div key={msg.id} className={cls}>
                <div className="bill-table">
                  {msg.bill.items.map((item, idx) => (
                    <div key={idx} className="bill-row">
                      <span>
                        {item.label}
                        {item.sublabel && (
                          <span className="bill-sublabel">{item.sublabel}</span>
                        )}
                      </span>
                      <span>{item.amount}</span>
                    </div>
                  ))}
                  <div className="bill-divider" />
                  <div className="bill-row bill-total">
                    <span>{msg.bill.totalLabel}</span>
                    <span>{msg.bill.totalAmount}</span>
                  </div>
                </div>
              </div>
            );
          }
          return (
            <div key={msg.id} className={cls}>
              {msg.text}
            </div>
          );
        })}

        {inCall ? (
          <>
            <div className="call-card call-card-missed" aria-label="Missed voice call">
              <div className="call-card-icon call-card-icon-muted">
                <PhoneIcon size={18} color="#F2827C" />
              </div>
              <div>
                <div className="call-card-title">Missed voice call</div>
                <div className="call-card-sub call-card-sub-muted">{sc.missedCallTime}</div>
              </div>
            </div>

            <button
              type="button"
              className="call-card call-card-ongoing"
              onClick={onReturnToCall}
            >
              <div className="call-card-icon call-card-icon-active">
                <PhoneIcon size={18} color="#0A0A0A" />
              </div>
              <div>
                <div className="call-card-title">Voice call</div>
                <div className="call-card-sub call-card-sub-ongoing">Ongoing</div>
              </div>
            </button>
          </>
        ) : (
          <button
            type="button"
            className="call-card call-card-missed"
            onClick={onStartCall}
          >
            <div className="call-card-icon call-card-icon-active">
              <PhoneIcon size={18} color="#0A0A0A" />
            </div>
            <div>
              <div className="call-card-title">Missed voice call</div>
              <div className="call-card-sub">Tap to call back</div>
            </div>
          </button>
        )}
      </div>
    </main>
  );
}

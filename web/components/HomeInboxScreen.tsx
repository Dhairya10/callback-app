"use client";

import React from "react";
import { SCENARIOS, SCENARIO_ORDER, type CharacterId, type ScenarioId } from "@/lib/scenarios";
import { NpcAvatar, PlayerAvatar } from "./CharacterAvatar";
import { LightbulbIcon, RightChevronIcon } from "./Icons";

export function HomeInboxScreen({
  character,
  readChats,
  onOpenTricks,
  onOpenChat,
  onSwitchCharacter,
}: {
  character: CharacterId;
  readChats: Record<ScenarioId, boolean>;
  onOpenTricks: () => void;
  onOpenChat: (scenarioId: ScenarioId) => void;
  onSwitchCharacter: () => void;
}) {
  const charLabel = character === "aditi" ? "Aditi" : "Rohan";

  return (
    <main className="home-screen">
      <header className="home-header">
        <h1 className="home-wordmark">Callback</h1>
        <button
          type="button"
          className="home-avatar-btn"
          onClick={onSwitchCharacter}
          aria-label={`Playing as ${charLabel}. Change character`}
        >
          <PlayerAvatar character={character} variant="circle" size={40} />
        </button>
      </header>

      <button type="button" className="tricks-banner" onClick={onOpenTricks}>
        <span className="tricks-banner-left">
          <LightbulbIcon />
          <span>4 tricks to try before you call</span>
        </span>
        <RightChevronIcon />
      </button>

      <div className="inbox-list" role="list">
        {SCENARIO_ORDER.map((sid) => {
          const sc = SCENARIOS[sid];
          const isRead = Boolean(readChats[sid]);
          return (
            <button
              key={sid}
              type="button"
              role="listitem"
              className="inbox-row"
              onClick={() => onOpenChat(sid)}
            >
              <NpcAvatar scenarioId={sid} face="listening" size={56} />
              <div className="inbox-row-body">
                <div className="inbox-row-top">
                  <span className="inbox-name">{sc.displayName}</span>
                  <span className={`inbox-time ${!isRead ? "inbox-time-unread" : ""}`}>
                    {sc.inboxTime}
                  </span>
                </div>
                <div className="inbox-row-bottom">
                  <span className={`inbox-preview ${!isRead ? "inbox-preview-unread" : ""}`}>
                    {sc.inboxPreview}
                  </span>
                  {!isRead && (
                    <span className="unread-pill" aria-label="1 unread message">
                      1
                    </span>
                  )}
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </main>
  );
}

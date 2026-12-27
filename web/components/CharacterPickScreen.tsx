"use client";

import React from "react";
import type { CharacterId } from "@/lib/scenarios";
import { PlayerAvatar } from "./CharacterAvatar";
import { BackChevronIcon, CheckIcon } from "./Icons";

export function CharacterPickScreen({
  mode,
  currentCharacter,
  onSelect,
  onBack,
}: {
  mode: "pick" | "switch";
  currentCharacter: CharacterId | null;
  onSelect: (character: CharacterId) => void;
  onBack: () => void;
}) {
  return (
    <main className="char-screen">
      <div className="char-topbar">
        {mode === "switch" ? (
          <button type="button" className="icon-btn" onClick={onBack} aria-label="Back">
            <BackChevronIcon />
          </button>
        ) : (
          <div className="welcome-wordmark">Callback</div>
        )}
      </div>

      <h1 className="char-title">Choose your character</h1>

      <div className="char-grid">
        {(["aditi", "rohan"] as CharacterId[]).map((cid) => {
          const isActive = mode === "switch" && currentCharacter === cid;
          const label = cid === "aditi" ? "Aditi" : "Rohan";
          return (
            <button
              key={cid}
              type="button"
              className={`char-card ${isActive ? "char-card-active" : ""}`}
              onClick={() => onSelect(cid)}
              aria-pressed={isActive}
            >
              {isActive && (
                <span className="char-check-badge" aria-label="Selected">
                  <CheckIcon />
                </span>
              )}
              <PlayerAvatar character={cid} variant="card" />
              <div className="char-card-label">{label}</div>
            </button>
          );
        })}
      </div>
    </main>
  );
}

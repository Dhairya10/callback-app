"use client";

import React from "react";
import {
  BUILT_IN_PEOPLE,
  CUSTOM_CHARACTERS_ENABLED,
  customToPerson,
  spokenName,
  type CustomCharacter,
  type Person,
  type PlayerProfile,
} from "@/lib/characters";
import { copy, fill } from "@/lib/copy";
import { FaceArtwork, PORTRAIT, PlayerAvatar, SomeoneElseBadge } from "./CharacterAvatar";
import { DotsIcon, PhoneIcon, PlusIcon, RightChevronIcon } from "./Icons";

export function HomeScreen({
  profile,
  characters,
  onOpenProfile,
  onCall,
  onOpenDetails,
  onCreate,
  onOpenTricks,
}: {
  profile: PlayerProfile;
  characters: CustomCharacter[];
  onOpenProfile: () => void;
  onCall: (person: Person, panel: HTMLElement) => void;
  onOpenDetails: (id: string) => void;
  onCreate: () => void;
  onOpenTricks: () => void;
}) {
  const saved = CUSTOM_CHARACTERS_ENABLED ? characters.map(customToPerson) : [];
  return (
    <main className="screen home">
      <header className="home-header">
        <span className="home-wordmark">{copy.app.name}</span>
        <button
          type="button"
          className="home-avatar"
          onClick={onOpenProfile}
          aria-label={fill(copy.home.openProfile, { name: profile.name })}
        >
          <PlayerAvatar profile={profile} size={44} />
        </button>
      </header>
      <h1 className="home-title">{copy.home.title}</h1>

      <div className={`home-list ${saved.length ? "home-list-saved" : ""}`}>
        {[...saved, ...BUILT_IN_PEOPLE].map((person) => (
          <PersonPanel key={person.id} person={person} onCall={onCall} onOpenDetails={onOpenDetails} />
        ))}
      </div>

      {/* Stays put while the people scroll. */}
      <div className="someone-wrap">
        {CUSTOM_CHARACTERS_ENABLED && (
          <button type="button" className="someone-row" onClick={onCreate}>
            <SomeoneElseBadge />
            <span className="someone-text">
              <span className="someone-title">{copy.home.someoneElse}</span>
              <span className="someone-sub">{copy.home.someoneElseDetail}</span>
            </span>
            <PlusIcon />
          </button>
        )}
      </div>

      <button type="button" className="tricks-bar" onClick={onOpenTricks}>
        {copy.home.tricksBar}
        <RightChevronIcon />
      </button>
    </main>
  );
}

function PersonPanel({
  person,
  onCall,
  onOpenDetails,
}: {
  person: Person;
  onCall: (person: Person, panel: HTMLElement) => void;
  onOpenDetails: (id: string) => void;
}) {
  return (
    <div className="person" style={{ backgroundColor: person.color }}>
      <button
        type="button"
        className="person-panel"
        aria-label={person.callLabel}
        onClick={(e) => onCall(person, e.currentTarget)}
      >
        <FaceArtwork faceId={person.faceId} viewBox={PORTRAIT} className="person-portrait" />
        <span className="person-text">
          <span className={`person-title ${person.title.length > 13 ? "person-title-long" : ""}`}>{person.title}</span>
          <span className="person-line">{person.homeLine}</span>
        </span>
        <span className="person-call">
          <PhoneIcon />
        </span>
      </button>
      {person.custom && (
        <button
          type="button"
          className="person-dots"
          aria-label={fill(copy.character.edit, { name: spokenName(person.name) })}
          onClick={() => onOpenDetails(person.id)}
        >
          <span>
            <DotsIcon />
          </span>
        </button>
      )}
    </div>
  );
}

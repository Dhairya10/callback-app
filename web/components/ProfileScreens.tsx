"use client";

import React, { useState } from "react";
import { MAX_NAME_CHARS, type PlayerGender, type PlayerProfile } from "@/lib/characters";
import { copy, fill } from "@/lib/copy";
import { HERO, PlayerArtwork, PlayerAvatar, initial } from "./CharacterAvatar";
import { BackChevronIcon } from "./Icons";

export function BackButton({ onClick, className = "" }: { onClick: () => void; className?: string }) {
  return (
    <button type="button" className={`back-btn ${className}`} onClick={onClick} aria-label={copy.buttons.back}>
      <BackChevronIcon />
    </button>
  );
}

export function ProfileNameScreen({
  initialName,
  onBack,
  onContinue,
}: {
  initialName: string;
  onBack: () => void;
  onContinue: (name: string) => void;
}) {
  const [name, setName] = useState(initialName);
  const ready = name.trim().length > 0;
  return (
    <main className="screen">
      <div className="screen-top">
        <BackButton onClick={onBack} />
      </div>
      <form
        className="profile-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (ready) onContinue(name.trim());
        }}
      >
        <h1 className="profile-title">
          <label htmlFor="player-name">{copy.profile.askName}</label>
        </h1>
        <input
          id="player-name"
          className="profile-name-input"
          type="text"
          autoComplete="given-name"
          autoCapitalize="words"
          enterKeyHint="next"
          maxLength={MAX_NAME_CHARS}
          placeholder={copy.profile.namePlaceholder}
          value={name}
          onChange={(e) => setName(e.target.value)}
          autoFocus
        />
        <div className="grow" />
        <button type="submit" className="btn-primary" disabled={!ready}>
          {copy.profile.continue}
        </button>
      </form>
    </main>
  );
}

export function ProfileAvatarScreen({
  name,
  onBack,
  onPick,
}: {
  name: string;
  onBack: () => void;
  onPick: (gender: PlayerGender) => void;
}) {
  return (
    <main className="screen">
      <div className="screen-top">
        <BackButton onClick={onBack} />
      </div>
      <h1 className="profile-title profile-title-pick">
        {fill(copy.profile.hello, { name })}
        <br />
        {copy.profile.pickAvatar}
      </h1>
      <div className="pick-tiles">
        {(["woman", "man"] as const).map((gender) => (
          <button
            key={gender}
            type="button"
            className={`pick-tile pick-tile-${gender}`}
            aria-label={copy.profile[gender]}
            onClick={() => onPick(gender)}
          >
            <PlayerArtwork gender={gender} viewBox={HERO} preserveAspectRatio="xMidYMin slice" />
          </button>
        ))}
      </div>
      <div className="pick-skip">
        <button type="button" className="text-link" onClick={() => onPick("none")}>
          {copy.profile.skip}
        </button>
      </div>
    </main>
  );
}

const AVATAR_CHOICES: { gender: PlayerGender; label: string }[] = [
  { gender: "woman", label: copy.profile.woman },
  { gender: "man", label: copy.profile.man },
  { gender: "none", label: copy.profile.noPicture },
];

export function ProfileEditScreen({
  profile,
  onBack,
  onSave,
}: {
  profile: PlayerProfile;
  onBack: () => void;
  onSave: (profile: PlayerProfile) => void;
}) {
  const [name, setName] = useState(profile.name);
  const [gender, setGender] = useState<PlayerGender>(profile.gender);
  const ready = name.trim().length > 0;
  return (
    <main className="screen screen-scroll">
      <div className={`profile-hero profile-hero-${gender}`}>
        {gender === "none" ? (
          <span className="profile-hero-initial" aria-hidden="true">
            {initial(name)}
          </span>
        ) : (
          <PlayerArtwork gender={gender} viewBox={HERO} preserveAspectRatio="xMidYMax meet" />
        )}
        <BackButton onClick={onBack} className="profile-hero-back" />
      </div>
      <form
        className="profile-edit-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (ready) onSave({ name: name.trim(), gender });
        }}
      >
        <div className="profile-edit-name">
          <label htmlFor="edit-name">{copy.profile.yourName}</label>
          <input
            id="edit-name"
            type="text"
            autoComplete="given-name"
            autoCapitalize="words"
            maxLength={MAX_NAME_CHARS}
            placeholder={copy.profile.yourName}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        <fieldset className="profile-edit-avatars">
          <legend className="sr-only">{copy.profile.yourAvatar}</legend>
          {AVATAR_CHOICES.map((c) => (
            <label key={c.gender} className="ring-radio ring-radio-lg">
              <input
                type="radio"
                name="who"
                aria-label={c.label}
                checked={gender === c.gender}
                onChange={() => setGender(c.gender)}
              />
              <PlayerAvatar profile={{ name, gender: c.gender }} size={84} />
            </label>
          ))}
        </fieldset>
        <div className="grow" />
        <div className="profile-edit-save">
          <button type="submit" className="btn-primary" disabled={!ready}>
            {copy.buttons.save}
          </button>
        </div>
      </form>
    </main>
  );
}

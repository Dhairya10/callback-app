"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  CUSTOM_FACE_LABELS,
  MAX_DESCRIPTION_CHARS,
  MAX_NAME_CHARS,
  facesFor,
  spokenName,
  type CustomCharacter,
  type CustomFaceId,
} from "@/lib/characters";
import type { CreateStatus } from "@/hooks/useCreateSession";
import { FaceArtwork, HERO, RoundFace } from "./CharacterAvatar";
import { EndButton } from "./CallScreen";
import { PencilIcon, PhoneIcon } from "./Icons";
import { BackButton } from "./ProfileScreens";
import { Sheet } from "./Sheet";

const BAR_HEIGHTS = [22, 40, 56, 40, 22];
const BAR_WEIGHTS = [0.8, 0.95, 1, 0.9, 0.75];

/** Five white bars that move with whoever is speaking. */
function VoiceBars({ getLevel, active }: { getLevel: () => number; active: boolean }) {
  const barsRef = useRef<(HTMLSpanElement | null)[]>([]);
  useEffect(() => {
    if (!active) return;
    let frame = 0;
    const draw = (now: number) => {
      const level = getLevel();
      barsRef.current.forEach((bar, i) => {
        const sway = 0.82 + 0.18 * Math.sin(now / 110 + i * 1.7);
        if (bar) bar.style.transform = `scaleY(${0.25 + 0.75 * Math.min(1, level * BAR_WEIGHTS[i] * sway)})`;
      });
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(frame);
      barsRef.current.forEach((bar) => bar && (bar.style.transform = ""));
    };
  }, [active, getLevel]);
  return (
    <div className="voice-bars" aria-hidden="true">
      {BAR_HEIGHTS.map((height, i) => (
        <span
          key={i}
          ref={(el) => {
            barsRef.current[i] = el;
          }}
          style={{ height }}
        />
      ))}
    </div>
  );
}

export function CreateCallScreen({
  status,
  line,
  message,
  getLevel,
  onEnd,
  onTryAgain,
  onGoHome,
}: {
  status: CreateStatus;
  /** What the app is saying right now. */
  line: string;
  message: string;
  getLevel: () => number;
  onEnd: () => void;
  onTryAgain: () => void;
  onGoHome: () => void;
}) {
  const unwritten = status === "unwritten";
  const stopped = unwritten || status === "failed";
  const text = unwritten ? "We couldn’t create them this time." : line;
  return (
    <main className="screen create-call">
      <div className="create-call-text">
        <h1 aria-live="polite" key={text} className={text.length > 28 ? "is-long" : ""}>
          {text}
        </h1>
        {message && (
          <p className="create-call-status" role="status">
            {message}
          </p>
        )}
      </div>
      {stopped ? (
        <div className="call-failed btn-row-2">
          <button type="button" className="btn-primary" onClick={onTryAgain}>
            {unwritten ? "Try again" : "Call again"}
          </button>
          <button type="button" className="btn-outline" onClick={onGoHome}>
            Home
          </button>
        </div>
      ) : (
        <>
          <VoiceBars getLevel={getLevel} active={status === "live"} />
          {status === "writing" ? <div className="end-wrap end-wrap-empty" /> : <EndButton onClick={onEnd} />}
        </>
      )}
    </main>
  );
}

/** What we wrote down: right after the conversation (`review`), or any time later. */
export function CharacterTextScreen({
  character,
  review,
  onBack,
  onEdit,
  onCall,
  onSaveForLater,
}: {
  character: CustomCharacter;
  review: boolean;
  onBack: () => void;
  onEdit: () => void;
  onCall: () => void;
  onSaveForLater: () => void;
}) {
  return (
    <main className="screen">
      <div className="character-hero">
        <FaceArtwork faceId={character.faceId} viewBox={HERO} preserveAspectRatio="xMidYMax meet" background={false} />
        {!review && <BackButton onClick={onBack} className="character-hero-back" />}
        <button
          type="button"
          className="character-pencil"
          onClick={onEdit}
          aria-label={`Edit ${spokenName(character.name)}`}
        >
          <PencilIcon />
        </button>
      </div>
      <div className="character-text">
        <h1>{character.name}</h1>
        <p>{character.description}</p>
      </div>
      <div className="character-actions">
        <button type="button" className="btn-primary" onClick={onCall}>
          <PhoneIcon />
          Call {spokenName(character.name)}
        </button>
        {review && (
          <button type="button" className="text-link" onClick={onSaveForLater}>
            Save for later
          </button>
        )}
      </div>
    </main>
  );
}

type OpenSheet = "none" | "discard" | "delete";

export function CharacterEditScreen({
  character,
  backRef,
  onCancel,
  onSave,
  onDelete,
}: {
  character: CustomCharacter;
  /** Filled in here, so the phone's Back button can ask before dropping changes. */
  backRef: React.MutableRefObject<(() => boolean) | null>;
  onCancel: () => void;
  onSave: (edit: { name: string; faceId: CustomFaceId; description: string }) => void;
  onDelete: () => void;
}) {
  const [name, setName] = useState(character.name);
  const [description, setDescription] = useState(character.description);
  const [faceId, setFaceId] = useState<CustomFaceId>(character.faceId);
  const [sheet, setSheet] = useState<OpenSheet>("none");
  const [typing, setTyping] = useState(false);

  const dirty = name !== character.name || description !== character.description || faceId !== character.faceId;
  const ready = name.trim() !== "" && description.trim() !== "";
  const shownName = spokenName(character.name);

  /** True if we stay on this screen. */
  const tryLeave = (): boolean => {
    if (sheet !== "none") {
      setSheet("none");
      return true;
    }
    if (dirty) {
      (document.activeElement as HTMLElement | null)?.blur?.();
      setSheet("discard");
      return true;
    }
    return false;
  };
  useEffect(() => {
    backRef.current = tryLeave;
    return () => {
      backRef.current = null;
    };
  });

  // On a phone the keyboard is open while typing, and "Delete" would sit right on top of it.
  const onFocus = () => setTyping(window.matchMedia("(pointer: coarse)").matches);
  const onBlur = () => setTyping(false);

  return (
    <main className="screen edit">
      <div className="edit-bar">
        <button type="button" onClick={() => !tryLeave() && onCancel()}>
          Cancel
        </button>
        <button
          type="button"
          className="edit-save"
          disabled={!ready}
          onClick={() => onSave({ name: name.trim(), faceId, description: description.trim() })}
        >
          Save
        </button>
      </div>
      <div className="edit-body">
        <div className="edit-hero">
          <FaceArtwork faceId={faceId} viewBox={HERO} preserveAspectRatio="xMidYMax meet" background={false} />
        </div>
        <fieldset className="edit-faces">
          <legend className="sr-only">Avatar</legend>
          {facesFor(character.gender, character.faceId).map((id) => (
            <label key={id} className="ring-radio">
              <input
                type="radio"
                name="face"
                aria-label={CUSTOM_FACE_LABELS[id]}
                checked={faceId === id}
                onChange={() => setFaceId(id)}
              />
              <RoundFace faceId={id} size={44} />
            </label>
          ))}
        </fieldset>
        <div className="edit-card">
          <input
            aria-label="Name"
            type="text"
            autoComplete="off"
            autoCapitalize="words"
            maxLength={MAX_NAME_CHARS}
            value={name}
            onChange={(e) => setName(e.target.value)}
            onFocus={onFocus}
            onBlur={onBlur}
          />
          <textarea
            aria-label={`What ${shownName === "them" ? "they are" : `${shownName} is`} like`}
            maxLength={MAX_DESCRIPTION_CHARS}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            onFocus={onFocus}
            onBlur={onBlur}
          />
        </div>
        {!typing && (
          <div className="edit-delete">
            <button type="button" className="text-link" onClick={() => setSheet("delete")}>
              Delete {shownName}
            </button>
          </div>
        )}
      </div>
      {sheet === "discard" && (
        <Sheet
          title="Discard your changes?"
          keepLabel="Keep editing"
          goLabel="Discard"
          onKeep={() => setSheet("none")}
          onGo={onCancel}
        />
      )}
      {sheet === "delete" && (
        <Sheet
          title={`Delete ${shownName}?`}
          keepLabel="Cancel"
          goLabel="Delete"
          onKeep={() => setSheet("none")}
          onGo={onDelete}
        />
      )}
    </main>
  );
}

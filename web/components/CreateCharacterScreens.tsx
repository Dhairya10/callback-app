"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  CUSTOM_FACE_LABELS,
  MAX_DESCRIPTION_CHARS,
  MAX_NAME_CHARS,
  facesFor,
  spokenName,
  type CharacterDraft,
  type CustomCharacter,
  type CustomFaceId,
} from "@/lib/characters";
import { copy, fill, withName } from "@/lib/copy";
import type { CreateStatus } from "@/hooks/useCreateSession";
import { useRandomFaces } from "@/hooks/useRandomFaces";
import { FaceArtwork, HERO, RoundFace } from "./CharacterAvatar";
import { PencilIcon, PhoneIcon } from "./Icons";
import { BackButton } from "./ProfileScreens";
import { Sheet } from "./Sheet";

const ALL_FACES = Object.keys(CUSTOM_FACE_LABELS) as CustomFaceId[];
const BAR_HEIGHTS = [22, 40, 56, 40, 22];
const BAR_WEIGHTS = [0.8, 0.95, 1, 0.9, 0.75];

/** Five white bars that move with whoever is speaking. */
function VoiceBars({ getLevel, active, hidden }: { getLevel: () => number; active: boolean; hidden: boolean }) {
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
    <div className="voice-bars" aria-hidden="true" style={{ visibility: hidden ? "hidden" : undefined }}>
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

/** Quiet until the green button is tapped. Then the app talks, and the same button ends the call. */
export function CreateCallScreen({
  status,
  line,
  message,
  draft,
  getLevel,
  onBack,
  onStart,
  onEnd,
  onTryAgain,
  onGoHome,
}: {
  status: CreateStatus;
  /** What the app is saying right now. */
  line: string;
  message: string;
  draft: CharacterDraft | null;
  getLevel: () => number;
  onBack: () => void;
  onStart: () => void;
  onEnd: () => void;
  onTryAgain: () => void;
  onGoHome: () => void;
}) {
  if (status === "writing") return <WritingScreen draft={draft} />;

  const waiting = status === "idle" || status === "failed"; // for the tap on the green button
  const unwritten = status === "unwritten";
  const beforeTalking = waiting || status === "connecting";
  const text = unwritten ? copy.create.failed : beforeTalking ? copy.create.intro : line;
  const smallLine = status === "idle" ? copy.create.introDetail : message;
  return (
    <main className="screen create-call">
      {waiting && <BackButton onClick={onBack} className="create-call-back" />}
      <div className="create-call-text">
        <h1 aria-live="polite" key={text} className={text.length > 70 ? "is-longest" : text.length > 28 ? "is-long" : ""}>
          {text}
        </h1>
        {smallLine && (
          <p className="create-call-status" role="status">
            {smallLine}
          </p>
        )}
      </div>
      {unwritten ? (
        <div className="call-failed btn-row-2">
          <button type="button" className="btn-primary" onClick={onTryAgain}>
            {copy.buttons.tryAgain}
          </button>
          <button type="button" className="btn-outline" onClick={onGoHome}>
            {copy.buttons.home}
          </button>
        </div>
      ) : (
        <>
          <VoiceBars getLevel={getLevel} active={status === "live"} hidden={beforeTalking} />
          {status === "ending" ? (
            <div className="end-wrap end-wrap-empty" />
          ) : (
            <div className="end-wrap">
              <button
                type="button"
                className={`end-btn call-toggle ${waiting ? "is-start" : ""}`}
                onClick={waiting ? onStart : onEnd}
                aria-label={waiting ? copy.call.start : copy.call.end}
              >
                <PhoneIcon size={30} />
              </button>
            </div>
          )}
        </>
      )}
    </main>
  );
}

/**
 * The character's screen while it is being written. It opens as soon as the friend has said goodbye:
 * changing faces first, then their own face and name, then the text, sentence by sentence.
 */
function WritingScreen({ draft }: { draft: CharacterDraft | null }) {
  const anyFace = useRandomFaces(ALL_FACES, draft === null);
  const sentences = draft?.description.match(/[^.!?]+[.!?]*\s*/g) ?? [];
  return (
    <main className="screen character" aria-busy="true">
      <div className="character-hero">
        <FaceArtwork faceId={draft?.faceId ?? anyFace} viewBox={HERO} preserveAspectRatio="xMidYMax meet" background={false} />
      </div>
      {draft && <h1 className="character-name character-arrives">{draft.name}</h1>}
      {sentences.length === 0 ? (
        <p className={`character-writing ${draft ? "" : "is-first"}`} role="status">
          {copy.create.writing}
        </p>
      ) : (
        <div className="character-text">
          <div>
            <p>
              {sentences.map((sentence, i) => (
                <span key={i} className="character-arrives">
                  {sentence}
                </span>
              ))}
            </p>
          </div>
        </div>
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
  onBack?: () => void;
  onEdit?: () => void;
  onCall?: () => void;
  onSaveForLater?: () => void;
}) {
  const name = spokenName(character.name);
  return (
    <main className="screen character">
      <div className="character-hero">
        <FaceArtwork faceId={character.faceId} viewBox={HERO} preserveAspectRatio="xMidYMax meet" background={false} />
        {!review && onBack && <BackButton onClick={onBack} className="character-hero-back" />}
        <button
          type="button"
          className="character-pencil"
          onClick={onEdit}
          aria-label={fill(copy.character.edit, { name })}
        >
          <PencilIcon />
        </button>
      </div>
      <h1 className="character-name">{character.name}</h1>
      <Description key={character.id} text={character.description} label={fill(copy.character.about, { name })} />
      <div className="character-actions">
        <button type="button" className="btn-primary" onClick={onCall}>
          <PhoneIcon />
          {fill(copy.character.call, { name })}
        </button>
        {review && (
          <button type="button" className="text-link" onClick={onSaveForLater}>
            {copy.character.saveForLater}
          </button>
        )}
      </div>
    </main>
  );
}

/** The only part that scrolls. The bottom fades out while there is more to read. */
function Description({ text, label }: { text: string; label: string }) {
  const ref = useRef<HTMLDivElement | null>(null);
  const [more, setMore] = useState(false);
  useEffect(() => {
    const box = ref.current;
    if (!box) return;
    const update = () => setMore(box.scrollHeight - box.clientHeight - box.scrollTop > 8);
    update();
    box.addEventListener("scroll", update, { passive: true });
    const resized = new ResizeObserver(update);
    resized.observe(box);
    return () => {
      box.removeEventListener("scroll", update);
      resized.disconnect();
    };
  }, [text]);
  return (
    <div className={`character-text ${more ? "has-more" : ""}`}>
      <div ref={ref} tabIndex={0} role="region" aria-label={label}>
        <p>{text}</p>
      </div>
    </div>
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
          {copy.buttons.cancel}
        </button>
        <button
          type="button"
          className="edit-save"
          disabled={!ready}
          onClick={() => onSave({ name: name.trim(), faceId, description: description.trim() })}
        >
          {copy.buttons.save}
        </button>
      </div>
      <div className={`edit-body ${typing ? "is-typing" : ""}`}>
        <div className="edit-hero">
          <FaceArtwork faceId={faceId} viewBox={HERO} preserveAspectRatio="xMidYMax meet" background={false} />
        </div>
        <fieldset className="edit-faces">
          <legend className="sr-only">{copy.character.avatar}</legend>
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
            aria-label={copy.character.name}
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
            aria-label={withName(copy.character.description, copy.character.descriptionNoName, character.name)}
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
              {fill(copy.character.delete, { name: shownName })}
            </button>
          </div>
        )}
      </div>
      {sheet === "discard" && (
        <Sheet
          title={copy.character.discardQuestion}
          keepLabel={copy.character.keepEditing}
          goLabel={copy.character.discard}
          onKeep={() => setSheet("none")}
          onGo={onCancel}
        />
      )}
      {sheet === "delete" && (
        <Sheet
          title={fill(copy.character.deleteQuestion, { name: shownName })}
          keepLabel={copy.buttons.cancel}
          goLabel={copy.character.deleteConfirm}
          onKeep={() => setSheet("none")}
          onGo={onDelete}
        />
      )}
    </main>
  );
}

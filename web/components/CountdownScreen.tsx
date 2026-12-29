"use client";

import React, { useEffect, useRef, useState } from "react";
import { spokenName, type Person } from "@/lib/characters";
import { copy, fill } from "@/lib/copy";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import { FaceArtwork, PORTRAIT } from "./CharacterAvatar";

export interface PanelRect {
  top: number;
  left: number;
  width: number;
  height: number;
}

const GROW_MS = 300;
const SHRINK_MS = 400;
/** Where the round face sits on the call screen: name block above it, End button below. */
const CALL_TOP = 142;
const CALL_BOTTOM = 120;
const CALL_FACE = 180;

/** 3, 2, 1. It is here to catch a wrong tap, so nothing starts until it's over. */
export function CountdownScreen({
  person,
  from,
  onDone,
  onCancel,
}: {
  person: Person;
  /** The panel that was tapped, if there was one. */
  from: PanelRect | null;
  onDone: () => void;
  onCancel: () => void;
}) {
  const [digit, setDigit] = useState(3);
  const [leaving, setLeaving] = useState(false);
  const [hidden, setHidden] = useState(false);
  const reducedMotion = useReducedMotion();
  const panelRef = useRef<HTMLDivElement | null>(null);
  const portraitRef = useRef<SVGSVGElement | null>(null);
  const onDoneRef = useRef(onDone);
  onDoneRef.current = onDone;

  // The tapped panel grows to fill the screen.
  useEffect(() => {
    const panel = panelRef.current;
    if (!panel || !from || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const box = panel.getBoundingClientRect();
    const inset = [
      from.top - box.top,
      box.right - (from.left + from.width),
      box.bottom - (from.top + from.height),
      from.left - box.left,
    ].map((v) => `${Math.max(0, v)}px`);
    const grow = panel.animate([{ clipPath: `inset(${inset.join(" ")})` }, { clipPath: "inset(0px 0px 0px 0px)" }], {
      duration: GROW_MS,
      easing: "cubic-bezier(.3,0,.1,1)",
    });
    return () => grow.cancel();
  }, [from]);

  useEffect(() => {
    const update = () => setHidden(document.hidden);
    update();
    document.addEventListener("visibilitychange", update);
    return () => document.removeEventListener("visibilitychange", update);
  }, []);

  useEffect(() => {
    if (hidden || leaving) return;
    const t = setTimeout(() => (digit > 1 ? setDigit(digit - 1) : setLeaving(true)), 1000);
    return () => clearTimeout(t);
  }, [digit, hidden, leaving]);

  // After 1, the picture shrinks into the round face of the next screen.
  useEffect(() => {
    if (!leaving) return;
    const panel = panelRef.current;
    const portrait = portraitRef.current;
    const screen = panel?.parentElement;
    if (reducedMotion || !panel || !portrait || !screen) {
      onDoneRef.current();
      return;
    }
    const x = panel.clientWidth / 2;
    const y = CALL_TOP + (screen.clientHeight - CALL_TOP - CALL_BOTTOM) / 2;
    // On a short screen the picture is smaller than the screen is wide.
    const size = Math.min(portrait.clientWidth, portrait.clientHeight);
    const scale = ((CALL_FACE / 120) * 104) / size;
    const radius = CALL_FACE / 2;
    const centre = panel.clientHeight - size / 2;
    const far = Math.hypot(panel.clientWidth, panel.clientHeight);
    // The circle closes around the picture first, then both shrink as one, so the shoulders always fill it.
    const easing = "cubic-bezier(.4,0,.2,1)";
    const timing: KeyframeAnimationOptions = { duration: SHRINK_MS, fill: "forwards" };
    const clip = panel.animate(
      [
        { clipPath: `circle(${far}px at ${x}px ${centre}px)` },
        { clipPath: `circle(${radius / scale}px at ${x}px ${centre}px)`, offset: 0.3, easing },
        { clipPath: `circle(${radius}px at ${x}px ${y}px)` },
      ],
      timing
    );
    const move = portrait.animate(
      [
        { transform: "translate(0px, 0px) scale(1)" },
        { transform: "translate(0px, 0px) scale(1)", offset: 0.3, easing },
        { transform: `translate(0px, ${y - centre}px) scale(${scale})` },
      ],
      timing
    );
    const t = setTimeout(() => onDoneRef.current(), SHRINK_MS);
    return () => {
      clearTimeout(t);
      clip.cancel();
      move.cancel();
    };
  }, [leaving, reducedMotion]);

  return (
    <main className="screen countdown">
      <div ref={panelRef} className="countdown-panel" style={{ backgroundColor: person.color }}>
        <div className={`countdown-words ${leaving ? "is-gone" : ""}`}>
          <p className="countdown-label" role="status">
            {fill(copy.call.countdown, { name: spokenName(person.name) })}
          </p>
          <span key={digit} className={`countdown-digit ${leaving ? "is-gone" : ""}`} aria-live="assertive">
            {digit}
          </span>
        </div>
        <FaceArtwork
          ref={portraitRef}
          faceId={person.faceId}
          viewBox={PORTRAIT}
          preserveAspectRatio="xMidYMax meet"
          background={false}
          className="countdown-portrait"
        />
      </div>
      <div className={`countdown-footer ${leaving ? "is-gone" : ""}`}>
        <button type="button" className="btn-outline" onClick={onCancel} disabled={leaving}>
          {copy.buttons.cancel}
        </button>
      </div>
    </main>
  );
}

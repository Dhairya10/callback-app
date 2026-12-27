"use client";

import React, { useEffect, useRef, useState } from "react";
import { TRICKS, TRICKS_BY_ID, type TrickId } from "@/lib/scenarios";
import { trackEvent } from "@/lib/telemetry";
import { BackChevronIcon, SpeakerIcon } from "./Icons";

export function TricksScreen({
  mode,
  singleTrickId,
  onDone,
}: {
  mode: "carousel" | "single";
  singleTrickId?: TrickId;
  onDone: () => void;
}) {
  const [index, setIndex] = useState(0);
  const [muted, setMuted] = useState(false);
  const [videoFailed, setVideoFailed] = useState<Record<string, boolean>>({});
  const touchStartX = useRef<number | null>(null);

  const trick = mode === "single" && singleTrickId ? TRICKS_BY_ID[singleTrickId] : TRICKS[index];
  const showVideo = !videoFailed[trick.id];

  useEffect(() => {
    trackEvent("trick_card_viewed", {
      trick_id: trick.id,
      source: mode === "single" ? "debrief" : "home",
    });
  }, [mode, trick.id]);

  const goPrev = () => setIndex((i) => Math.max(0, i - 1));
  const goNext = () => setIndex((i) => Math.min(TRICKS.length - 1, i + 1));

  const onTouchStart = (e: React.TouchEvent) => {
    if (mode !== "carousel") return;
    touchStartX.current = e.touches[0].clientX;
  };

  const onTouchEnd = (e: React.TouchEvent) => {
    if (mode !== "carousel" || touchStartX.current === null) return;
    const dx = e.changedTouches[0].clientX - touchStartX.current;
    touchStartX.current = null;
    if (dx < -45) goNext();
    if (dx > 45) goPrev();
  };

  return (
    <main className="tricks-screen" onTouchStart={onTouchStart} onTouchEnd={onTouchEnd}>
      <div className="tricks-topbar">
        <button type="button" className="icon-btn" onClick={onDone} aria-label="Back">
          <BackChevronIcon />
        </button>
      </div>

      {mode === "carousel" && <h1 className="tricks-title">Tricks</h1>}

      {mode === "carousel" && (
        <div className="tricks-progress" aria-label={`Trick ${index + 1} of ${TRICKS.length}`}>
          {TRICKS.map((t, i) => (
            <button
              key={t.id}
              type="button"
              aria-label={`Trick ${i + 1}: ${t.title}`}
              className={`tricks-progress-seg ${i === index ? "tricks-progress-seg-active" : ""}`}
              onClick={() => setIndex(i)}
            />
          ))}
        </div>
      )}

      <article className="trick-card">
        <div className="trick-media-box">
          {showVideo ? (
            <>
              <video
                key={trick.videoSrc}
                className="trick-video"
                src={trick.videoSrc}
                autoPlay
                loop
                playsInline
                muted={muted}
                onError={() => setVideoFailed((prev) => ({ ...prev, [trick.id]: true }))}
              />
              <button
                type="button"
                className="trick-mute-btn"
                aria-label={muted ? "Sound off. Tap to unmute" : "Sound on. Tap to mute"}
                aria-pressed={!muted}
                onClick={() => setMuted((m) => !m)}
              >
                <SpeakerIcon muted={muted} />
              </button>
            </>
          ) : (
            <>
              <div className="trick-poster-tag">{trick.posterCaption}</div>
              <div className="trick-poster-lines">
                {trick.dialogue.map((row, idx) => (
                  <p key={idx} className="trick-poster-line">
                    <span className="trick-poster-speaker">{row.speaker}:</span>
                    {row.line}
                  </p>
                ))}
              </div>
              <div className="trick-poster-hint">{trick.visualHint}</div>
            </>
          )}
        </div>

        <div className="trick-card-body">
          <h2 className="trick-card-h2">{trick.title}</h2>
          <p className="trick-card-desc">{trick.description}</p>

          {mode === "carousel" && (
            <div className="trick-nav-row">
              <button
                type="button"
                className="trick-step-btn"
                onClick={goPrev}
                disabled={index === 0}
              >
                ← Prev
              </button>
              <span style={{ fontSize: 13, color: "#8F8F8A" }}>
                {index + 1} / {TRICKS.length}
              </span>
              <button
                type="button"
                className="trick-step-btn"
                onClick={goNext}
                disabled={index === TRICKS.length - 1}
              >
                Next →
              </button>
            </div>
          )}
        </div>
      </article>

      <div className="trick-footer">
        <button type="button" className="btn-primary" onClick={onDone}>
          Got it
        </button>
      </div>
    </main>
  );
}

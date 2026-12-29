"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { TRICKS, TRICKS_BY_ID, type TrickId } from "@/lib/characters";
import { trackEvent } from "@/lib/telemetry";
import { BackChevronIcon } from "./Icons";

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
  const [videoFailed, setVideoFailed] = useState<Record<string, boolean>>({});
  const touchStartX = useRef<number | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const isSingle = mode === "single";
  const trick = isSingle && singleTrickId ? TRICKS_BY_ID[singleTrickId] : TRICKS[index];
  const hasPrev = !isSingle && index > 0;
  const hasNext = !isSingle && index < TRICKS.length - 1;

  const goPrev = useCallback(() => setIndex((i) => Math.max(0, i - 1)), []);
  const goNext = useCallback(() => setIndex((i) => Math.min(TRICKS.length - 1, i + 1)), []);

  useEffect(() => {
    trackEvent("trick_card_viewed", {
      trick_id: trick.id,
      source: isSingle ? "debrief" : "home",
    });
  }, [isSingle, trick.id]);

  // Play only the active card's silent video, starting from the beginning on every swipe/switch
  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    try {
      v.currentTime = 0;
      const playPromise = v.play();
      if (playPromise && typeof playPromise.catch === "function") {
        playPromise.catch(() => {
          // If phone blocks autoplay, still poster <img> underneath stays visible
        });
      }
    } catch {
      // Ignore
    }
  }, [trick.id]);

  // Keyboard arrow navigation in carousel mode for laptop users
  useEffect(() => {
    if (isSingle) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "ArrowLeft") goPrev();
      if (e.key === "ArrowRight") goNext();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [goNext, goPrev, isSingle]);

  const onTouchStart = (e: React.TouchEvent) => {
    if (isSingle) return;
    touchStartX.current = e.touches[0].clientX;
  };

  const onTouchEnd = (e: React.TouchEvent) => {
    if (isSingle || touchStartX.current === null) return;
    const dx = e.changedTouches[0].clientX - touchStartX.current;
    touchStartX.current = null;
    if (dx < -40) goNext();
    if (dx > 40) goPrev();
  };

  return (
    <main className="tricks-screen" onTouchStart={onTouchStart} onTouchEnd={onTouchEnd}>
      <div className="tricks-topbar">
        <button
          type="button"
          className="tricks-back-btn"
          onClick={onDone}
          aria-label={isSingle ? "Back to your debrief" : "Back"}
        >
          <BackChevronIcon />
        </button>
      </div>

      {!isSingle && (
        <div className="tricks-title-wrap">
          <h1 className="tricks-title">Tricks</h1>
        </div>
      )}

      <div className={`tricks-stage ${isSingle ? "tricks-stage-single" : ""}`}>
        {hasPrev && (
          <button
            type="button"
            className="trick-peek trick-peek-left"
            onClick={goPrev}
            aria-label="Previous trick"
          />
        )}
        {hasNext && (
          <button
            type="button"
            className="trick-peek trick-peek-right"
            onClick={goNext}
            aria-label="Next trick"
          />
        )}

        <article className={`trick-card ${isSingle ? "trick-card-single" : "trick-card-carousel"}`}>
          <div className="trick-media-box">
            <img src={trick.posterSrc} alt="" className="trick-media-layer trick-media-fill" />
            <img
              src={trick.posterSrc}
              alt=""
              className="trick-media-layer"
            />
            {!videoFailed[trick.id] && (
              <video
                key={trick.videoSrc}
                ref={videoRef}
                className="trick-media-layer"
                src={trick.videoSrc}
                poster={trick.posterSrc}
                autoPlay
                muted
                loop
                playsInline
                preload="auto"
                aria-label={trick.videoAriaLabel}
                onError={() => setVideoFailed((prev) => ({ ...prev, [trick.id]: true }))}
              />
            )}
          </div>

          <div className="trick-card-body">
            {isSingle ? (
              <h1 className="trick-card-h2">{trick.title}</h1>
            ) : (
              <h2 className="trick-card-h2">{trick.title}</h2>
            )}
            <p className="trick-card-desc">{trick.description}</p>
          </div>
        </article>
      </div>

      {!isSingle && (
        <div
          className="tricks-dots"
          role="img"
          aria-label={`Trick ${index + 1} of ${TRICKS.length}`}
        >
          {TRICKS.map((t, i) => (
            <button
              key={t.id}
              type="button"
              aria-label={`Trick ${i + 1}: ${t.title}`}
              className={`tricks-dot ${i === index ? "tricks-dot-active" : ""}`}
              onClick={() => setIndex(i)}
            />
          ))}
        </div>
      )}

      <div className="trick-footer">
        <button type="button" className="btn-primary" onClick={onDone}>
          Got it
        </button>
      </div>
    </main>
  );
}

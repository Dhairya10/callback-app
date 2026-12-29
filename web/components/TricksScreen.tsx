"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { TRICKS, TRICKS_BY_ID, type TrickId } from "@/lib/characters";
import { copy, fill } from "@/lib/copy";
import { trackEvent } from "@/lib/telemetry";
import { BackChevronIcon } from "./Icons";

export function TricksScreen({
  mode,
  singleTrickId,
  replayDelayMs,
  onDone,
}: {
  mode: "carousel" | "single";
  singleTrickId?: TrickId;
  /** How long a video holds its last frame before it plays again. */
  replayDelayMs: number;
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

  // Each card's silent video starts from the beginning. When it ends it pauses on the last frame, then plays again.
  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    const playFromStart = () => {
      v.currentTime = 0;
      void v.play().catch(() => {}); // autoplay is blocked: the poster underneath stays visible
    };
    let replay: ReturnType<typeof setTimeout> | undefined;
    const onEnded = () => {
      replay = setTimeout(playFromStart, replayDelayMs);
    };
    v.addEventListener("ended", onEnded);
    playFromStart();
    return () => {
      clearTimeout(replay);
      v.removeEventListener("ended", onEnded);
    };
  }, [trick.id, replayDelayMs]);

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
          aria-label={isSingle ? copy.tricks.backToDebrief : copy.buttons.back}
        >
          <BackChevronIcon />
        </button>
      </div>

      {!isSingle && (
        <div className="tricks-title-wrap">
          <h1 className="tricks-title">{copy.tricks.title}</h1>
        </div>
      )}

      <div className={`tricks-stage ${isSingle ? "tricks-stage-single" : ""}`}>
        {hasPrev && (
          <button
            type="button"
            className="trick-peek trick-peek-left"
            onClick={goPrev}
            aria-label={copy.tricks.previous}
          />
        )}
        {hasNext && (
          <button
            type="button"
            className="trick-peek trick-peek-right"
            onClick={goNext}
            aria-label={copy.tricks.next}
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
          aria-label={fill(copy.tricks.position, { number: index + 1, total: TRICKS.length })}
        >
          {TRICKS.map((t, i) => (
            <button
              key={t.id}
              type="button"
              aria-label={t.title}
              className={`tricks-dot ${i === index ? "tricks-dot-active" : ""}`}
              onClick={() => setIndex(i)}
            />
          ))}
        </div>
      )}

      <div className="trick-footer">
        <button type="button" className="btn-primary" onClick={onDone}>
          {copy.tricks.done}
        </button>
      </div>
    </main>
  );
}

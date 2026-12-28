"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  SCENARIOS,
  TRICKS_BY_ID,
  formatTimer,
  outcomeBackground,
  type CallResultPayload,
  type DebriefPayload,
  type FaceExpression,
  type MomentMark,
  type ScenarioId,
  type TrickId,
} from "@/lib/scenarios";
import type { DebriefStatus } from "@/hooks/useCallSession";
import { trackEvent } from "@/lib/telemetry";
import { NpcAvatar } from "./CharacterAvatar";
import { RightChevronIcon, ThoughtArrowIcon } from "./Icons";

const RING_CIRCUMFERENCE = 628.3;

const MARK_COLORS: Record<MomentMark, string> = {
  green: "#7BD88F",
  red: "#F2827C",
  amber: "#F2C46D",
};

const MARK_SR_LABELS: Record<MomentMark, string> = {
  green: "Worked:",
  red: "Hurt:",
  amber: "Missed clue:",
};

function formatMinDurationPhrase(minSec: number): string {
  const sec = Math.max(1, Math.round(minSec));
  if (sec === 60) return "a minute";
  if (sec % 60 === 0) return `${sec / 60} minutes`;
  return `${sec} seconds`;
}

export function ResultScreen({
  scenarioId,
  result,
  shortCall,
  onSeeThoughts,
  onTryAgain,
  onGoHome,
}: {
  scenarioId: ScenarioId;
  result: CallResultPayload;
  shortCall: boolean;
  onSeeThoughts: () => void;
  onTryAgain: () => void;
  onGoHome: () => void;
}) {
  const sc = SCENARIOS[scenarioId];
  const bg = outcomeBackground(result.color);
  const minPhrase = formatMinDurationPhrase(result.minDebriefSec || 60);

  return (
    <main className="outcome-screen" style={{ backgroundColor: bg }}>
      <div className="outcome-center">
        <div className="avatar-ring-stage">
          <NpcAvatar scenarioId={scenarioId} face="listening" size={180} blink />
        </div>
        <div className="outcome-timer">Call ended · {formatTimer(result.durationSec)}</div>
        <h1 className="outcome-h1">{result.headline}</h1>
        {shortCall && (
          <p className="short-note">
            Talk for {minPhrase} or more to see what {sc.npcName} was thinking.
          </p>
        )}
      </div>

      {shortCall ? (
        <div className="btn-row-2">
          <button type="button" className="btn-primary" onClick={onTryAgain}>
            Try again
          </button>
          <button type="button" className="btn-outline" onClick={onGoHome}>
            Home
          </button>
        </div>
      ) : (
        <button
          type="button"
          className="btn-primary btn-primary-tight"
          onClick={onSeeThoughts}
        >
          See what {sc.npcName} was thinking
        </button>
      )}
    </main>
  );
}

/**
 * WaitReact (#artboard-6f80a9f9f307: "Waiting · then the thoughts open"):
 * - Plain white continuous ring fills clockwise (~85% in 3s, then slows without closing)
 * - 0.4s button/headline fade -> "{Name}'s thoughts are coming up…"
 * - Avatar starts on `listening`, switches up to 3 times (~0.9s each) through `waitFaces`, holds last face
 * - On `debriefStatus === "ready"`: ring closes in 0.4s (skipping unshown faces), then 0.9s morph -> DEBRIEF
 * - Respects `prefers-reduced-motion: reduce`
 */
export function WaitReactScreen({
  scenarioId,
  result,
  debriefStatus,
  onReadyToOpenDebrief,
  onDebriefFailed,
}: {
  scenarioId: ScenarioId;
  result: CallResultPayload;
  debriefStatus: DebriefStatus;
  onReadyToOpenDebrief: () => void;
  onDebriefFailed: () => void;
}) {
  const sc = SCENARIOS[scenarioId];
  const bg = outcomeBackground(result.color);

  const [reducedMotion, setReducedMotion] = useState(false);
  const [ringProgress, setRingProgress] = useState(0);
  const [face, setFace] = useState<FaceExpression>("listening");
  const [closingRing, setClosingRing] = useState(false);
  const [morphingOut, setMorphingOut] = useState(false);

  const triggeredReadyRef = useRef(false);
  const rafRef = useRef<number | null>(null);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const onChange = () => setReducedMotion(mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  // Face switching sequence: Listening -> up to 3 waitFaces (~0.9s each), hold last
  useEffect(() => {
    const seq = result.waitFaces.length > 0 ? result.waitFaces : (["unmoved"] as FaceExpression[]);
    if (reducedMotion) {
      setFace(seq[seq.length - 1]);
      setRingProgress(0.85);
      return;
    }

    const timers: ReturnType<typeof setTimeout>[] = [];
    seq.slice(0, 3).forEach((f, idx) => {
      const t = setTimeout(() => {
        if (!triggeredReadyRef.current) {
          setFace(f);
        }
      }, 400 + idx * 900);
      timers.push(t);
    });

    return () => timers.forEach(clearTimeout);
  }, [reducedMotion, result.waitFaces]);

  // Continuous plain-white progress ring: ~85% in first 3s, then asymptotic crawl (<96%) until debrief_ready
  useEffect(() => {
    if (reducedMotion || closingRing) return;
    const started = performance.now();

    const tick = (now: number) => {
      if (triggeredReadyRef.current) return;
      const elapsedS = (now - started) / 1000;
      let p: number;
      if (elapsedS <= 3.0) {
        // Ease-out quad to 0.85 in 3.0s
        const u = elapsedS / 3.0;
        p = 0.85 * (1 - (1 - u) * (1 - u));
      } else {
        // Slow asymptotic approach from 0.85 toward 0.96 without ever closing early
        const extra = elapsedS - 3.0;
        p = 0.85 + 0.11 * (1 - Math.exp(-extra / 7.5));
      }
      setRingProgress(p);
      rafRef.current = requestAnimationFrame(tick);
    };

    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    };
  }, [closingRing, reducedMotion]);

  // Handle debriefStatus -> ready or failed
  useEffect(() => {
    if (debriefStatus === "failed") {
      onDebriefFailed();
      return;
    }
    if (debriefStatus !== "ready" || triggeredReadyRef.current) return;

    triggeredReadyRef.current = true;
    if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);

    if (reducedMotion) {
      onReadyToOpenDebrief();
      return;
    }

    // 0.4s ring close (skipping unshown faces), then 0.9s morph up into Thoughts
    setClosingRing(true);
    setRingProgress(1);

    const morphTimer = setTimeout(() => {
      setMorphingOut(true);
    }, 400);

    const openTimer = setTimeout(() => {
      onReadyToOpenDebrief();
    }, 1150);

    return () => {
      clearTimeout(morphTimer);
      clearTimeout(openTimer);
    };
  }, [debriefStatus, onDebriefFailed, onReadyToOpenDebrief, reducedMotion]);

  const dashOffset = RING_CIRCUMFERENCE * (1 - Math.min(1, Math.max(0, ringProgress)));

  return (
    <main className="outcome-screen" style={{ backgroundColor: bg }}>
      <div className="outcome-center">
        <div className={`avatar-ring-stage ${morphingOut ? "outcome-morphing-avatar" : ""}`}>
          <svg
            className={`wait-ring-svg ${morphingOut ? "outcome-fade-out" : ""}`}
            width="208"
            height="208"
            viewBox="0 0 208 208"
            aria-hidden="true"
          >
            <circle
              cx="104"
              cy="104"
              r="100"
              fill="none"
              stroke="rgba(242,242,240,0.2)"
              strokeWidth="6"
            />
            <circle
              cx="104"
              cy="104"
              r="100"
              fill="none"
              stroke="#F2F2F0"
              strokeWidth="6"
              strokeDasharray={RING_CIRCUMFERENCE}
              strokeDashoffset={dashOffset}
              style={
                closingRing
                  ? { transition: "stroke-dashoffset 400ms cubic-bezier(0.22, 1, 0.36, 1)" }
                  : undefined
              }
            />
          </svg>
          <NpcAvatar scenarioId={scenarioId} face={face} size={180} blink />
        </div>

        <p
          className={`wait-status-text ${morphingOut ? "outcome-fade-out" : ""}`}
          role="status"
          aria-live="polite"
        >
          {sc.npcName}’s thoughts are coming up…
        </p>
      </div>

      <div style={{ height: 56 }} aria-hidden="true" />
    </main>
  );
}

export function WaitFailedScreen({
  scenarioId,
  result,
  onPlayAgain,
  onGoHome,
}: {
  scenarioId: ScenarioId;
  result: CallResultPayload;
  onPlayAgain: () => void;
  onGoHome: () => void;
}) {
  const sc = SCENARIOS[scenarioId];
  const bg = outcomeBackground(result.color);

  return (
    <main className="outcome-screen" style={{ backgroundColor: bg }}>
      <div className="outcome-center">
        <div className="avatar-ring-stage">
          <NpcAvatar scenarioId={scenarioId} face="unmoved" size={180} />
        </div>
        <p className="wait-status-text">We couldn’t read {sc.npcName}’s mind this time.</p>
      </div>

      <div className="btn-row-2">
        <button type="button" className="btn-outline" onClick={onPlayAgain}>
          Play again
        </button>
        <button type="button" className="btn-primary" onClick={onGoHome}>
          Home
        </button>
      </div>
    </main>
  );
}

export function DebriefScreen({
  scenarioId,
  sessionId,
  result,
  debrief,
  initialScrollY,
  onOpenTrick,
  onReplay,
  onGoHome,
}: {
  scenarioId: ScenarioId;
  sessionId: string | null;
  result: CallResultPayload;
  debrief: DebriefPayload;
  initialScrollY: number;
  onOpenTrick: (trickId: TrickId, scrollY: number) => void;
  onReplay: () => void;
  onGoHome: () => void;
}) {
  const sc = SCENARIOS[scenarioId];
  const headerBg = outcomeBackground(result.color);
  const isRedOutcome = result.color === "red";
  const nextTrick = debrief.nextTimeTrick ? TRICKS_BY_ID[debrief.nextTimeTrick] : null;

  useEffect(() => {
    if (initialScrollY > 0) {
      window.scrollTo({ top: initialScrollY, behavior: "instant" as ScrollBehavior });
    } else {
      window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
    }
  }, [initialScrollY]);

  useEffect(() => {
    trackEvent("debrief_viewed", {
      scenario_id: scenarioId,
      call_session_id: sessionId,
      outcome: result.outcome,
    });
  }, [result.outcome, scenarioId, sessionId]);

  const handleReplay = () => {
    trackEvent("try_again_clicked", {
      scenario_id: scenarioId,
      call_session_id: sessionId,
      outcome: result.outcome,
    });
    onReplay();
  };

  return (
    <main className="debrief-screen">
      <header className="debrief-header" style={{ backgroundColor: headerBg }}>
        <NpcAvatar scenarioId={scenarioId} face="listening" size={64} />
        <div className="debrief-header-meta">
          <div className="outcome-timer">Call ended · {formatTimer(result.durationSec)}</div>
          <h1 className="debrief-h1">{result.headline}</h1>
        </div>
      </header>

      <section className="debrief-sheet" aria-label={`What ${sc.npcName} was thinking`}>
        <div className="debrief-section-label">What {sc.npcName} was thinking</div>

        {debrief.moments.length === 0 ? (
          <p className="debrief-quiet-empty">
            A quiet one. Try one trick next time and see what happens.
          </p>
        ) : (
          debrief.moments.map((moment) => {
            const markColor = MARK_COLORS[moment.mark] ?? "#7BD88F";
            const quoteClass =
              moment.mark === "green"
                ? "quote-mark-green"
                : moment.mark === "amber"
                ? "quote-mark-amber"
                : "quote-mark-red";

            return (
              <article key={moment.turn_index} className="moment-block">
                <p className="moment-quote">
                  <span className="sr-only">{MARK_SR_LABELS[moment.mark]} </span>
                  <span className={quoteClass}>“{moment.player_quote}”</span>
                </p>

                <div className="thought-chain">
                  <div className="thought-step-1">{moment.thoughts[0]}</div>
                  <div className="thought-step-2">
                    <ThoughtArrowIcon color="#8F8F8A" />
                    <span>{moment.thoughts[1]}</span>
                  </div>
                  <div className="thought-step-3" style={{ color: markColor }}>
                    <ThoughtArrowIcon color={markColor} />
                    <span>{moment.thoughts[2]}</span>
                  </div>
                </div>
              </article>
            );
          })
        )}

        {nextTrick && (
          <button
            type="button"
            className="next-trick-card"
            onClick={() => onOpenTrick(nextTrick.id, window.scrollY)}
          >
            <div>
              <div className="next-trick-kicker">Next time, try</div>
              <div className="next-trick-title">{nextTrick.title}</div>
            </div>
            <RightChevronIcon />
          </button>
        )}

        <div className="debrief-footer">
          {isRedOutcome ? (
            <div className="btn-row-2">
              <button type="button" className="btn-primary" onClick={handleReplay}>
                Try again
              </button>
              <button type="button" className="btn-outline" onClick={onGoHome}>
                Home
              </button>
            </div>
          ) : (
            <div className="btn-row-2">
              <button type="button" className="btn-outline" onClick={handleReplay}>
                Play again
              </button>
              <button type="button" className="btn-primary" onClick={onGoHome}>
                Home
              </button>
            </div>
          )}
        </div>
      </section>
    </main>
  );
}

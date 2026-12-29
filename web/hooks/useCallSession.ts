"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Room, RoomEvent } from "livekit-client";
import {
  TRICKS_BY_ID,
  spokenName,
  type CallResultPayload,
  type CustomCharacter,
  type DebriefMoment,
  type DebriefPayload,
  type FaceExpression,
  type Person,
  type PlayerProfile,
  type TrickId,
} from "@/lib/characters";
import { getDistinctId, trackEvent } from "@/lib/telemetry";
import {
  MESSAGES,
  checkMic,
  closeRoom,
  createVoiceRoom,
  fetchSession,
  muteRoom,
  noteMicChanges,
  requestToken,
  sendEndCall,
} from "@/lib/voice";
import { useKeepScreenOn } from "./useKeepScreenOn";

export type CallStatus =
  | "idle"
  | "calling" // the mic question, then ringing
  | "live"
  | "ending" // over, and the result is being written
  | "ended"
  | "failed"; // couldn't start, or the connection never came back

export type DebriefStatus = "idle" | "loading" | "ready" | "failed";

const PICK_UP_TIMEOUT_MS = 35_000;
const RESULT_BY_RPC_MS = 9_000; // the agent takes up to about 8 s to write a result
const DEBRIEF_BY_RPC_MS = 8_000;
const POLL_MS = 2_000;
const POLL_FOR_MS = 30_000;

const FACES: FaceExpression[] = ["listening", "unmoved", "hurt", "surprised", "won_over", "pleased"];
const isFace = (v: unknown): v is FaceExpression => FACES.includes(v as FaceExpression);

function toResult(raw: Record<string, any>, durationSec: unknown): CallResultPayload {
  const faces = (raw.waitFaces ?? raw.wait_faces ?? []) as unknown[];
  const waitFaces = Array.isArray(faces) ? faces.filter(isFace).slice(0, 3) : [];
  return {
    outcome: String(raw.outcome ?? ""),
    color: raw.color === "green" || raw.color === "red" ? raw.color : "amber",
    headline: String(raw.headline || "They were just getting started."),
    durationSec: Number(durationSec) || 0,
    debriefEligible: Boolean(raw.debriefEligible ?? raw.debrief_eligible),
    waitFaces: waitFaces.length ? waitFaces : ["unmoved"],
  };
}

function toDebrief(raw: Record<string, any>): DebriefPayload | null {
  const moments = Array.isArray(raw.moments) ? (raw.moments as DebriefMoment[]) : [];
  if (moments.length === 0) return null;
  const trick = (raw.nextTimeTrick ?? raw.next_time_trick) as TrickId;
  return { moments, nextTimeTrick: TRICKS_BY_ID[trick] ? trick : null };
}

export function useCallSession(options: { onResult: (result: CallResultPayload) => void }) {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [status, setStatusState] = useState<CallStatus>("idle");
  const [message, setMessage] = useState("");
  const [elapsedSec, setElapsedSec] = useState(0);
  const [face, setFace] = useState<FaceExpression>("listening");
  const [result, setResult] = useState<CallResultPayload | null>(null);
  const [debrief, setDebrief] = useState<DebriefPayload | null>(null);
  const [debriefStatus, setDebriefStatus] = useState<DebriefStatus>("idle");

  const onResultRef = useRef(options.onResult);
  onResultRef.current = options.onResult;

  const statusRef = useRef<CallStatus>("idle");
  const runRef = useRef(0); // goes up with every call, so late answers from an old one are ignored
  const roomRef = useRef<Room | null>(null);
  const sessionRef = useRef<string | null>(null);
  const startedAtRef = useRef<number | null>(null);
  const debriefDoneRef = useRef(false);
  const ringtoneRef = useRef<HTMLAudioElement | null>(null);
  const clockRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const timersRef = useRef<Set<ReturnType<typeof setTimeout>>>(new Set());
  const pollingRef = useRef(false);

  const setStatus = useCallback((next: CallStatus) => {
    statusRef.current = next;
    setStatusState(next);
  }, []);

  const later = useCallback((fn: () => void, ms: number) => {
    const t = setTimeout(() => {
      timersRef.current.delete(t);
      fn();
    }, ms);
    timersRef.current.add(t);
    return t;
  }, []);

  const stopClock = useCallback(() => {
    if (clockRef.current) clearInterval(clockRef.current);
    clockRef.current = null;
  }, []);

  const stopRinging = useCallback(() => {
    const el = ringtoneRef.current;
    if (!el) return;
    el.pause();
    el.currentTime = 0;
  }, []);

  /** Call this from a tap. Phones only let a page make sound if it first did so inside a tap. */
  const prepareSound = useCallback(() => {
    if (ringtoneRef.current) return;
    const el = new Audio("/audio/ringtone.mp3");
    el.loop = true;
    el.volume = 0.65;
    el.muted = true;
    ringtoneRef.current = el;
    void el
      .play()
      .then(() => {
        if (el.muted) el.pause();
      })
      .catch(() => {});
  }, []);

  const startRinging = useCallback(() => {
    prepareSound();
    const el = ringtoneRef.current;
    if (!el) return;
    el.muted = false;
    el.currentTime = 0;
    void el.play().catch(() => {});
  }, [prepareSound]);

  const leaveRoom = useCallback(() => {
    const room = roomRef.current;
    roomRef.current = null;
    closeRoom(room);
  }, []);

  /** Forget the current call completely. */
  const reset = useCallback(() => {
    runRef.current += 1;
    timersRef.current.forEach(clearTimeout);
    timersRef.current.clear();
    pollingRef.current = false;
    stopClock();
    stopRinging();
    leaveRoom();
    sessionRef.current = null;
    startedAtRef.current = null;
    debriefDoneRef.current = false;
    setSessionId(null);
    setMessage("");
    setElapsedSec(0);
    setFace("listening");
    setResult(null);
    setDebrief(null);
    setDebriefStatus("idle");
    setStatus("idle");
  }, [leaveRoom, setStatus, stopClock, stopRinging]);

  const fail = useCallback(
    (text: string) => {
      stopClock();
      stopRinging();
      leaveRoom();
      setMessage(text);
      setStatus("failed");
    },
    [leaveRoom, setStatus, stopClock, stopRinging]
  );

  const finishDebrief = useCallback(
    (payload: DebriefPayload | null) => {
      if (debriefDoneRef.current) return;
      debriefDoneRef.current = true;
      setDebrief(payload);
      setDebriefStatus(payload ? "ready" : "failed");
      leaveRoom();
    },
    [leaveRoom]
  );

  const showResult = useCallback(
    (payload: CallResultPayload) => {
      if (statusRef.current === "ended" || statusRef.current === "idle") return;
      stopClock();
      stopRinging();
      muteRoom(roomRef.current);
      setElapsedSec(payload.durationSec);
      setMessage("");
      setResult(payload);
      setStatus("ended");
      if (payload.debriefEligible) setDebriefStatus("loading");
      else leaveRoom();
      onResultRef.current(payload);
    },
    [leaveRoom, setStatus, stopClock, stopRinging]
  );

  /** If the live messages don't make it, read the saved copy instead. */
  const poll = useCallback(() => {
    const sid = sessionRef.current;
    if (!sid || pollingRef.current) return;
    pollingRef.current = true;
    const run = runRef.current;
    let deadline = Date.now() + POLL_FOR_MS;

    const tick = async () => {
      const saved = await fetchSession(sid);
      if (run !== runRef.current) return;
      if (saved?.result && statusRef.current !== "ended") {
        showResult(toResult(saved.result, saved.duration_seconds));
        deadline = Date.now() + POLL_FOR_MS;
      }
      if (saved?.status === "debrief_ready") finishDebrief(toDebrief(saved.debrief ?? {}));
      if (saved?.status === "debrief_failed") finishDebrief(null);

      const done = statusRef.current === "ended" && (debriefDoneRef.current || saved?.result?.debrief_eligible === false);
      if (done) {
        pollingRef.current = false;
      } else if (Date.now() >= deadline) {
        pollingRef.current = false;
        if (statusRef.current === "ended") finishDebrief(null);
        else fail(MESSAGES.gaveUp);
      } else {
        later(() => void tick(), POLL_MS);
      }
    };
    void tick();
  }, [fail, finishDebrief, later, showResult]);

  /** The talking is over. Keep "Call ended" on screen until we know how it went. */
  const beginEnding = useCallback(
    (durationSec?: number) => {
      if (statusRef.current !== "live") return;
      stopClock();
      muteRoom(roomRef.current);
      if (durationSec !== undefined) setElapsedSec(durationSec);
      setMessage("");
      setStatus("ending");
      later(() => {
        if (statusRef.current === "ending") poll();
      }, RESULT_BY_RPC_MS);
    },
    [later, poll, setStatus, stopClock]
  );

  const startCall = useCallback(
    async (person: Person, player: PlayerProfile, latestCharacter?: () => Promise<CustomCharacter | null>) => {
      reset();
      const run = runRef.current;
      const stale = () => run !== runRef.current;
      const eventId = person.custom ? "custom" : person.id;
      trackEvent("call_connect_started", { character_id: eventId });

      setStatus("calling");
      setMessage(MESSAGES.allowMic);
      const problem = await checkMic();
      if (stale()) return;
      if (problem) {
        trackEvent("mic_error", { character_id: eventId, error_type: problem });
        fail(problem === "missing" ? MESSAGES.micMissing : MESSAGES.micBlocked);
        return;
      }

      setMessage("");
      startRinging();
      try {
        const custom = person.custom ? ((await latestCharacter?.()) ?? person.custom) : null;
        if (stale()) return;
        const token = await requestToken({
          mode: "call",
          characterId: person.id,
          ...(custom && {
            customCharacter: {
              id: custom.id,
              name: custom.name,
              roleLabel: custom.roleLabel,
              faceId: custom.faceId,
              description: custom.description,
              sealedSheet: custom.sealedSheet,
            },
          }),
          playerName: player.name,
          playerGender: player.gender,
          distinctId: getDistinctId(),
        });
        if (stale()) return;
        sessionRef.current = token.sessionId;
        setSessionId(token.sessionId);

        const guarded = (fn: (p: Record<string, any>) => void) => (p: Record<string, any>) => {
          if (!stale()) fn(p);
        };
        const room = createVoiceRoom(
          {
            call_started: guarded(() => {
              if (statusRef.current !== "calling") return;
              stopRinging();
              const startedAt = Date.now();
              startedAtRef.current = startedAt;
              setMessage("");
              setStatus("live");
              clockRef.current = setInterval(() => setElapsedSec(Math.floor((Date.now() - startedAt) / 1000)), 500);
            }),
            face_updated: guarded((p) => {
              if (statusRef.current === "live" && isFace(p.face)) setFace(p.face);
            }),
            no_sound: guarded((p) => {
              if (statusRef.current === "live") setMessage(p.active ? MESSAGES.noSound : "");
            }),
            call_ending: guarded((p) => beginEnding(Number(p.durationSec) || 0)),
            call_ended: guarded((p) => {
              showResult(toResult(p, p.durationSec));
              if (p.debriefEligible) {
                later(() => {
                  if (!debriefDoneRef.current) poll();
                }, DEBRIEF_BY_RPC_MS);
              }
            }),
            debrief_ready: guarded((p) => finishDebrief(toDebrief(p))),
            debrief_failed: guarded(() => finishDebrief(null)),
          },
          stopRinging
        );
        roomRef.current = room;

        const lostForGood = () => {
          if (stale() || roomRef.current !== room) return;
          if (statusRef.current === "live" || statusRef.current === "calling") fail(MESSAGES.gaveUp);
          else if (statusRef.current === "ending" || !debriefDoneRef.current) poll();
        };
        room.on(RoomEvent.Reconnecting, () => {
          if (!stale() && statusRef.current === "live") setMessage(MESSAGES.lost);
        });
        room.on(RoomEvent.Reconnected, () => {
          if (stale() || statusRef.current !== "live") return;
          const back =
            spokenName(person.name) === person.name ? `You’re back. ${person.name} is waiting.` : "You’re back. They’re waiting.";
          setMessage(back);
          later(() => setMessage((m) => (m === back ? "" : m)), 3000);
        });
        room.on(RoomEvent.Disconnected, lostForGood);
        // The agent can go away while our own connection is fine.
        room.on(RoomEvent.ParticipantDisconnected, () => later(lostForGood, 3000));

        await room.connect(token.livekitUrl, token.token);
        if (stale()) {
          closeRoom(room);
          return;
        }
        await room.localParticipant.setMicrophoneEnabled(true);
        if (stale()) {
          closeRoom(room);
          return;
        }
        noteMicChanges(room);
        later(() => {
          if (statusRef.current === "calling") fail(MESSAGES.noAnswer);
        }, PICK_UP_TIMEOUT_MS);
      } catch (err) {
        if (stale()) return;
        // A failure to connect has a technical message. The ones from our own server don't.
        const text = roomRef.current ? MESSAGES.offline : err instanceof Error ? err.message : MESSAGES.offline;
        fail(text);
      }
    },
    [beginEnding, fail, finishDebrief, later, poll, reset, setStatus, showResult, startRinging, stopRinging]
  );

  /** The player confirmed End. */
  const endCall = useCallback(async () => {
    if (statusRef.current !== "live") return;
    const run = runRef.current;
    beginEnding();
    const heard = await sendEndCall(roomRef.current);
    if (!heard && run === runRef.current) poll();
  }, [beginEnding, poll]);

  useKeepScreenOn(status === "calling" || status === "live" || status === "ending");

  useEffect(() => reset, [reset]);

  return {
    sessionId,
    status,
    message,
    elapsedSec,
    face,
    result,
    debrief,
    debriefStatus,
    prepareSound,
    startCall,
    endCall,
    reset,
  };
}

"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ConnectionState,
  Room,
  RoomEvent,
  Track,
  type RemoteTrack,
  type RpcInvocationData,
} from "livekit-client";
import {
  SCENARIOS,
  type CallResultPayload,
  type CharacterId,
  type DebriefPayload,
  type FaceExpression,
  type ScenarioId,
} from "@/lib/scenarios";
import { getDistinctId, trackEvent } from "@/lib/telemetry";

export type CallStatusKind =
  | "idle"
  | "allow_mic"
  | "mic_blocked"
  | "mic_missing"
  | "calling"
  | "connected"
  | "no_sound"
  | "reconnecting"
  | "reconnected"
  | "reconnect_failed"
  | "ended"
  | "error";

export type DebriefStatus = "idle" | "loading" | "ready" | "failed";

export interface UseCallSessionReturn {
  sessionId: string | null;
  status: CallStatusKind;
  statusText: string;
  elapsedSec: number;
  isLiveCall: boolean;
  result: CallResultPayload | null;
  debrief: DebriefPayload | null;
  debriefStatus: DebriefStatus;
  hangupBanner: string | null;
  startCall: (scenarioId: ScenarioId, character: CharacterId) => Promise<void>;
  confirmEndCall: () => Promise<void>;
  resetSession: () => void;
}

const VALID_FACES = new Set<FaceExpression>([
  "listening",
  "unmoved",
  "hurt",
  "surprised",
  "won_over",
  "pleased",
]);

function normalizeWaitFaces(raw: unknown): FaceExpression[] {
  if (!Array.isArray(raw)) return ["unmoved"];
  const list = raw.filter((f): f is FaceExpression => typeof f === "string" && VALID_FACES.has(f as FaceExpression));
  return list.length > 0 ? list.slice(0, 3) : ["unmoved"];
}

export function useCallSession(options: {
  onCallEnded: (result: CallResultPayload) => void;
}): UseCallSessionReturn {
  const { onCallEnded } = options;

  const [sessionId, setSessionId] = useState<string | null>(null);
  const [status, setStatus] = useState<CallStatusKind>("idle");
  const [statusText, setStatusText] = useState<string>("");
  const [elapsedSec, setElapsedSec] = useState<number>(0);
  const [result, setResult] = useState<CallResultPayload | null>(null);
  const [debrief, setDebrief] = useState<DebriefPayload | null>(null);
  const [debriefStatus, setDebriefStatus] = useState<DebriefStatus>("idle");
  const [hangupBanner, setHangupBanner] = useState<string | null>(null);

  const roomRef = useRef<Room | null>(null);
  const audioElRef = useRef<HTMLAudioElement | null>(null);
  const ringtoneElRef = useRef<HTMLAudioElement | null>(null);
  const timerIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const startedAtMsRef = useRef<number | null>(null);
  const callTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const fallbackDelayRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pollIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const reconnectedBannerTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const sessionIdRef = useRef<string | null>(null);
  const scenarioIdRef = useRef<ScenarioId>("raise");
  const callEndedRef = useRef<boolean>(false);
  const debriefResolvedRef = useRef<boolean>(false);
  const onCallEndedRef = useRef(onCallEnded);
  onCallEndedRef.current = onCallEnded;

  const clearAllTimers = useCallback(() => {
    if (timerIntervalRef.current) clearInterval(timerIntervalRef.current);
    if (callTimeoutRef.current) clearTimeout(callTimeoutRef.current);
    if (fallbackDelayRef.current) clearTimeout(fallbackDelayRef.current);
    if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    if (reconnectedBannerTimerRef.current) clearTimeout(reconnectedBannerTimerRef.current);
    timerIntervalRef.current = null;
    callTimeoutRef.current = null;
    fallbackDelayRef.current = null;
    pollIntervalRef.current = null;
    reconnectedBannerTimerRef.current = null;
  }, []);

  const stopMicrophoneOnly = useCallback(async () => {
    const room = roomRef.current;
    if (!room) return;
    try {
      await room.localParticipant.setMicrophoneEnabled(false);
    } catch {
      // Ignore
    }
    for (const pub of room.localParticipant.audioTrackPublications.values()) {
      try {
        pub.track?.stop();
        if (pub.track) {
          await room.localParticipant.unpublishTrack(pub.track, true);
        }
      } catch {
        // Ignore
      }
    }
  }, []);

  const stopRingtone = useCallback(() => {
    const el = ringtoneElRef.current;
    ringtoneElRef.current = null;
    if (el) {
      try {
        el.pause();
        el.currentTime = 0;
        el.src = "";
      } catch {
        // Ignore
      }
    }
  }, []);

  const startRingtone = useCallback(() => {
    stopRingtone();
    if (typeof window === "undefined") return;
    try {
      const audio = new Audio("/audio/ringtone.mp3");
      audio.loop = true;
      audio.volume = 0.65;
      ringtoneElRef.current = audio;
      void audio.play().catch(() => {
        // Ignore autoplay rejection if browser restricts audio
      });
    } catch {
      // Ignore
    }
  }, [stopRingtone]);

  const disconnectRoom = useCallback(async () => {
    stopRingtone();
    const room = roomRef.current;
    roomRef.current = null;
    if (audioElRef.current) {
      try {
        audioElRef.current.pause();
        audioElRef.current.srcObject = null;
        audioElRef.current.remove();
      } catch {
        // Ignore
      }
      audioElRef.current = null;
    }
    if (room) {
      try {
        await room.disconnect();
      } catch {
        // Ignore
      }
    }
  }, []);

  const startHttpFallbackPolling = useCallback((sid: string) => {
    if (pollIntervalRef.current || debriefResolvedRef.current) return;
    const deadline = Date.now() + 25_000;

    const pollOnce = async () => {
      if (debriefResolvedRef.current) {
        if (pollIntervalRef.current) {
          clearInterval(pollIntervalRef.current);
          pollIntervalRef.current = null;
        }
        return;
      }
      try {
        const res = await fetch(`/api/debrief/${sid}`, { cache: "no-store" });
        if (res.ok) {
          const pub = await res.json();
          if (pub.status === "debrief_ready" && pub.debrief) {
            debriefResolvedRef.current = true;
            if (pollIntervalRef.current) {
              clearInterval(pollIntervalRef.current);
              pollIntervalRef.current = null;
            }
            setDebrief({
              moments: pub.debrief.moments ?? [],
              nextTimeTrick: pub.debrief.next_time_trick ?? pub.debrief.nextTimeTrick ?? null,
            });
            setDebriefStatus("ready");
            void disconnectRoom();
            return;
          }
          if (pub.status === "debrief_failed") {
            debriefResolvedRef.current = true;
            if (pollIntervalRef.current) {
              clearInterval(pollIntervalRef.current);
              pollIntervalRef.current = null;
            }
            setDebriefStatus("failed");
            void disconnectRoom();
            return;
          }
        }
      } catch {
        // Retry until deadline
      }

      if (Date.now() >= deadline && !debriefResolvedRef.current) {
        debriefResolvedRef.current = true;
        if (pollIntervalRef.current) {
          clearInterval(pollIntervalRef.current);
          pollIntervalRef.current = null;
        }
        setDebriefStatus("failed");
        void disconnectRoom();
      }
    };

    void pollOnce();
    pollIntervalRef.current = setInterval(() => {
      void pollOnce();
    }, 2000);
  }, [disconnectRoom]);

  const handleCallEndedPayload = useCallback(
    async (payload: CallResultPayload) => {
      if (callEndedRef.current) return;
      callEndedRef.current = true;

      if (timerIntervalRef.current) {
        clearInterval(timerIntervalRef.current);
        timerIntervalRef.current = null;
      }
      if (callTimeoutRef.current) {
        clearTimeout(callTimeoutRef.current);
        callTimeoutRef.current = null;
      }

      // Immediately release browser microphone so OS recording indicator turns off (<100ms)
      await stopMicrophoneOnly();

      setElapsedSec(payload.durationSec);
      setResult(payload);
      setStatus("ended");

      if (payload.outcome === "they_hung_up") {
        setHangupBanner(`${SCENARIOS[scenarioIdRef.current].npcName} hung up`);
      }

      if (payload.debriefEligible) {
        setDebriefStatus("loading");
        const sid = sessionIdRef.current;
        if (sid) {
          // 8s HTTP fallback safety net if RPC drops or stalls (Spec §3.3)
          fallbackDelayRef.current = setTimeout(() => {
            if (!debriefResolvedRef.current) {
              startHttpFallbackPolling(sid);
            }
          }, 8000);
        }
      } else {
        setDebriefStatus("idle");
        void disconnectRoom();
      }

      onCallEndedRef.current(payload);
    },
    [disconnectRoom, startHttpFallbackPolling, stopMicrophoneOnly]
  );

  const startCall = useCallback(
    async (scenarioId: ScenarioId, character: CharacterId) => {
      clearAllTimers();
      await disconnectRoom();

      callEndedRef.current = false;
      debriefResolvedRef.current = false;
      scenarioIdRef.current = scenarioId;
      startedAtMsRef.current = null;
      setSessionId(null);
      sessionIdRef.current = null;
      setResult(null);
      setDebrief(null);
      setDebriefStatus("idle");
      setHangupBanner(null);
      setElapsedSec(0);

      trackEvent("call_connect_started", { scenario_id: scenarioId, character });

      // Step 1: Request microphone permission cleanly before opening LiveKit room
      setStatus("allow_mic");
      setStatusText("Allow your mic to talk");

      if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
        setStatus("mic_missing");
        setStatusText("We can't find a mic. Plug one in, or try your phone.");
        trackEvent("mic_error", { scenario_id: scenarioId, error_type: "unsupported" });
        return;
      }

      let probeStream: MediaStream | null = null;
      try {
        probeStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        probeStream.getTracks().forEach((t) => t.stop());
      } catch (err: unknown) {
        const name = err instanceof Error ? err.name : "";
        if (name === "NotFoundError" || name === "DevicesNotFoundError") {
          setStatus("mic_missing");
          setStatusText("We can't find a mic. Plug one in, or try your phone.");
          trackEvent("mic_error", { scenario_id: scenarioId, error_type: "not_found" });
        } else {
          setStatus("mic_blocked");
          setStatusText("Your mic is blocked. Allow it in your browser, then call again.");
          trackEvent("mic_error", { scenario_id: scenarioId, error_type: "blocked" });
        }
        return;
      }

      // Step 2: Fetch LiveKit token from /api/token (start calling ringtone immediately)
      setStatus("calling");
      setStatusText("Calling…");
      startRingtone();

      let tokenResp: { sessionId: string; livekitUrl: string; token: string };
      try {
        const res = await fetch("/api/token", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            scenarioId,
            character,
            distinctId: getDistinctId(),
          }),
        });
        const data = await res.json();
        if (!res.ok) {
          stopRingtone();
          setStatus("error");
          setStatusText(data.error || "Could not start the call. Please try again.");
          return;
        }
        tokenResp = data;
      } catch {
        stopRingtone();
        setStatus("error");
        setStatusText("Could not connect. Check your internet and try again.");
        return;
      }

      setSessionId(tokenResp.sessionId);
      sessionIdRef.current = tokenResp.sessionId;

      // Step 3: Connect to LiveKit room & register RPC handlers
      const room = new Room({
        adaptiveStream: false,
        dynacast: false,
        stopLocalTrackOnUnpublish: true,
      });
      roomRef.current = room;

      room.on(RoomEvent.TrackSubscribed, (track: RemoteTrack) => {
        if (track.kind === Track.Kind.Audio) {
          stopRingtone();
          const el = track.attach();
          el.autoplay = true;
          el.setAttribute("playsinline", "true");
          el.style.display = "none";
          document.body.appendChild(el);
          audioElRef.current = el;
          void el.play().catch(() => {
            // Autoplay fallback handled by user gesture that initiated startCall
          });
        }
      });

      room.on(RoomEvent.Reconnecting, () => {
        if (callEndedRef.current) return;
        setStatus("reconnecting");
        setStatusText("Connection lost. Hold on…");
      });

      room.on(RoomEvent.Reconnected, () => {
        if (callEndedRef.current) return;
        const npcName = SCENARIOS[scenarioIdRef.current].npcName;
        setStatus("reconnected");
        setStatusText(`You're back. ${npcName} is waiting.`);
        if (reconnectedBannerTimerRef.current) clearTimeout(reconnectedBannerTimerRef.current);
        reconnectedBannerTimerRef.current = setTimeout(() => {
          if (!callEndedRef.current) {
            setStatus("connected");
            setStatusText("");
          }
        }, 3000);
      });

      room.on(RoomEvent.Disconnected, () => {
        if (callEndedRef.current) {
          // If disconnected while awaiting debrief_ready, immediately switch to HTTP fallback polling
          if (!debriefResolvedRef.current && sessionIdRef.current) {
            startHttpFallbackPolling(sessionIdRef.current);
          }
          return;
        }
        // Unexpected drop mid-call
        if (timerIntervalRef.current) clearInterval(timerIntervalRef.current);
        setStatus("reconnect_failed");
        setStatusText("We couldn't reconnect. This call is over.");
      });

      // Register RPC methods from agent
      room.localParticipant.registerRpcMethod("call_started", async (data: RpcInvocationData) => {
        stopRingtone();
        try {
          const parsed = JSON.parse(data.payload || "{}");
          const serverStart = typeof parsed.startedAtMs === "number" ? parsed.startedAtMs : Date.now();
          startedAtMsRef.current = serverStart;
        } catch {
          startedAtMsRef.current = Date.now();
        }
        if (callTimeoutRef.current) {
          clearTimeout(callTimeoutRef.current);
          callTimeoutRef.current = null;
        }
        setStatus("connected");
        setStatusText("");
        setElapsedSec(0);
        if (timerIntervalRef.current) clearInterval(timerIntervalRef.current);
        timerIntervalRef.current = setInterval(() => {
          if (startedAtMsRef.current) {
            setElapsedSec(Math.max(0, Math.floor((Date.now() - startedAtMsRef.current) / 1000)));
          }
        }, 500);
        return JSON.stringify({ ok: true });
      });

      room.localParticipant.registerRpcMethod("no_sound", async (data: RpcInvocationData) => {
        if (callEndedRef.current) return JSON.stringify({ ok: true });
        try {
          const parsed = JSON.parse(data.payload || "{}");
          if (parsed.active) {
            setStatus("no_sound");
            setStatusText("We can't hear you. Check your mic.");
          } else {
            setStatus("connected");
            setStatusText("");
          }
        } catch {
          // Ignore malformed payload
        }
        return JSON.stringify({ ok: true });
      });

      room.localParticipant.registerRpcMethod("call_ended", async (data: RpcInvocationData) => {
        stopRingtone();
        try {
          const p = JSON.parse(data.payload || "{}");
          const resPayload: CallResultPayload = {
            outcome: String(p.outcome || "player_ended"),
            color: p.color === "green" || p.color === "amber" ? p.color : "red",
            headline: String(p.headline || "Call ended."),
            durationSec: Number(p.durationSec ?? elapsedSec),
            debriefEligible: Boolean(p.debriefEligible),
            minDebriefSec: Number(p.minDebriefSec ?? 60),
            waitFaces: normalizeWaitFaces(p.waitFaces),
          };
          await handleCallEndedPayload(resPayload);
        } catch {
          // Ignore
        }
        return JSON.stringify({ ok: true });
      });

      room.localParticipant.registerRpcMethod("debrief_ready", async (data: RpcInvocationData) => {
        if (debriefResolvedRef.current) return JSON.stringify({ ok: true });
        debriefResolvedRef.current = true;
        if (fallbackDelayRef.current) clearTimeout(fallbackDelayRef.current);
        if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
        try {
          const p = JSON.parse(data.payload || "{}");
          setDebrief({
            moments: Array.isArray(p.moments) ? p.moments : [],
            nextTimeTrick: p.nextTimeTrick ?? p.next_time_trick ?? null,
          });
          setDebriefStatus("ready");
        } catch {
          setDebriefStatus("failed");
        }
        void disconnectRoom();
        return JSON.stringify({ ok: true });
      });

      room.localParticipant.registerRpcMethod("debrief_failed", async () => {
        if (debriefResolvedRef.current) return JSON.stringify({ ok: true });
        debriefResolvedRef.current = true;
        if (fallbackDelayRef.current) clearTimeout(fallbackDelayRef.current);
        if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
        setDebriefStatus("failed");
        void disconnectRoom();
        return JSON.stringify({ ok: true });
      });

      try {
        await room.connect(tokenResp.livekitUrl, tokenResp.token);
        await room.localParticipant.setMicrophoneEnabled(true);
      } catch {
        setStatus("reconnect_failed");
        setStatusText("We couldn't reconnect. This call is over.");
        await disconnectRoom();
        return;
      }

      // 35s pickup timeout guard (Spec §9.2)
      callTimeoutRef.current = setTimeout(() => {
        if (startedAtMsRef.current === null && !callEndedRef.current) {
          setStatus("reconnect_failed");
          setStatusText("We couldn't reconnect. This call is over.");
          void disconnectRoom();
        }
      }, 35_000);
    },
    [clearAllTimers, disconnectRoom, elapsedSec, handleCallEndedPayload, startHttpFallbackPolling, startRingtone, stopRingtone]
  );

  const confirmEndCall = useCallback(async () => {
    const room = roomRef.current;
    // If agent hasn't picked up yet or room disconnected, end locally
    if (!room || room.state !== ConnectionState.Connected) {
      await handleCallEndedPayload({
        outcome: "player_ended",
        color: "red",
        headline: "You ended the call.",
        durationSec: elapsedSec,
        debriefEligible: false,
        minDebriefSec: 60,
        waitFaces: ["unmoved"],
      });
      return;
    }

    const remotes = Array.from(room.remoteParticipants.values());
    if (remotes.length > 0) {
      try {
        await room.localParticipant.performRpc({
          destinationIdentity: remotes[0].identity,
          method: "end_call",
          payload: "{}",
          responseTimeout: 5000,
        });
        // Agent will immediately send `call_ended` RPC; add 3s safety net if it doesn't
        setTimeout(() => {
          if (!callEndedRef.current) {
            void handleCallEndedPayload({
              outcome: "player_ended",
              color: "red",
              headline: "You ended the call.",
              durationSec: elapsedSec,
              debriefEligible: elapsedSec >= 60,
              minDebriefSec: 60,
              waitFaces: ["unmoved"],
            });
          }
        }, 3000);
        return;
      } catch {
        // Fall through to local wrap-up
      }
    }

    await handleCallEndedPayload({
      outcome: "player_ended",
      color: "red",
      headline: "You ended the call.",
      durationSec: elapsedSec,
      debriefEligible: false,
      minDebriefSec: 60,
      waitFaces: ["unmoved"],
    });
  }, [elapsedSec, handleCallEndedPayload]);

  const resetSession = useCallback(() => {
    clearAllTimers();
    void disconnectRoom();
    callEndedRef.current = false;
    debriefResolvedRef.current = false;
    setStatus("idle");
    setStatusText("");
    setElapsedSec(0);
    setResult(null);
    setDebrief(null);
    setDebriefStatus("idle");
    setHangupBanner(null);
  }, [clearAllTimers, disconnectRoom]);

  useEffect(() => {
    return () => {
      clearAllTimers();
      void disconnectRoom();
    };
  }, [clearAllTimers, disconnectRoom]);

  const isLiveCall =
    status === "allow_mic" ||
    status === "calling" ||
    status === "connected" ||
    status === "no_sound" ||
    status === "reconnecting" ||
    status === "reconnected";

  return {
    sessionId,
    status,
    statusText,
    elapsedSec,
    isLiveCall,
    result,
    debrief,
    debriefStatus,
    hangupBanner,
    startCall,
    confirmEndCall,
    resetSession,
  };
}

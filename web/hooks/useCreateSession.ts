"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Room, RoomEvent, createAudioAnalyser, type LocalAudioTrack, type RemoteAudioTrack } from "livekit-client";
import { isCustomFaceId, type CharacterDraft, type CustomCharacter, type CustomFaceId, type PlayerProfile } from "@/lib/characters";
import { PhoneLog } from "@/lib/phoneLog";
import { parseCustomCharacter } from "@/lib/storage";
import { getDistinctId, trackEvent } from "@/lib/telemetry";
import {
  MESSAGES,
  closeRoom,
  createVoiceRoom,
  fetchSession,
  muteRoom,
  openMic,
  requestToken,
  sendEndCall,
  shareMic,
} from "@/lib/voice";
import { useKeepScreenOn } from "./useKeepScreenOn";

export type CreateStatus =
  | "idle"
  | "connecting"
  | "live"
  | "ending" // they tapped End, and we wait a moment in case nothing was said
  | "writing" // the character's screen is open, and the text is on its way
  | "unwritten" // it couldn't be written; the conversation is kept
  | "failed"; // couldn't start, and the green button is back

const OPEN_SCREEN_AFTER_MS = 700;
const LAST_WORD_MS = 400; // the goodbye reaches the speaker a little after the agent has sent it
const CREATED_BY_RPC_MS = 10_000;
const POLL_MS = 2_500;
const WRITE_FOR_MS = 60_000;
const PICK_UP_TIMEOUT_MS = 35_000;

const isOver = (status: CreateStatus) => status === "ending" || status === "writing";

/** The conversation behind "Someone else?". `onDone(null)` means nothing was said about anyone. */
export function useCreateSession(options: { onDone: (character: CustomCharacter | null) => void }) {
  const [status, setStatusState] = useState<CreateStatus>("idle");
  const [line, setLine] = useState("");
  const [message, setMessage] = useState("");
  const [draft, setDraft] = useState<CharacterDraft | null>(null); // what has been written so far

  const onDoneRef = useRef(options.onDone);
  onDoneRef.current = options.onDone;

  const statusRef = useRef<CreateStatus>("idle");
  const runRef = useRef(0);
  const roomRef = useRef<Room | null>(null);
  const micRef = useRef<LocalAudioTrack | null>(null);
  const logRef = useRef<PhoneLog | null>(null);
  const sessionRef = useRef<string | null>(null);
  const timersRef = useRef<Set<ReturnType<typeof setTimeout>>>(new Set());
  const pollingRef = useRef(false);
  const metersRef = useRef<{ calculateVolume: () => number; cleanup: () => Promise<void> }[]>([]);

  const setStatus = useCallback((next: CreateStatus) => {
    statusRef.current = next;
    setStatusState(next);
  }, []);

  const later = useCallback((fn: () => void, ms: number) => {
    const t = setTimeout(() => {
      timersRef.current.delete(t);
      fn();
    }, ms);
    timersRef.current.add(t);
  }, []);

  const addMeter = useCallback((track: LocalAudioTrack | RemoteAudioTrack) => {
    try {
      metersRef.current.push(createAudioAnalyser(track, { smoothingTimeConstant: 0.6 }));
    } catch {
      // No Web Audio: the bars stay still.
    }
  }, []);

  /** 0 to 1, whoever is louder. */
  const getLevel = useCallback(() => {
    const loudest = Math.max(0, ...metersRef.current.map((m) => m.calculateVolume()));
    return Math.min(1, loudest * 2.2);
  }, []);

  const stopVoice = useCallback(() => {
    logRef.current?.finish(); // first, so it sees the sound as it was
    metersRef.current.forEach((m) => void m.cleanup().catch(() => {}));
    metersRef.current = [];
    muteRoom(roomRef.current);
    micRef.current?.stop(); // it may not have been in the room yet
    micRef.current = null;
  }, []);

  const leaveRoom = useCallback(() => {
    stopVoice();
    logRef.current?.close();
    logRef.current = null;
    const room = roomRef.current;
    roomRef.current = null;
    closeRoom(room);
  }, [stopVoice]);

  const reset = useCallback(() => {
    runRef.current += 1;
    timersRef.current.forEach(clearTimeout);
    timersRef.current.clear();
    pollingRef.current = false;
    leaveRoom();
    sessionRef.current = null;
    setLine("");
    setMessage("");
    setDraft(null);
    setStatus("idle");
  }, [leaveRoom, setStatus]);

  /** Whatever the agent sends back: over the call, from the saved copy, or from "Try again". */
  const receive = useCallback(
    (raw: Record<string, any>) => {
      if (statusRef.current === "idle" || statusRef.current === "unwritten") return;
      const character = raw.character ? parseCustomCharacter(raw.character) : null;
      if (character || raw.empty) {
        trackEvent("character_created", { empty: !character });
        reset();
        onDoneRef.current(character);
        return;
      }
      trackEvent("character_create_failed");
      leaveRoom();
      setMessage("");
      setDraft(null);
      setStatus("unwritten");
    },
    [leaveRoom, reset, setStatus]
  );

  const poll = useCallback(() => {
    const sid = sessionRef.current;
    if (!sid || pollingRef.current) return;
    pollingRef.current = true;
    const run = runRef.current;
    const deadline = Date.now() + WRITE_FOR_MS;
    const tick = async () => {
      const saved = await fetchSession(sid);
      if (run !== runRef.current || !isOver(statusRef.current)) {
        if (run === runRef.current) pollingRef.current = false;
        return;
      }
      if (saved && saved.status !== "creating") {
        pollingRef.current = false;
        receive(saved);
      } else if (Date.now() >= deadline) {
        pollingRef.current = false;
        receive({ failed: true });
      } else {
        later(() => void tick(), POLL_MS);
      }
    };
    void tick();
  }, [later, receive]);

  /** The talking is over: open the character's screen while the text is being written. */
  const startWriting = useCallback(
    (saidGoodbye = false) => {
      if (statusRef.current !== "live") return;
      stopVoice();
      setMessage("");
      setStatus(saidGoodbye ? "writing" : "ending");
      // Not at once after End: if nothing was said, the app is back on Home by then.
      later(() => {
        if (statusRef.current === "ending") setStatus("writing");
      }, OPEN_SCREEN_AFTER_MS);
      later(() => {
        if (isOver(statusRef.current)) poll();
      }, CREATED_BY_RPC_MS);
    },
    [later, poll, setStatus, stopVoice]
  );

  const start = useCallback(
    async (player: PlayerProfile, usedFaceIds: CustomFaceId[]) => {
      reset();
      const run = runRef.current;
      const stale = () => run !== runRef.current;
      const giveUp = (text: string) => {
        leaveRoom();
        setMessage(text);
        setStatus("failed");
      };
      trackEvent("character_create_started");
      setStatus("connecting");
      setMessage(MESSAGES.allowMic);

      const log = new PhoneLog("create");
      const mic = await openMic();
      if (stale()) {
        if (typeof mic !== "string") mic.stop();
        return;
      }
      if (typeof mic === "string") {
        trackEvent("mic_error", { character_id: "create", error_type: mic });
        giveUp(mic === "missing" ? MESSAGES.micMissing : MESSAGES.micBlocked);
        return;
      }
      micRef.current = mic;
      logRef.current = log;
      log.watchMic(mic);
      setMessage("");
      later(() => {
        if (!stale() && statusRef.current === "connecting") setMessage(MESSAGES.calling);
      }, 1000);

      try {
        const token = await requestToken({
          mode: "create",
          playerName: player.name,
          playerGender: player.gender,
          usedFaceIds,
          distinctId: getDistinctId(),
        });
        if (stale()) return;
        sessionRef.current = token.sessionId;

        const room = createVoiceRoom(
          {
            creator_prompt: (p) => {
              if (stale() || typeof p.text !== "string") return;
              if (statusRef.current === "connecting") {
                log.started();
                setMessage("");
                setStatus("live");
              }
              if (statusRef.current === "live") setLine(p.text);
            },
            no_sound: (p) => {
              if (!stale() && statusRef.current === "live") setMessage(p.active ? MESSAGES.noSound : "");
            },
            creator_ended: () => {
              later(() => {
                if (!stale()) startWriting(true);
              }, LAST_WORD_MS);
            },
            character_progress: (p) => {
              if (stale() || typeof p.name !== "string" || !isCustomFaceId(p.faceId)) return;
              setDraft({ name: p.name, faceId: p.faceId, description: String(p.description ?? "") });
            },
            character_created: (p) => {
              const take = () => {
                if (stale()) return;
                if (p.fetch) {
                  startWriting(true);
                  poll();
                } else {
                  receive(p);
                }
              };
              // The text can be ready before the goodbye is over, so don't cut off the "Bye!"
              if (statusRef.current === "live") later(take, LAST_WORD_MS);
              else take();
            },
          },
          log,
          (track) => addMeter(track as RemoteAudioTrack)
        );
        roomRef.current = room;

        // The agent finishes with what it has, so there is still something to show.
        const lostForGood = () => {
          if (stale() || roomRef.current !== room) return;
          if (statusRef.current === "connecting") giveUp(MESSAGES.gaveUp);
          else {
            startWriting();
            poll();
          }
        };
        room.on(RoomEvent.Reconnecting, () => {
          if (!stale() && statusRef.current === "live") setMessage(MESSAGES.lost);
        });
        room.on(RoomEvent.Reconnected, () => {
          if (!stale() && statusRef.current === "live") setMessage("");
        });
        room.on(RoomEvent.Disconnected, lostForGood);
        room.on(RoomEvent.ParticipantDisconnected, () => later(lostForGood, 3000));

        await room.connect(token.livekitUrl, token.token);
        if (stale()) {
          closeRoom(room);
          return;
        }
        await shareMic(room, mic);
        if (stale()) {
          closeRoom(room);
          return;
        }
        addMeter(mic);
        later(() => {
          if (statusRef.current === "connecting") giveUp(MESSAGES.noAnswer);
        }, PICK_UP_TIMEOUT_MS);
      } catch (err) {
        if (stale()) return;
        giveUp(roomRef.current ? MESSAGES.offline : err instanceof Error ? err.message : MESSAGES.offline);
      }
    },
    [addMeter, later, leaveRoom, poll, receive, reset, setStatus, startWriting]
  );

  /** End. Nothing they said is lost. False if the talk hadn't started, so there is nothing to keep. */
  const end = useCallback((): boolean => {
    if (isOver(statusRef.current)) return true;
    if (statusRef.current !== "live") {
      reset();
      return false;
    }
    const run = runRef.current;
    const room = roomRef.current;
    startWriting();
    void sendEndCall(room).then((heard) => {
      if (!heard && run === runRef.current) poll();
    });
    return true;
  }, [poll, reset, startWriting]);

  const tryAgain = useCallback(async () => {
    const sessionId = sessionRef.current;
    if (!sessionId) return;
    const run = runRef.current;
    setStatus("writing");
    try {
      const res = await fetch("/api/character/retry", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sessionId }),
      });
      const data = await res.json();
      if (run === runRef.current) receive(res.ok ? data : { failed: true });
    } catch {
      if (run === runRef.current) receive({ failed: true });
    }
  }, [receive, setStatus]);

  useKeepScreenOn(status === "connecting" || status === "live" || isOver(status));

  useEffect(() => reset, [reset]);

  return { status, line, message, draft, getLevel, start, end, tryAgain, reset };
}

"use client";

import {
  Room,
  RoomEvent,
  Track,
  createLocalAudioTrack,
  type LocalAudioTrack,
  type RemoteTrack,
  type RpcInvocationData,
} from "livekit-client";
import { copy } from "./copy";
import type { PhoneLog } from "./phoneLog";

/** What both voice sessions share: the mic, the room, and the messages. */

export const MESSAGES = { ...copy.callProblems, calling: copy.call.calling };

export type MicProblem = "blocked" | "missing";

/**
 * Open the mic once, before the ringing, and keep it for the whole call. A phone moves all its sound when
 * the mic opens, and calls went silent when that happened while the ringtone was playing.
 * Whoever opens it has to stop it.
 */
export async function openMic(): Promise<LocalAudioTrack | MicProblem> {
  if (!navigator.mediaDevices?.getUserMedia) return "missing";
  try {
    return await createLocalAudioTrack();
  } catch (err) {
    const name = err instanceof Error ? err.name : "";
    return name === "NotFoundError" || name === "DevicesNotFoundError" ? "missing" : "blocked";
  }
}

export async function shareMic(room: Room, mic: LocalAudioTrack): Promise<void> {
  await room.localParticipant.publishTrack(mic, { source: Track.Source.Microphone });
}

export interface TokenResponse {
  sessionId: string;
  livekitUrl: string;
  token: string;
}

/** Throws an Error with a message we can show. */
export async function requestToken(body: Record<string, unknown>): Promise<TokenResponse> {
  let res: Response;
  try {
    res = await fetch("/api/token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error(MESSAGES.offline);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.error === "string" ? data.error : MESSAGES.noAnswer);
  return data as TokenResponse;
}

export type RpcHandler = (payload: Record<string, unknown>) => void;

/** A room that plays the agent's voice and passes its messages on. */
export function createVoiceRoom(
  handlers: Record<string, RpcHandler>,
  log: PhoneLog,
  onVoice?: (track: RemoteTrack) => void
): Room {
  const room = new Room({ adaptiveStream: false, dynacast: false, stopLocalTrackOnUnpublish: true });
  log.watchRoom(room);
  room.on(RoomEvent.TrackSubscribed, (track: RemoteTrack) => {
    if (track.kind !== Track.Kind.Audio) return;
    const el = track.attach();
    el.setAttribute("playsinline", "true");
    el.style.display = "none";
    document.body.appendChild(el);
    log.playVoice(track, el);
    onVoice?.(track);
  });
  room.on(RoomEvent.TrackUnsubscribed, (track: RemoteTrack) => track.detach().forEach((el) => el.remove()));
  for (const [method, handle] of Object.entries(handlers)) {
    room.localParticipant.registerRpcMethod(method, async (data: RpcInvocationData) => {
      let payload: Record<string, unknown> = {};
      try {
        payload = JSON.parse(data.payload || "{}");
      } catch {
        // Treat it as empty.
      }
      handle(payload);
      return JSON.stringify({ ok: true });
    });
  }
  return room;
}

/** Silence both sides at once, but stay in the room for the result. */
export function muteRoom(room: Room | null): void {
  if (!room) return;
  for (const pub of room.localParticipant.audioTrackPublications.values()) {
    if (!pub.track) continue;
    pub.track.stop(); // turns the browser's recording light off right away
    void room.localParticipant.unpublishTrack(pub.track, true).catch(() => {});
  }
  for (const p of room.remoteParticipants.values()) {
    for (const pub of p.audioTrackPublications.values()) {
      pub.track?.detach().forEach((el) => el.remove());
    }
  }
}

export function closeRoom(room: Room | null): void {
  if (!room) return;
  muteRoom(room);
  void room.disconnect().catch(() => {});
}

/** True if the agent got it. */
export async function sendEndCall(room: Room | null): Promise<boolean> {
  const agent = room ? Array.from(room.remoteParticipants.values())[0] : undefined;
  if (!room || !agent) return false;
  try {
    await room.localParticipant.performRpc({
      destinationIdentity: agent.identity,
      method: "end_call",
      payload: "{}",
      responseTimeout: 5000,
    });
    return true;
  } catch {
    return false;
  }
}

/** The saved copy of a session, or null if it isn't there yet. */
export async function fetchSession(sessionId: string): Promise<Record<string, any> | null> {
  try {
    const res = await fetch(`/api/debrief/${sessionId}`, { cache: "no-store" });
    return res.ok ? await res.json() : null;
  } catch {
    return null;
  }
}

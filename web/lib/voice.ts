"use client";

import { Room, RoomEvent, Track, TrackEvent, type RemoteTrack, type RpcInvocationData } from "livekit-client";

/** What both voice sessions share: the mic check, the room, and the messages. */

export const MESSAGES = {
  calling: "Calling…",
  allowMic: "Allow your mic to talk",
  micBlocked: "Your mic is blocked. Allow it in your browser, then call again.",
  micMissing: "We can’t find a mic. Plug one in, or try your phone.",
  noSound: "We can’t hear you. Check your mic.",
  lost: "Connection lost. Hold on…",
  gaveUp: "We couldn’t reconnect. This call is over.",
  offline: "Could not connect. Check your internet and try again.",
  noAnswer: "Could not start the call. Please try again.",
};

export type MicProblem = "blocked" | "missing";

/** Ask for the mic before opening a room. Null means it's allowed. */
export async function checkMic(): Promise<MicProblem | null> {
  if (!navigator.mediaDevices?.getUserMedia) return "missing";
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    stream.getTracks().forEach((t) => t.stop());
    return null;
  } catch (err) {
    const name = err instanceof Error ? err.name : "";
    return name === "NotFoundError" || name === "DevicesNotFoundError" ? "missing" : "blocked";
  }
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
export function createVoiceRoom(handlers: Record<string, RpcHandler>, onVoice?: (track: RemoteTrack) => void): Room {
  const room = new Room({ adaptiveStream: false, dynacast: false, stopLocalTrackOnUnpublish: true });
  room.on(RoomEvent.TrackSubscribed, (track: RemoteTrack) => {
    if (track.kind !== Track.Kind.Audio) return;
    const el = track.attach();
    el.setAttribute("playsinline", "true");
    el.style.display = "none";
    document.body.appendChild(el);
    void el.play().catch(() => {});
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

/**
 * Tell the agent's log what the browser did to the mic, to explain a "can you hear me?" later.
 * Call it once the mic is on. Never what was said, and a note that doesn't arrive is simply lost.
 */
export function noteMicChanges(room: Room): void {
  const note = (name: string, detail = "") => {
    const agent = Array.from(room.remoteParticipants.values())[0];
    if (!agent) return;
    void room.localParticipant
      .performRpc({ destinationIdentity: agent.identity, method: "mic_note", payload: JSON.stringify({ name, detail }) })
      .catch(() => {});
  };

  const track = room.localParticipant.getTrackPublication(Track.Source.Microphone)?.track;
  track?.on(TrackEvent.AudioSilenceDetected, () => note("mic_silent"));
  track?.on(TrackEvent.UpstreamPaused, () => note("mic_paused"));
  track?.on(TrackEvent.UpstreamResumed, () => note("mic_resumed"));
  track?.on(TrackEvent.Ended, () => note("mic_ended"));
  room.on(RoomEvent.ActiveDeviceChanged, (kind) => note("device_changed", kind));
  room.on(RoomEvent.Reconnected, () => note("reconnected"));

  // A locked phone or another app in front hides the page, and the browser may then stop the mic.
  const onVisibility = () => note(document.hidden ? "page_hidden" : "page_visible");
  document.addEventListener("visibilitychange", onVisibility);
  room.once(RoomEvent.Disconnected, () => document.removeEventListener("visibilitychange", onVisibility));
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

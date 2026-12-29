"use client";

import { RoomEvent, TrackEvent, type LocalAudioTrack, type RemoteTrack, type Room } from "livekit-client";

/**
 * What the phone did with the mic and the sound, kept with the call in the agent's log. It is there to
 * explain a call where they couldn't hear us, or we couldn't hear them. Never what was said.
 */

type Facts = Record<string, string | number | boolean>;
interface Note {
  name: string;
  detail: string;
  data?: Facts;
  at: number;
}

const CHECK_AFTER_MS = [4_000, 12_000]; // the hello has been said by the first one
const RETRY_MS = 1_000;
const MAX_TRIES = 15;

let lastVoiceAt: number | null = null; // when the phone last stopped using the mic for us

const round = (n: unknown, digits = 3) => (typeof n === "number" && Number.isFinite(n) ? Number(n.toFixed(digits)) : undefined);
/** "Priya's AirPods" -> "AirPods" */
const deviceName = (label: string) => label.replace(/^.*['’]s\s+/i, "").slice(0, 50) || "no name";
const errorName = (err: unknown) => (err instanceof Error ? err.name : "unknown");

function known(facts: Record<string, string | number | boolean | undefined>): Facts {
  return Object.fromEntries(Object.entries(facts).filter(([, v]) => v !== undefined)) as Facts;
}

async function deviceNames(): Promise<Facts> {
  try {
    const all = await navigator.mediaDevices.enumerateDevices();
    const names = (kind: MediaDeviceKind) =>
      all
        .filter((d) => d.kind === kind)
        .map((d) => deviceName(d.label))
        .join(", ");
    return { mics: names("audioinput"), speakers: names("audiooutput") || "not listed by this browser" };
  } catch {
    return {};
  }
}

export class PhoneLog {
  private waiting: Note[] = [];
  private sending = false;
  private over = false;
  private closed = false;
  private room: Room | null = null;
  private mic: LocalAudioTrack | null = null;
  private voice: { track: RemoteTrack; el: HTMLMediaElement } | null = null;
  private timers = new Set<ReturnType<typeof setTimeout>>();
  private cleanups: (() => void)[] = [];

  constructor(kind: "call" | "create") {
    this.note(
      "call_tapped",
      kind,
      known({
        idle_s: lastVoiceAt === null ? undefined : Math.round((Date.now() - lastVoiceAt) / 1000),
        first_since_page_opened: lastVoiceAt === null,
        page_open_s: Math.round(performance.now() / 1000),
        browser: navigator.userAgent.slice(0, 160),
      })
    );
  }

  note(name: string, detail = "", data?: Facts): void {
    if (this.closed) return;
    this.waiting.push({ name, detail, data, at: Date.now() });
    void this.send();
  }

  /** In order, one at a time. The agent isn't there yet for the first ones, so they wait for it. */
  private async send(): Promise<void> {
    if (this.sending) return;
    this.sending = true;
    let tries = 0;
    while (this.waiting.length > 0 && !this.closed) {
      const agent = this.room ? Array.from(this.room.remoteParticipants.values())[0] : undefined;
      if (!this.room || !agent) break; // tried again when the agent joins, or with the next note
      const { at, ...note } = this.waiting[0];
      try {
        await this.room.localParticipant.performRpc({
          destinationIdentity: agent.identity,
          method: "mic_note",
          payload: JSON.stringify({ ...note, agoMs: Date.now() - at }),
        });
        this.waiting.shift();
        tries = 0;
      } catch {
        tries += 1;
        if (tries >= MAX_TRIES) {
          this.waiting.shift();
          tries = 0;
        }
        await new Promise((done) => setTimeout(done, RETRY_MS));
      }
    }
    this.sending = false;
  }

  private later(fn: () => void, ms: number): void {
    const t = setTimeout(() => {
      this.timers.delete(t);
      fn();
    }, ms);
    this.timers.add(t);
  }

  private listen(target: EventTarget, event: string, fn: () => void): void {
    target.addEventListener(event, fn);
    this.cleanups.push(() => target.removeEventListener(event, fn));
  }

  /** The mic is open. From here on, note everything that happens to it. */
  watchMic(mic: LocalAudioTrack): void {
    this.mic = mic;
    this.note("mic_open", deviceName(mic.mediaStreamTrack.label));
    void deviceNames().then((devices) => this.note("devices", "", devices));
    mic.on(TrackEvent.AudioSilenceDetected, () => this.note("mic_silent"));
    mic.on(TrackEvent.UpstreamPaused, () => this.note("mic_paused"));
    mic.on(TrackEvent.UpstreamResumed, () => this.note("mic_resumed"));
    mic.on(TrackEvent.Restarted, () => this.note("mic_restarted"));
    mic.on(TrackEvent.Ended, () => {
      if (!this.over) this.note("mic_ended");
    });

    // A locked phone or another app in front hides the page. The browser may then stop the mic and the sound.
    this.listen(document, "visibilitychange", () => {
      this.note(document.hidden ? "page_hidden" : "page_visible");
      if (!document.hidden) this.wakeSound();
    });
    if (navigator.mediaDevices) {
      this.listen(navigator.mediaDevices, "devicechange", () => {
        void deviceNames().then((devices) => this.note("devices_changed", "", devices));
      });
    }
  }

  watchRoom(room: Room): void {
    this.room = room;
    room.on(RoomEvent.ParticipantConnected, () => void this.send());
    room.on(RoomEvent.Connected, () => this.note("connected"));
    room.on(RoomEvent.Reconnected, () => this.note("reconnected"));
    room.on(RoomEvent.ActiveDeviceChanged, (kind) => this.note("device_changed", kind));
  }

  /** Their voice has arrived. Start it, and note whether the browser really plays it. */
  playVoice(track: RemoteTrack, el: HTMLMediaElement): void {
    this.voice = { track, el };
    this.note("voice_arrived");
    for (const event of ["playing", "pause", "error"] as const) {
      this.listen(el, event, () => {
        if (!this.over) this.note(`voice_${event}`);
      });
    }
    void el.play().catch((err) => this.note("voice_blocked", errorName(err)));
  }

  /** After the phone was unlocked: the browser may have paused their voice. LiveKit restarts the mic itself. */
  private wakeSound(): void {
    const el = this.voice?.el;
    if (!el || this.over) return;
    if (el.paused) {
      void el
        .play()
        .then(() => this.note("voice_restarted"))
        .catch((err) => this.note("voice_blocked", errorName(err)));
    }
    this.later(() => void this.check("after the page came back"), 2_000);
  }

  /** The call has started. */
  started(): void {
    this.note("call_started");
    for (const ms of CHECK_AFTER_MS) this.later(() => void this.check(`${ms / 1000} s in`), ms);
  }

  /** Is their voice playing on this phone, and is there any sound in it? */
  private async check(when: string): Promise<void> {
    if (!this.voice) {
      this.note("sound_check", when, { voice_arrived: false });
      return;
    }
    const { track, el } = this.voice;
    const mic = this.mic?.mediaStreamTrack;
    // Read these first: hanging up changes them while we wait for the rest.
    const now = known({
      voice_arrived: true,
      playing: !el.paused,
      muted: el.muted || el.volume === 0,
      played_to_s: round(el.currentTime, 1),
      voice_live: track.mediaStreamTrack.readyState === "live" && !track.mediaStreamTrack.muted,
      page_hidden: document.hidden,
      mic: mic ? deviceName(mic.label) : "none",
      mic_live: mic ? mic.readyState === "live" && !mic.muted : false,
      audio_session: (navigator as { audioSession?: { type?: string } }).audioSession?.type,
    });
    const stats: Record<string, number | undefined> = {};
    try {
      (await track.getRTCStatsReport())?.forEach((s) => {
        if (s.type === "inbound-rtp") {
          stats.packets = s.packetsReceived;
          stats.packets_lost = s.packetsLost;
          stats.loudness_now = round(s.audioLevel, 4);
          stats.sound_total = round(s.totalAudioEnergy, 5); // stays at 0 if everything so far was silence
          stats.decoded_s = round(s.totalSamplesDuration, 1); // stops growing if nothing on the phone takes the sound
        } else if (s.type === "media-playout") {
          stats.sent_to_speaker_s = round(s.totalSamplesDuration, 1);
          stats.speaker_gaps_s = round(s.synthesizedSamplesDuration, 1);
          stats.speaker_delay_s = round(s.totalSamplesCount ? s.totalPlayoutDelay / s.totalSamplesCount : undefined);
        }
      });
      (await this.mic?.getRTCStatsReport())?.forEach((s) => {
        if (s.type === "media-source") stats.mic_sound_total = round(s.totalAudioEnergy, 5);
        if (s.type === "outbound-rtp") stats.mic_packets = s.packetsSent;
      });
    } catch (err) {
      now.stats_error = errorName(err);
    }
    const { speakers } = await deviceNames();
    this.note("sound_check", when, { ...now, ...known(stats), ...(speakers !== undefined && { speakers }) });
  }

  /** The talking is over. Call this before the sound is cut, so the last check is of the call itself. */
  finish(): void {
    if (this.over) return;
    this.timers.forEach(clearTimeout);
    this.timers.clear();
    if (this.voice) void this.check("at the end");
    this.over = true;
    if (this.mic) lastVoiceAt = Date.now();
  }

  close(): void {
    this.finish();
    this.closed = true;
    this.cleanups.forEach((undo) => undo());
    this.cleanups = [];
  }
}

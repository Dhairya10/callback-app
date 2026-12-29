"use client";

import { useEffect } from "react";

/**
 * Keep the phone's screen on during a call. Nobody touches it while they talk, so it would lock, and
 * a locked phone can cut off the mic. It can't stop someone pressing the lock button.
 */
export function useKeepScreenOn(active: boolean): void {
  useEffect(() => {
    if (!active || !("wakeLock" in navigator)) return;
    let lock: WakeLockSentinel | null = null;
    let done = false;

    const hold = async () => {
      if (done || document.hidden || (lock && !lock.released)) return;
      try {
        const got = await navigator.wakeLock.request("screen");
        if (done) void got.release().catch(() => {});
        else lock = got;
      } catch {
        // Low battery, or not allowed. The call works without it.
      }
    };
    // The browser drops it whenever the page is hidden, so ask again on the way back.
    const onVisibility = () => void hold();

    void hold();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      done = true;
      document.removeEventListener("visibilitychange", onVisibility);
      void lock?.release().catch(() => {});
    };
  }, [active]);
}

"use client";

import { useCallback, useEffect, useState } from "react";
import type { ScenarioId, TrickId } from "@/lib/scenarios";

export type ScreenName =
  | "WELCOME"
  | "CHARACTER_PICK"
  | "CHARACTER_SWITCH"
  | "HOME"
  | "TRICKS_CAROUSEL"
  | "CHAT"
  | "CALL"
  | "CHAT_IN_CALL"
  | "RESULT"
  | "RESULT_SHORT"
  | "WAIT_REACT"
  | "WAIT_FAILED"
  | "DEBRIEF"
  | "TRICK_SINGLE";

export interface NavState {
  screen: ScreenName;
  scenarioId: ScenarioId;
  trickId?: TrickId;
}

const INITIAL_NAV: NavState = {
  screen: "WELCOME",
  scenarioId: "raise",
};

/**
 * History-API backed navigation controller (Spec §7.1).
 * Hardware Back moves safely between screens (`CHAT_IN_CALL <-> CALL`, `TRICK_SINGLE -> DEBRIEF -> RESULT`,
 * `CHAT / TRICKS -> HOME`) without unmounting the root page or dropping WebRTC calls.
 */
export function useNavStack(isCallActive: boolean) {
  const [nav, setNav] = useState<NavState>(INITIAL_NAV);

  const navigate = useCallback((next: NavState, options?: { replace?: boolean }) => {
    setNav(next);
    if (typeof window === "undefined") return;
    try {
      if (options?.replace) {
        window.history.replaceState(next, "");
      } else {
        window.history.pushState(next, "");
      }
    } catch {
      // Ignore History API restrictions
    }
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    try {
      if (!window.history.state) {
        window.history.replaceState(INITIAL_NAV, "");
      }
    } catch {
      // Ignore
    }
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const onPopState = (ev: PopStateEvent) => {
      const target = ev.state as NavState | null;
      if (isCallActive) {
        // Hardware Back during an active call toggles between CHAT_IN_CALL and CALL; NEVER drops the call!
        setNav((prev) => {
          const next: NavState =
            prev.screen === "CHAT_IN_CALL"
              ? { screen: "CALL", scenarioId: prev.scenarioId }
              : { screen: "CALL", scenarioId: prev.scenarioId };
          try {
            window.history.pushState(next, "");
          } catch {
            // Ignore
          }
          return next;
        });
        return;
      }

      if (target && target.screen) {
        setNav(target);
      } else {
        setNav((prev) => {
          if (prev.screen === "TRICK_SINGLE") return { screen: "DEBRIEF", scenarioId: prev.scenarioId };
          if (prev.screen === "DEBRIEF") return { screen: "RESULT", scenarioId: prev.scenarioId };
          if (
            prev.screen === "CHAT" ||
            prev.screen === "TRICKS_CAROUSEL" ||
            prev.screen === "CHARACTER_SWITCH"
          ) {
            return { screen: "HOME", scenarioId: prev.scenarioId };
          }
          return prev;
        });
      }
    };

    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [isCallActive]);

  return { nav, navigate };
}

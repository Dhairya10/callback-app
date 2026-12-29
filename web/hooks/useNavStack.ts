"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { TrickId } from "@/lib/characters";

export type ScreenName =
  | "WELCOME"
  | "PROFILE_NAME"
  | "PROFILE_AVATAR"
  | "PROFILE_EDIT"
  | "HOME"
  | "TRICKS_CAROUSEL"
  | "TRICK_SINGLE"
  | "CREATE_CALL"
  | "CREATE_REVIEW"
  | "CREATE_DETAILS"
  | "CREATE_EDIT"
  | "COUNTDOWN"
  | "CALL"
  | "RESULT"
  | "WAIT_REACT"
  | "WAIT_FAILED"
  | "DEBRIEF";

export interface NavState {
  screen: ScreenName;
  personId?: string;
  trickId?: TrickId;
  /** Which call a result belongs to, so Back never shows an older one's page with newer content. */
  callNo?: number;
  /** Opened from "Not quite like Neha?", so the way out leads back to the thoughts. */
  fromDebrief?: boolean;
}

type Entry = NavState & { depth: number };

const FIRST: Entry = { screen: "WELCOME", depth: 0 };

/** Next.js keeps its own marks on every history entry, and reloads the page if they are missing. */
const withNextMarks = (entry: Entry) => ({
  ...window.history.state,
  personId: undefined,
  trickId: undefined,
  callNo: undefined,
  fromDebrief: undefined,
  ...entry,
});

/**
 * Screens on top of the browser's history, so the phone's Back button works and never drops a call.
 * - `onBack` runs first. Return true if the screen dealt with Back itself (a sheet, a live call).
 * - `canShow` says if an older entry still makes sense. If not, Back goes Home.
 */
export function useNavStack(options: { onBack: (current: NavState) => boolean; canShow: (target: NavState) => boolean }) {
  const [nav, setNav] = useState<Entry>(FIRST);
  const navRef = useRef<Entry>(FIRST);
  const optionsRef = useRef(options);
  optionsRef.current = options;
  const homeDepthRef = useRef<number | null>(null);
  const ownMoveRef = useRef(false); // we moved through history ourselves, so don't ask `onBack`

  const show = useCallback((entry: Entry) => {
    if (entry.screen === "HOME") homeDepthRef.current = entry.depth;
    navRef.current = entry;
    setNav(entry);
  }, []);

  const navigate = useCallback(
    (next: NavState, { replace = false }: { replace?: boolean } = {}) => {
      const entry: Entry = { ...next, depth: navRef.current.depth + (replace ? 0 : 1) };
      if (replace) window.history.replaceState(withNextMarks(entry), "");
      else window.history.pushState(withNextMarks(entry), "");
      show(entry);
    },
    [show]
  );

  /** The same as the phone's Back button, but without asking the screen first. */
  const back = useCallback(() => {
    if (navRef.current.depth === 0) return;
    ownMoveRef.current = true;
    window.history.back();
  }, []);

  const goHome = useCallback(() => {
    const home = homeDepthRef.current;
    const from = navRef.current.depth;
    if (home === null || home >= from) {
      navigate({ screen: "HOME" }, { replace: true });
      return;
    }
    show({ screen: "HOME", depth: home });
    ownMoveRef.current = true;
    window.history.go(home - from);
  }, [navigate, show]);

  useEffect(() => {
    window.history.replaceState(withNextMarks(FIRST), "");
    const onPopState = (ev: PopStateEvent) => {
      const own = ownMoveRef.current;
      ownMoveRef.current = false;
      const current = navRef.current;
      const target = (ev.state as Entry | null)?.screen ? (ev.state as Entry) : FIRST;

      if (!own && optionsRef.current.onBack(current)) {
        // Stay here: put this screen back on top of where Back just went.
        const entry = { ...current, depth: target.depth + 1 };
        window.history.pushState(withNextMarks(entry), "");
        show(entry);
        return;
      }
      if (optionsRef.current.canShow(target)) {
        show(target);
        return;
      }
      navRef.current = target;
      goHome();
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [goHome, show]);

  return { nav: nav as NavState, navigate, back, goHome };
}

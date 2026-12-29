"use client";

import { useEffect, useState } from "react";
import { useReducedMotion } from "./useReducedMotion";

const FACE_MS = 900;

/**
 * Goes through faces in a random order while the AI is busy, starting with the first. They are only
 * something to look at: they say nothing about the call, or about who is being written.
 */
export function useRandomFaces<T>(faces: readonly T[], active: boolean): T {
  const reducedMotion = useReducedMotion();
  const [face, setFace] = useState<T>(faces[0]);

  useEffect(() => {
    if (!active || reducedMotion) {
      setFace(faces[0]);
      return;
    }
    const timer = setInterval(() => {
      setFace((now) => {
        const others = faces.filter((f) => f !== now);
        return others[Math.floor(Math.random() * others.length)];
      });
    }, FACE_MS);
    return () => clearInterval(timer);
  }, [faces, active, reducedMotion]);

  return face;
}

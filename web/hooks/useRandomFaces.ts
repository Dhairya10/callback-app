"use client";

import { useEffect, useState } from "react";
import { FACE_EXPRESSIONS, type FaceExpression } from "@/lib/characters";
import { useReducedMotion } from "./useReducedMotion";

const FACE_MS = 900;

/**
 * Goes through a person's expressions in a random order while the AI reads the call. The faces are only
 * something to look at: they say nothing about how the call went.
 */
export function useRandomFaces(active: boolean): FaceExpression {
  const reducedMotion = useReducedMotion();
  const [face, setFace] = useState<FaceExpression>("listening");

  useEffect(() => {
    if (!active || reducedMotion) {
      setFace("listening");
      return;
    }
    const timer = setInterval(() => {
      setFace((now) => {
        const others = FACE_EXPRESSIONS.filter((f) => f !== now);
        return others[Math.floor(Math.random() * others.length)];
      });
    }, FACE_MS);
    return () => clearInterval(timer);
  }, [active, reducedMotion]);

  return face;
}

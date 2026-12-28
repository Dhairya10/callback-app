"use client";

import React, { useEffect, useId, useRef } from "react";

/** The question that slides up from the bottom: "End the call?", "Delete Neha?". */
export function Sheet({
  title,
  keepLabel,
  goLabel,
  onKeep,
  onGo,
}: {
  title: string;
  keepLabel: string;
  goLabel: string;
  onKeep: () => void;
  onGo: () => void;
}) {
  const id = useId();
  const keepRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    keepRef.current?.focus();
    return () => before?.focus?.();
  }, []);

  return (
    <div
      className="sheet-backdrop"
      onClick={onKeep}
      onKeyDown={(e) => {
        if (e.key === "Escape") onKeep();
        if (e.key === "Tab") {
          // Two buttons, so Tab just swaps between them.
          e.preventDefault();
          const buttons = Array.from(e.currentTarget.querySelectorAll("button"));
          buttons[buttons[0] === document.activeElement ? 1 : 0].focus();
        }
      }}
    >
      <div className="sheet" role="dialog" aria-modal="true" aria-labelledby={id} onClick={(e) => e.stopPropagation()}>
        <h2 id={id} className="sheet-title">
          {title}
        </h2>
        <div className="btn-row-2">
          <button ref={keepRef} type="button" className="btn-outline" onClick={onKeep}>
            {keepLabel}
          </button>
          <button type="button" className="btn-danger" onClick={onGo}>
            {goLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

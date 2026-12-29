"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { CustomCharacter } from "@/lib/characters";
import { loadCustomCharacters, saveCustomCharacters } from "@/lib/storage";

const CALL_WAITS_MS = 25_000; // an update takes about 5 to 10 s

/**
 * The characters the player made. A new name or avatar is just saved. New text also needs the
 * hidden sheet updated: the old sheet keeps working until that is back.
 */
export function useCustomCharacters() {
  const [characters, setCharacters] = useState<CustomCharacter[]>([]);
  const listRef = useRef<CustomCharacter[]>([]);
  const updatesRef = useRef(new Map<string, Promise<void>>());

  const commit = useCallback((next: CustomCharacter[]) => {
    listRef.current = next;
    setCharacters(next);
    saveCustomCharacters(next);
  }, []);

  useEffect(() => {
    const load = () => {
      listRef.current = loadCustomCharacters();
      setCharacters(listRef.current);
    };
    load();
    window.addEventListener("storage", load); // another tab changed them
    return () => window.removeEventListener("storage", load);
  }, []);

  const find = useCallback((id: string) => listRef.current.find((c) => c.id === id) ?? null, []);

  const patch = useCallback(
    (id: string, change: Partial<CustomCharacter>) =>
      commit(listRef.current.map((c) => (c.id === id ? { ...c, ...change } : c))),
    [commit]
  );

  const add = useCallback(
    (character: CustomCharacter) => commit([character, ...listRef.current.filter((c) => c.id !== character.id)]),
    [commit]
  );

  const remove = useCallback((id: string) => commit(listRef.current.filter((c) => c.id !== id)), [commit]);

  /** Bring the sheet up to date with the text, if it's behind. Never throws. */
  const updateSheet = useCallback(
    (id: string): Promise<void> => {
      const running = updatesRef.current.get(id);
      if (running) return running;

      const run = async () => {
        // More than once only if the text was edited again while we waited.
        for (let round = 0; round < 3; round++) {
          const c = find(id);
          if (!c || c.sheetText === undefined) return;
          const sent = c.description;
          if (c.sheetText === sent) {
            patch(id, { sheetText: undefined });
            return;
          }
          const res = await fetch("/api/character/edit", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              faceId: c.faceId,
              oldDescription: c.sheetText,
              newDescription: sent,
              homeLine: c.homeLine,
              intake: c.intake,
              sealedSheet: c.sealedSheet,
            }),
          });
          if (!res.ok) return;
          const updated = await res.json();
          const latest = find(id);
          if (!latest || typeof updated.sealedSheet !== "string") return;
          patch(id, {
            sealedSheet: updated.sealedSheet,
            homeLine: updated.homeLine || latest.homeLine,
            sheetText: latest.description === sent ? undefined : sent,
          });
        }
      };

      const update = run()
        .catch(() => {}) // tried again the next time they're opened or called
        .finally(() => updatesRef.current.delete(id));
      updatesRef.current.set(id, update);
      return update;
    },
    [find, patch]
  );

  const saveEdit = useCallback(
    (id: string, edit: Pick<CustomCharacter, "name" | "faceId" | "description">) => {
      const before = find(id);
      if (!before) return;
      const textChanged = edit.description !== before.description;
      patch(id, { ...edit, ...(textChanged && { sheetText: before.sheetText ?? before.description }) });
      if (textChanged) void updateSheet(id);
    },
    [find, patch, updateSheet]
  );

  /** For a call: keep ringing until an update is in, then go with whatever sheet there is. */
  const latestForCall = useCallback(
    async (id: string): Promise<CustomCharacter | null> => {
      if (find(id)?.sheetText !== undefined) {
        await Promise.race([updateSheet(id), new Promise((done) => setTimeout(done, CALL_WAITS_MS))]);
      }
      return find(id);
    },
    [find, updateSheet]
  );

  return { characters, add, remove, saveEdit, updateSheet, latestForCall };
}

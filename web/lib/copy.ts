import copy from "../copy.json";

/** Every word on the screens is in copy.json. Nothing to read or click belongs in the components. */
export { copy };

/** Puts the words in: `fill("Call {name}", { name: "Neha" })`. */
export function fill(text: string, words: Record<string, string | number>): string {
  return text.replace(/\{(\w+)\}/g, (whole, word: string) => (word in words ? String(words[word]) : whole));
}

/** Uses the second text for someone without a name, because "No name yet was thinking" isn't English. */
export function withName(text: string, noNameText: string, name: string): string {
  return name === copy.people.noName ? noNameText : fill(text, { name });
}

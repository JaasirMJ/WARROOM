import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const css = readFileSync(new URL("../index.css", import.meta.url), "utf8");
const v = (name: string): string => {
  const m = css.match(new RegExp(`--${name}:\\s*(#[0-9A-Fa-f]{6})`));
  if (!m) throw new Error(`missing --${name}`);
  return m[1];
};
const lum = (hex: string) => {
  const c = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
const ratio = (a: string, b: string) => {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};

// Every text/background pair the theme uses for normal-size text (WCAG AA >= 4.5).
const PAIRS: [string, string, string][] = [
  ["ink", "surface", "body headings on cards"],
  ["ink-soft", "surface", "body text on cards"],
  ["ink-soft", "bg-base", "body text on the page"],
  ["ink", "gold", "primary buttons, gold badges"],
  ["ink", "green", "success badges"],
  ["ink", "orange", "warning badges"],
  ["ink", "stone-light", "muted badges"],
  ["#FFFFFF", "red", "danger buttons/badges"],
  ["#FFFFFF", "blue", "secondary buttons, info badges"],
  ["#FFFFFF", "purple", "AI buttons, special badges"],
  ["surface", "ink", "nav and footer text"],
];

describe("theme contrast (WCAG AA)", () => {
  for (const [fg, bg, use] of PAIRS) {
    it(`${fg} on ${bg} (${use}) >= 4.5:1`, () => {
      const f = fg.startsWith("#") ? fg : v(fg);
      expect(ratio(f, v(bg)) >= 4.5).toBe(true);
    });
  }
});

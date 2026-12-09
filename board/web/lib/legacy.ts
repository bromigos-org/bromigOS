// The old roster in old text: posts, notes and comments written before the cast still say "@FANDROID I
// narrowed…" or "Governor Voss picked this up". The page shows the new ghost there instead ("@Builder · Max"),
// as bromigos_ghostwords.unlegacy does; what the store keeps is never changed. Only a mention (@ and the
// callsign) and a callsign in one of a few phrases is read as a name: Sage, Sable and Lynx are words too.
import { CAST_NAMES, LEGACY_CALLSIGNS, LEGACY_IDS } from "./legacy.gen";

const BY_CALLSIGN: Record<string, string> = Object.fromEntries(Object.entries(LEGACY_CALLSIGNS).map(([k, v]) => [k.toLowerCase(), v]));
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const OLD = Object.keys(LEGACY_CALLSIGNS).sort((a, b) => b.length - a.length).map(esc).join("|");
// a mention starts a word: "app@redline/gs-240" is a ref, not a name
const MENTION = OLD ? new RegExp(`(?<![A-Za-z0-9_./@-])@(${OLD})(?![A-Za-z0-9_/-])`, "gi") : null;
const BARE = OLD ? new RegExp(`(?<![A-Za-z0-9@_-])(${OLD})(?= on the shift\\b| picked this up\\b| asks | takes it\\b)`, "gi") : null;
const FROM = OLD ? new RegExp(`\\b(from )(${OLD})( about\\b)`, "gi") : null;

/** The cast id an old id ("fandroid") or callsign ("FANDROID", "Governor Voss") stands for; a cast id is itself. */
export function newGhostId(v: string | null | undefined): string | null {
  if (!v) return null;
  if (CAST_NAMES[v]) return v;
  return LEGACY_IDS[v] ?? BY_CALLSIGN[v.split(/\s+/).join(" ").toLowerCase()] ?? null;
}

const named = (old: string): string => {
  const id = newGhostId(old);
  return (id && CAST_NAMES[id]) || old;
};

/** Text with every old callsign used as a name shown as its new ghost; every other word as it is. */
export function unlegacy(text: string): string {
  if (!MENTION || !BARE || !FROM || !text || !/[A-Za-z]/.test(text)) return text;
  return text
    .replace(MENTION, (_m, c: string) => `@${named(c)}`)
    .replace(BARE, (_m, c: string) => named(c))
    .replace(FROM, (_m, a: string, c: string, b: string) => `${a}${named(c)}${b}`);
}

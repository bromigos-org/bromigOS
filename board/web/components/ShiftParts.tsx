// The company room's small shared parts (docs/shift.md, "On the Lab board"): a ghost's face, the
// company's chip, a card's age, a column's head and the words that fit a card. The room
// (views/Room.tsx), its proof shelf (components/ProofShelf.tsx) and a ticket's page
// (views/Session.tsx) each take them from here. The room imports and renders the shelf and the page;
// the shelf and the page import neither the room nor each other, so each renders on its own.
import { Icon } from "@/components/ui";
import type { ShiftLane, ShiftRow } from "@/lib/api/types";
import { castGhost, monogram } from "@/lib/ghosts";

export const ago = (iso: string | null): string => {
  if (!iso) return "";
  const s = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 1000));
  return s < 60 ? "now" : s < 3600 ? `${Math.floor(s / 60)}m` : s < 86400 ? `${Math.floor(s / 3600)}h` : `${Math.floor(s / 86400)}d`;
};

export const LANE_TONE: Record<ShiftLane, string> = { needs_you: "amber", working: "accent", waiting: "idle", finished: "done" };

/** A ghost's round face, its ring and corner dot in its state's tone (GHOST_UI.md, "Ghost avatar"):
 *  the cast ghost's portrait, or its job's mark until it has one, the plain mark for an id of no
 *  ghost, or a person (the person
 *  icon) for no ghost: a person's own session, or who answered. */
export function Face({ ghost, lane, size = 36, who }: { ghost: string | null | undefined; lane: ShiftLane | "idle"; size?: number;
  /** A person with no ghost (who answered): their initials in the badge, their name in its hint. */
  who?: string }) {
  const known = castGhost(ghost);
  const tone = lane === "idle" ? "idle" : LANE_TONE[lane];
  return (
    <span className={`gx-face gx-${tone}`} style={{ width: size, height: size }} aria-hidden="true" title={!ghost && who ? `${who}: who answered` : undefined}>
      {known?.portrait ? <img src={`/ghosts/${known.id}-128.webp`} alt="" width={size} height={size} title={known.callsign} />
        : known ? <span className="gx-job" data-icon={known.icon} title={known.callsign}>{monogram(known)}</span>
        : ghost ? <span className="gx-mark">◇</span>
        : who && initials(who) ? <span className="gx-initials">{initials(who)}</span>
        : <span className="gx-mark gx-person"><Icon id="i-person" size={size >= 40 ? 20 : 16} /></span>}
      {size >= 24 && <span className="gx-dot" />}
    </span>
  );
}

/** A person's initials for their badge: the first letters of their first two names ("Ada Example" →
 *  "AE"). The board has no photos of people. */
export const initials = (name: string): string => {
  const words = name.replace(/[^\p{L}\p{N}]+/gu, " ").trim().split(" ").filter(Boolean);
  // a one-word id ("cofounder", a handle) is no name: no initials are made from it, the badge stays a person
  return words.length > 1 ? (words[0][0] + words[1][0]).toUpperCase() : "";
};

/** The repository a session's work is in, from its ticket or pull request ("app#250" → "app"). */
export const repoOf = (r: ShiftRow | undefined): string => {
  const ref = r ? (r.change.issue ?? r.change.pr)?.display ?? "" : "";
  return ref.includes("#") ? ref.split("#")[0] : "";
};

/** The company's chip: its dot and its name, on every card. */
export function CoChip({ co }: { co: string }) {
  return <span className="ov-co" title={`The company ${co}`}><span className="ov-co-dot" aria-hidden="true" />{co}</span>;
}

/** A card's age at its far edge, in mono, with the exact time in its hint. */
export function Age({ at, what }: { at: string | null; what: string }) {
  if (!at) return null;
  return <span className="rm-when" title={`${what} ${new Date(at).toLocaleString()}`}>{ago(at)}</span>;
}

export function ColHead({ icon, tone, title, count, hint }: { icon: string; tone: string; title: string; count?: number; hint: string }) {
  return (
    <h3 className={`gx-colhead gx-tone-${tone}`} title={hint}>
      <span className="gx-colicon" aria-hidden="true"><Icon id={icon} size={16} /></span>
      <span className="gx-coltitle">{title}</span>
      {count !== undefined && <span className="gx-count">{count}</span>}
    </h3>
  );
}

/** A finished row's line of what changed (two lines at most on the card), never empty: what the ghost decided, else the
 *  ticket's own "what this is", else what done means, else, for a merge, "Merged as #205: <title>". */
export const changedLine = (r: ShiftRow, merged: string): string =>
  r.change.decisions[0]?.what || r.change.what || r.what || r.change.done_means
    || (merged ? `Merged as ${merged}: ${r.plain_title || r.title}` : r.plain || r.plain_title || r.title);

/** Text at most `n` characters, cut at a word's end with "…", never mid-word. */
export const wordCut = (t: string, n: number): string => {
  if (t.length <= n) return t;
  const cut = t.slice(0, n + 1);
  const end = cut.lastIndexOf(" ");
  return `${(end > n / 2 ? cut.slice(0, end) : t.slice(0, n)).replace(/[\s,;:.]+$/, "")}…`;
};

/** Text at most `n` characters that still makes sense on its own: a sentence that doesn't fit is cut
 *  at its last clause mark inside the limit (, ; : —) and ends there with a full stop; with no
 *  clause to end on, at a word's end with "…". */
export const clauseCut = (t: string, n: number): string => {
  if (t.length <= n) return t;
  const cut = t.slice(0, n);
  const at = Math.max(...[", ", "; ", ": ", " — "].map((m) => cut.lastIndexOf(m)));
  return at > n / 3 ? `${cut.slice(0, at).replace(/[\s,;:.—]+$/, "")}.` : wordCut(t, n);
};

/** Each piece of proof once, the merge first: three reviews that passed are one mark, not three. */
export const proofOnce = (proof: ShiftRow["proof"]): ShiftRow["proof"] => {
  const seen = new Set<string>();
  const once = proof.filter((p) => !seen.has(p.label) && seen.add(p.label));
  return [...once.filter((p) => p.kind === "pr"), ...once.filter((p) => p.kind !== "pr")];
};


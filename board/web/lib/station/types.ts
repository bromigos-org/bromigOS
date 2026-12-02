// The station's contract: what a deck is drawn from, as the page makes it from the session
// store's answer (from-overview.ts), and what the host passes and gets back.
import type { Act, Look, PlaceId, Rule } from "./phases";

/** One thing a ghost is doing or waiting on, as the store said it. */
export interface Work {
  /** Stable while it lasts: the session (or the card) it is. */
  key: string;
  /** The ghost's public id, or null: nobody (a scheduled job's run with no ghost, a proposal from no one). */
  ghost: string | null;
  /** The store's word for where it is: the session's phase, or the card's kind. */
  word: string;
  /** The rule the word falls under (phases.ts): the place, the loop, how it is drawn and the sentence. */
  rule: Rule;
  title: string;
  /** GS-n, or "". */
  short: string;
  /** The board's own route for it, without "#": "c/<company>/s/<session>", or null. */
  open: string | null;
  /** When it began, as the store said, or null. */
  since: string | null;
  /** The plain words of its state, as the store said them. */
  plain: string;
}

/** A scheduled job, for a room's panel: when it runs next, and how its last run went. */
export interface Job {
  id: string;
  title: string;
  ghost: string | null;
  next_run: string | null;
  last: string;
  running: boolean;
}

/** Something that finished: the deck shows it once when it is new while the page is open. */
export interface Finish {
  key: string;
  kind: "merged" | "closed" | "digest" | "finding" | "failed";
  at: string | null;
  ghost: string | null;
  title: string;
}

/** One company's deck. */
export interface Deck {
  slug: string;
  name: string;
  /** Index 0 to 7 into the board's company palette (--co-N). */
  color: number;
  /** Whether its store was read: ok; down (the last read failed: what it last gave is frozen); never (nothing to show). */
  state: "ok" | "down" | "never";
  words: string;
  /** Its ghosts: the crew the store lists, and any other ghost its work names. */
  crew: string[];
  work: Work[];
  jobs: Job[];
  done: Finish[];
}

export interface StationData {
  /** false: nothing has been read yet, so nobody is drawn and nothing is said to be known. */
  known: boolean;
  /** Sample data (a fixture): the page says so on the picture. */
  sample: boolean;
  /** When the follower last read the stores (ms), or null. */
  read_at: number | null;
  decks: Deck[];
}

/** A ghost's body in the art folder (station.json): its loops and how tall each is beside its standing one. */
export interface Body {
  /** The loops it has, with each one's height beside the standing loop (1 = the same). */
  loops: Partial<Record<"to" | "away" | Act, number>>;
  /** The way each loop was painted facing: -1 screen-left, 1 screen-right. */
  side: { to: 1 | -1; away: 1 | -1; work: 1 | -1 };
  /** Its standing height, as a share of the stage's height. */
  tall: number;
}

/** station.json: the ghosts that have bodies of their own, and the comms booth when it is painted. */
export interface StationPack {
  bodies: Record<string, Body>;
  booth: { tall: number } | null;
}

export type { Act, Look, PlaceId, Rule };

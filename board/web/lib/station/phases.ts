// Where a ghost is drawn for each kind of work, and whether it is drawn at all. This file is the
// whole mapping from the session store's answer (GET /api/overview) to the station: one table of
// phases (a session that is going on now), one of the cards that need a person, and one of the
// things that finished. Each rule has a sentence, and that sentence is the hover hint on the page,
// so the page says the rule it follows.
//
// The phases are the store's own (bromigos_homelab.shift.PHASES, computed from the session's lane,
// the ledger's phrase, who moves next, its kind and its attempt's mode before any of it is made
// plain). A phase or a card this page doesn't know is drawn at the unknown spot, never in a room.
import type { OvDoneKind, OvNeedKind, ShiftPhase } from "../api/types";

/**
 * A place a ghost stands for its work: one of the station's machines, a room's own fittings, the
 * landing pad, the comms booth, the unknown spot in the corridor, or none (resting).
 */
export type PlaceId = "terminal" | "fabricator" | "rack" | "holotable" | "press" | "core" | "console" | "booth" | "pad" | "unknown";

/** The loop a ghost is seen in at its place (the art folder's NAME-ACT.webp), standing at the thing and facing it. */
export type Act = "work" | "weld" | "scan" | "holo" | "lift" | "pack" | "crank" | "idle";

/**
 * How a ghost is drawn at its place:
 *   run     at work, in the place's loop, on a ring of light
 *   stand   standing by, not working, on a quiet ring (its change is with the reviewer)
 *   ask     standing, not working, on an amber ring: it waits for you
 *   stuck   stopped at its place, on a red ring, and the room's light turns red
 *   machine nobody stands there: the place's machine runs by itself (a scheduled job)
 *   unknown standing at the unknown spot on a grey ring: the store said something this page doesn't know
 *   rest    not drawn at work: the ghost rests in the quarters
 *   off     not drawn on the station at all (it runs on someone's own computer)
 */
export type Look = "run" | "stand" | "ask" | "stuck" | "machine" | "unknown" | "rest" | "off";

export interface Rule {
  place: PlaceId | null;
  act: Act;
  look: Look;
  /** The rule in a sentence: the hint of a ghost, a place or a line in the strip. */
  says: string;
}

/** A session that is going on now, by its phase (OvNow.phase). */
export const PHASES: Record<ShiftPhase, Rule> = {
  preparing: { place: "terminal", act: "work", look: "run", says: "A ghost starting on a ticket reads it at the terminal in the greenhouse." },
  writing: { place: "fabricator", act: "weld", look: "run", says: "A ghost writing a change builds it at the bench in the workshop." },
  fixing: { place: "fabricator", act: "weld", look: "run", says: "A ghost fixing what the checks or the reviewer found carries the change back to the workshop's bench." },
  checks: { place: "rack", act: "scan", look: "run", says: "While the checks run on a change, its ghost tends the server rack in the control room." },
  review: { place: "holotable", act: "holo", look: "stand", says: "A change in review lies on the hologram table in the control room; its ghost stands by while the reviewer reads it." },
  merging: { place: "pad", act: "lift", look: "run", says: "An approved change goes out from the landing pad: its ghost carries it to the shuttle." },
  scheduled: { place: "press", act: "pack", look: "machine", says: "A scheduled job runs the press in the print shop by itself while its run lasts." },
  lead: { place: "console", act: "work", look: "run", says: "VECTOR, the lead, works at its own console in the control room." },
  waiting: { place: null, act: "idle", look: "rest", says: "A session waiting for a free work slot, an account's reset or its turn isn't worked on: its ghost rests in the quarters." },
  asks: { place: "booth", act: "idle", look: "ask", says: "A ghost waiting for your answer stands at the comms booth in the galley, on an amber ring." },
  stuck: { place: "fabricator", act: "idle", look: "stuck", says: "A stuck ticket stops its ghost where the work was, on a red ring, and that room's light turns red until someone decides." },
  elsewhere: { place: null, act: "idle", look: "off", says: "A session that runs on someone's own computer isn't drawn on the station; the strip under it lists it." },
  done: { place: null, act: "idle", look: "rest", says: "Finished work isn't worked on: its ghost rests in the quarters." },
  unknown: { place: "unknown", act: "idle", look: "unknown", says: "The store said something this page doesn't know, so its ghost stands at the junction on a grey ring, not in a room." },
};

/** A card that needs a person (OvNeed.kind): who stands where for it, if anyone. */
export const NEEDS: Record<OvNeedKind, Rule> = {
  request: { place: "booth", act: "idle", look: "ask", says: "A ghost that asked you a question stands at the comms booth in the galley, on an amber ring, until you answer." },
  proposal: { place: "booth", act: "idle", look: "ask", says: "A proposal waits for your yes or no: its ghost stands at the comms booth, on an amber ring." },
  intake: { place: "booth", act: "idle", look: "ask", says: "A proposal in the tracker's intake waits for your decision: its ghost stands at the comms booth, on an amber ring." },
  schedule_draft: { place: "booth", act: "idle", look: "ask", says: "A job VECTOR drafted waits for your yes: VECTOR stands at the comms booth, on an amber ring." },
  feedback_change: { place: "booth", act: "idle", look: "ask", says: "A change from your feedback waits for your yes: its ghost stands at the comms booth, on an amber ring." },
  stuck: { place: "fabricator", act: "idle", look: "stuck", says: "A stuck ticket stops its ghost where the work was, on a red ring, and that room's light turns red until someone decides." },
  failed_run: { place: "press", act: "idle", look: "stuck", says: "A scheduled job whose last run failed leaves the press stopped and the print shop's light red." },
  tracker_due: { place: null, act: "idle", look: "off", says: "A ticket of yours that is due is yours, not a ghost's: it isn't drawn." },
};

/** Something that finished (OvDone.kind), shown once when it happens while the page is open. */
export const DONE: Record<OvDoneKind, { place: PlaceId; how: "ok" | "fail" | "ship"; says: string }> = {
  merged: { place: "pad", how: "ship", says: "A merge sends the shuttle off from the landing pad." },
  closed: { place: "fabricator", how: "fail", says: "A change closed without merging flashes the workshop red once." },
  digest: { place: "press", how: "ok", says: "A digest filed by a scheduled job lights the print shop once." },
  finding: { place: "press", how: "ok", says: "A finding filed by a doctor job lights the print shop once." },
  failed: { place: "press", how: "fail", says: "A scheduled run that failed flashes the print shop red once." },
};

/** The rule for a phase the page may not know: anything that isn't in the table is unknown. */
export const phaseRule = (phase: string): Rule => (Object.prototype.hasOwnProperty.call(PHASES, phase) ? PHASES[phase as ShiftPhase] : PHASES.unknown);
export const needRule = (kind: string): Rule => (Object.prototype.hasOwnProperty.call(NEEDS, kind) ? NEEDS[kind as OvNeedKind] : PHASES.unknown);

/**
 * When one ghost has several things at once, the one it is drawn for: what waits on you first,
 * then what is stuck, then work, then a machine's run. The others light their places.
 */
export const RANK: Record<Look, number> = { ask: 0, stuck: 1, run: 2, stand: 3, unknown: 4, machine: 5, rest: 6, off: 7 };

/** The places, in words: a name for each, and which room it is in on the station (post.json's room types). */
export const PLACE: Record<PlaceId, { name: string; room: string | null }> = {
  terminal: { name: "terminal", room: "c" },
  fabricator: { name: "workshop bench", room: "d" },
  core: { name: "power core", room: "d" },
  rack: { name: "server rack", room: "b" },
  holotable: { name: "hologram table", room: "b" },
  console: { name: "lead's console", room: "b" },
  press: { name: "press", room: "e" },
  booth: { name: "comms booth", room: "f" },
  pad: { name: "landing pad", room: null },
  unknown: { name: "junction", room: null },
};

/** The other rules the picture follows, each a sentence the page can say. */
export const RULES = {
  rest: "A ghost with nothing going on rests in the quarters or the galley.",
  carry: "A ghost carrying a crate is taking its change to the next place: to review, back for a fix, or out to the pad.",
  ring: "A ghost's ring is green while it works, amber while it waits for you, red while it is stuck and grey when the store said something unknown.",
  badge: "Each ghost wears its portrait over its head; its name shows when you point at it.",
  frozen: "When the store can't be read, the station says so and stands still: nobody walks and no loop plays until it answers again.",
  sample: "Sample data: the companies and the work shown are made up for this demonstration.",
} as const;

// Snoozing a Needs you item on the Command Center (views/Overview.tsx; docs/shift.md, "Snooze"):
// set aside until a chosen time, then back by itself. A snooze never lasts past the item's own
// limit: a request's expiry, or a due date still ahead, whichever comes first. It is kept in this
// browser only (like the company chips' narrowing): the store never hears of it, and nothing is
// answered, dismissed or hidden for good.
import { clock, when } from "./time";
import type { OvNeed } from "./api/types";

export const SNOOZE_KEY = "board.overview.snoozed";
const HOUR = 3_600_000;

/** Which item a snooze is for: its company, its kind and its own id (a request's Q-n, a ticket's ref). */
export function needKey(n: OvNeed): string {
  return [n.company, n.kind, n.request?.short_id || n.ref || n.short_id || n.title].join("|");
}

/** The latest a snooze may last for this item, in ms, or null when nothing limits it. An expiry
 *  already past stays the limit (it can't be snoozed); a due date already past doesn't limit it. */
export function limitOf(n: OvNeed, now: number): number | null {
  const exp = n.request?.expires_at ? Date.parse(n.request.expires_at) : NaN;
  const due = n.due_at ? Date.parse(n.due_at) : NaN;
  const all = [exp, due > now ? due : NaN].filter((t) => Number.isFinite(t));
  return all.length ? Math.min(...all) : null;
}

/** 09:00 local on the day `days` from `now`. */
const nineOn = (now: number, days: number) => {
  const d = new Date(now);
  d.setDate(d.getDate() + days);
  d.setHours(9, 0, 0, 0);
  return d.getTime();
};

/** "11:00" today, else "1 Dec 09:00". */
const at = (t: number, now: number) => `${when(t, now)}${new Date(t).toDateString() !== new Date(now).toDateString() ? ` ${clock(t)}` : ""}`;

export interface SnoozeChoice {
  label: string;
  until: number;
  /** The hover hint: when it comes back, in words. */
  hint: string;
}

/** What the snooze menu offers: 1 hour, 4 hours, tomorrow 09:00, Monday 09:00; each that would
 *  reach the item's limit is left out, and "Until it expires" (or "Until it's due") is offered in
 *  their place. Empty when the limit is already here. */
export function choices(n: OvNeed, now: number): SnoozeChoice[] {
  const limit = limitOf(n, now);
  if (limit !== null && limit <= now) return [];
  const monday = nineOn(now, ((8 - new Date(now).getDay()) % 7) || 7);
  const plain: [string, number][] = [["1 hour", now + HOUR], ["4 hours", now + 4 * HOUR], ["Tomorrow 09:00", nineOn(now, 1)], ["Monday 09:00", monday]];
  const out = plain.filter(([, t]) => limit === null || t < limit)
    .map(([label, t]) => ({ label, until: t, hint: `Snooze until ${at(t, now)}` }));
  if (limit !== null && out.length < plain.length) {
    const word = endWord(n, now);
    out.push({ label: `Until ${word}`, until: limit, hint: `Snooze until ${word}, ${at(limit, now)}: a snooze never lasts past that` });
  }
  return out;
}

/** "it expires" for a request's expiry, "it's due" for a due date. */
export function endWord(n: OvNeed, now: number): string {
  const exp = n.request?.expires_at ? Date.parse(n.request.expires_at) : NaN;
  return limitOf(n, now) === exp ? "it expires" : "it's due";
}

/** A chosen time, cut to the item's limit; null when it isn't ahead of now. */
export function clamp(n: OvNeed, until: number, now: number): number | null {
  if (!Number.isFinite(until) || until <= now) return null;
  const limit = limitOf(n, now);
  if (limit !== null && limit <= now) return null;
  return limit === null ? until : Math.min(until, limit);
}

/** The snoozes still running at `now`, from what this browser kept (anything unreadable is dropped). */
export function alive(kept: unknown, now: number): Record<string, number> {
  const out: Record<string, number> = {};
  if (!kept || typeof kept !== "object" || Array.isArray(kept)) return out;
  for (const [k, v] of Object.entries(kept as Record<string, unknown>)) if (typeof v === "number" && v > now) out[k] = v;
  return out;
}

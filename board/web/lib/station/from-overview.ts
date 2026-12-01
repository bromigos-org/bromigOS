// The session store's answer (GET /api/overview, as lib/api/read.ts made it) as the station's
// decks. Nothing is added that the answer didn't say: a ghost is on a deck because the store lists
// it in the company's crew or names it on a piece of work, and each piece of work is at the place
// its phase or its card's kind says (phases.ts).
import type { OverviewDoc, OvNeed, OvNow } from "../api/types";
import { DONE, needRule, phaseRule } from "./phases";
import type { Deck, StationData, Work } from "./types";

/** The board's route for a store address: "/c/a/s/ses_x[/event/n|/request/q]" → "c/a/s/ses_x". */
export function routeOf(open: string | null): string | null {
  const m = open ? /^\/?(c\/[a-z0-9][a-z0-9-]{0,62}\/s\/ses_[0-9a-z]{26})(?:\/|$)/.exec(open) : null;
  return m ? m[1] : null;
}

const nowWork = (n: OvNow, i: number): Work => ({
  key: `now:${n.company}:${n.short_id || n.open || n.schedule_id || i}`, ghost: n.ghost, word: n.phase, rule: phaseRule(n.phase),
  title: n.title, short: n.short_id, open: routeOf(n.open), since: n.since, plain: n.phrase,
});

const needWork = (n: OvNeed, i: number): Work => ({
  key: `need:${n.company}:${n.kind}:${n.short_id || n.ref || n.open || i}`, ghost: n.ghost, word: n.kind, rule: needRule(n.kind),
  title: n.title, short: n.short_id, open: routeOf(n.open), since: n.at, plain: n.plain || n.why,
});

/**
 * Each company's deck from the answer. `sample`: the answer is a fixture's, and the page says so.
 * A company whose store the follower can't read now keeps what it last gave, frozen (state "down").
 */
export function fromOverview(doc: OverviewDoc | null, sample = false): StationData {
  if (!doc || !doc.available) return { known: false, sample, read_at: doc?.read_at ?? null, decks: [] };
  const health = new Map(doc.health.map((h) => [h.company, h]));
  const decks: Deck[] = doc.companies.map((c) => {
    const mine = <T extends { company: string }>(rows: T[]) => rows.filter((r) => r.company === c.slug);
    const h = health.get(c.slug);
    // a ticket that is a person's own (tracker_due) is theirs, not a ghost's: never on a deck
    const work = [...mine(doc.now).map(nowWork), ...mine(doc.needs_you).filter((n) => n.kind !== "tracker_due").map(needWork)];
    const running = new Set(mine(doc.now).filter((n) => n.phase === "scheduled" && n.schedule_id).map((n) => n.schedule_id!));
    const crew = [...new Set([...mine(doc.crew).map((g) => g.ghost), ...work.map((w) => w.ghost).filter((g): g is string => !!g)])];
    return {
      slug: c.slug, name: c.name, color: c.color,
      state: h?.state === "never" ? "never" : h?.state === "down" ? "down" : "ok",
      words: h?.state === "down" ? h.words : "",
      crew, work,
      jobs: mine(doc.schedules).map((s) => ({ id: s.id, title: s.title, ghost: s.ghost, next_run: s.next_run, last: s.last.result, running: running.has(s.id) || s.last.result === "running" })),
      done: mine(doc.done).filter((d) => d.kind in DONE).map((d, i) => ({ key: `${d.kind}:${d.short_id || d.open || d.schedule_id || i}:${d.at ?? ""}`, kind: d.kind, at: d.at, ghost: d.ghost, title: d.title })),
    };
  });
  return { known: true, sample, read_at: doc.read_at, decks };
}

// "Show me today": the same decks, scrubbed through the day from the store's own events. Each
// work session in a company's room carries its phases through the events the room read
// (bromigos_homelab.shift.phase_steps: every state.changed, merge and close, with its time); a
// scheduled job's runs are the calendar's `ran` items. At any moment of the day a session is in
// the last phase it entered before that moment, and the deck is drawn from that, by the same
// rules as the live one (phases.ts). Nothing is filled in between two events.
//
// What it can't show (and the page says so): sessions the room didn't read events for (it reads
// the newest 30), how long a scheduled run lasted (the store keeps when it ran and how it ended,
// so a run is shown for RUN_MS), and the reviewer's own ghost (a review seat isn't on a session).
import type { OverviewDoc, ShiftDoc } from "../api/types";
import { routeOf } from "./from-overview";
import { phaseRule } from "./phases";
import type { Deck, Finish, StationData, Work } from "./types";

/** How long a scheduled run is shown running in a replay: the store says when it ran, not for how long. */
export const RUN_MS = 4 * 60_000;

export interface Replay {
  from: number;
  to: number;
  /** The times something changed, for the scrubber's ticks. */
  marks: number[];
  /** How many sessions and runs it was made from. */
  sessions: number;
  runs: number;
  at(t: number): StationData;
}

export function buildReplay(ov: OverviewDoc, shift: ShiftDoc, from: number, to: number, idOf: (callsign: string) => string | null): Replay {
  const marks = new Set<number>();
  const companies = ov.companies.map((c) => {
    const room = shift.companies.find((r) => r.tenant === c.slug);
    const rows = (room?.lanes ?? []).flatMap((l) => l.rows).filter((r) => r.phases.length && Date.parse(r.phases[r.phases.length - 1].at) >= from);
    for (const r of rows) for (const p of r.phases) { const t = Date.parse(p.at); if (t >= from && t <= to) marks.add(t); }
    const runs = ov.calendar.filter((i) => i.company === c.slug && i.kind === "ran" && Date.parse(i.at) >= from && Date.parse(i.at) <= to);
    for (const r of runs) marks.add(Date.parse(r.at));
    return { c, rows, runs };
  });
  const sessions = companies.reduce((n, x) => n + x.rows.length, 0), runs = companies.reduce((n, x) => n + x.runs.length, 0);
  return {
    from, to, sessions, runs, marks: [...marks].sort((a, b) => a - b),
    at(t: number): StationData {
      const decks: Deck[] = companies.map(({ c, rows, runs: ran }) => {
        const work: Work[] = [], done: Finish[] = [];
        for (const r of rows) {
          const steps = r.phases.filter((p) => Date.parse(p.at) <= t);
          if (!steps.length) continue;
          const now = steps[steps.length - 1], ghost = idOf(r.ghost);
          if (now.phase === "done") { done.push({ key: `replay:${r.id}`, kind: "merged", at: now.at, ghost, title: r.title }); continue; }
          work.push({ key: `replay:${r.id}`, ghost, word: now.phase, rule: phaseRule(now.phase), title: r.plain_title || r.title, short: r.short,
            open: routeOf(r.route), since: now.at, plain: r.phrase });
        }
        for (const i of ran) {
          const at = Date.parse(i.at);
          if (at > t) continue;
          if (i.state === "failed") done.push({ key: `ran:${i.schedule_id}:${i.at}`, kind: "failed", at: i.at, ghost: i.ghost, title: i.title });
          else if (t - at < RUN_MS) work.push({ key: `ran:${i.schedule_id}:${i.at}`, ghost: i.ghost, word: "scheduled", rule: phaseRule("scheduled"), title: i.title, short: "", open: routeOf(i.open), since: i.at, plain: "" });
          else done.push({ key: `ran:${i.schedule_id}:${i.at}`, kind: "digest", at: i.at, ghost: i.ghost, title: i.title });
        }
        const crew = [...new Set([...ov.crew.filter((g) => g.company === c.slug).map((g) => g.ghost), ...work.map((w) => w.ghost).filter((g): g is string => !!g)])];
        return { slug: c.slug, name: c.name, color: c.color, state: "ok", words: "", crew, work, jobs: [], done };
      });
      return { known: true, sample: false, read_at: t, decks };
    },
  };
}

// The station without a browser (lib/station/): the one table that says where each phase, card and
// finish is drawn, the decks it makes from the store's answer, the floor its ghosts walk on, and
// the day it plays back. The walk is the part that must never go wrong: whatever the store sends
// and however often, every ghost is on a stretch of floor between two joined stops.
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { readOverview, readShift } from "../lib/api/read";
import { OV_DONE_KINDS, OV_NEED_KINDS, SHIFT_PHASES } from "../lib/api/types";
import { sanePack } from "../lib/post/sane";
import { saneStation } from "../lib/station";
import { fromOverview, routeOf } from "../lib/station/from-overview";
import { DeckModel, bestFor, withBooth } from "../lib/station/model";
import { DONE, NEEDS, PHASES, PLACE, RANK, RULES, needRule, phaseRule, type PlaceId } from "../lib/station/phases";
import { buildReplay } from "../lib/station/replay";
import type { Deck, StationPack, Work } from "../lib/station/types";

test.beforeEach(({}, info) => test.skip(info.project.name !== "desktop", "no browser needed: once is enough"));

const ART = new URL("../public/post/", import.meta.url).pathname;
const post = sanePack(JSON.parse(readFileSync(`${ART}post.json`, "utf8")))!;
const shipped = saneStation(JSON.parse(readFileSync(`${ART}station.json`, "utf8")));
const contract = (n: string) => JSON.parse(readFileSync(new URL(`./contract/${n}.json`, import.meta.url), "utf8"));
const ov = readOverview(contract("station-overview"));
const sample = fromOverview(ov, true);
const PACKS: [string, StationPack][] = [["without the booth", { bodies: {}, booth: null }], ["with the booth", { bodies: {}, booth: { tall: 0.06 } }], ["as shipped", shipped]];

// ---------------------------------------------------------------- the table

/** Where each phase the store can send is drawn: the place, and how. */
const WANT: Record<(typeof SHIFT_PHASES)[number], [PlaceId | null, string]> = {
  preparing: ["terminal", "run"], writing: ["fabricator", "run"], fixing: ["fabricator", "run"], checks: ["rack", "run"], review: ["holotable", "stand"],
  merging: ["pad", "run"], scheduled: ["press", "machine"], lead: ["console", "run"], waiting: [null, "rest"], asks: ["booth", "ask"],
  stuck: ["fabricator", "stuck"], elsewhere: [null, "off"], done: [null, "rest"], unknown: ["unknown", "unknown"],
};

test("the table: every phase the store can send has its place and its look", () => {
  expect(Object.keys(PHASES).sort()).toEqual([...SHIFT_PHASES].sort());
  for (const p of SHIFT_PHASES) expect([PHASES[p].place, PHASES[p].look], p).toEqual(WANT[p]);
});

test("the table: every card that needs a person and every finish has its rule", () => {
  expect(Object.keys(NEEDS).sort()).toEqual([...OV_NEED_KINDS].sort());
  expect(Object.keys(DONE).sort()).toEqual([...OV_DONE_KINDS].sort());
  for (const k of ["request", "proposal", "intake", "schedule_draft", "feedback_change"] as const) expect([NEEDS[k].place, NEEDS[k].look], k).toEqual(["booth", "ask"]);
  expect([NEEDS.stuck.place, NEEDS.stuck.look]).toEqual(["fabricator", "stuck"]);
  expect([NEEDS.failed_run.place, NEEDS.failed_run.look]).toEqual(["press", "stuck"]);
  expect(NEEDS.tracker_due.look).toBe("off");
  expect(DONE.merged.how).toBe("ship");
});

test("the table: a phase or a card the page doesn't know stands at the junction, never in a room", () => {
  for (const w of ["", "teleporting", "Writing", "__proto__", "constructor", "toString", "<b>x</b>"]) {
    expect(phaseRule(w).place, w).toBe("unknown");
    expect(needRule(w).place, w).toBe("unknown");
  }
  expect(PLACE.unknown.room).toBeNull();
});

test("the table: every rule has its sentence, and every place stands on the deck", () => {
  for (const r of [...Object.values(PHASES), ...Object.values(NEEDS)]) expect(r.says).toMatch(/^[A-Z].{20,}\.$/);
  for (const r of Object.values(DONE)) expect(r.says).toMatch(/^A .{15,}\.$/);
  for (const says of Object.values(RULES)) expect(says).toMatch(/\.$/);
  for (const [name, pack] of PACKS) {
    const m = new DeckModel(withBooth(post.map, pack.booth), pack);
    const places = new Set([...Object.values(PHASES), ...Object.values(NEEDS)].map((r) => r.place).filter((p): p is PlaceId => !!p));
    for (const p of places) {
      expect(m.spots[p], `${p} ${name}`).toBeTruthy();
      expect(m.spots[p].stops.length, `${p} ${name}`).toBeGreaterThan(0);
      for (const s of m.spots[p].stops) expect(m.stops.has(s), `${p} ${s}`).toBe(true);
      // each place is in the room the table says
      const room = PLACE[p].room;
      expect(m.spots[p].room?.type ?? null, `${p} ${name}`).toBe(room);
    }
    expect(m.homes.length).toBeGreaterThanOrEqual(12);
  }
});

test("the table: a ghost is drawn for what waits on you first, then what is stuck, then work", () => {
  expect(RANK.ask).toBeLessThan(RANK.stuck);
  expect(RANK.stuck).toBeLessThan(RANK.run);
  const w = (key: string, word: string, look = phaseRule(word)): Work => ({ key, ghost: "builder", word, rule: look, title: key, short: "", open: null, since: null, plain: "" });
  const deck = { ...sample.decks[0], work: [w("a", "writing"), w("b", "request", needRule("request")), w("c", "checks"), w("d", "scheduled")] };
  expect(bestFor(deck).get("builder")?.key).toBe("b");
  // a scheduled job's machine runs by itself: nobody is sent to it
  expect(bestFor({ ...deck, work: [w("d", "scheduled")] }).has("builder")).toBe(false);
});

// ---------------------------------------------------------------- the decks from the store's answer

test("the decks: each company's deck from the answer, every session at its phase's place", () => {
  expect(sample.known).toBe(true);
  expect(sample.decks.map((d) => d.name)).toEqual(["Example Co", "Night Block"]);
  const co = sample.decks[0];
  for (const n of ov.now.filter((x) => x.company === "example-co")) {
    const w = co.work.find((x) => x.title === n.title)!;
    expect(w.rule, n.title).toBe(PHASES[n.phase]);
    expect(w.ghost).toBe(n.ghost);
    expect(w.open).toBe(routeOf(n.open));
  }
  for (const g of ov.crew.filter((x) => x.company === "example-co")) expect(co.crew).toContain(g.ghost);
  expect(co.work.some((w) => w.word === "tracker_due")).toBe(false);
  // nothing in an answer that was never read
  expect(fromOverview(null).known).toBe(false);
  expect(fromOverview({ ...ov, available: false }).decks).toEqual([]);
  // a company whose store the follower can't read is frozen, and says why
  const down = fromOverview({ ...ov, health: ov.health.map((h) => (h.company === "night-block" ? { ...h, state: "down", words: "refused" } : h)) });
  expect(down.decks.map((d) => d.state)).toEqual(["ok", "down"]);
  expect(routeOf("/c/example-co/s/ses_aaaaaaaaaaaaaaaaaaaaaaaaaa/request/Q-3")).toBe("c/example-co/s/ses_aaaaaaaaaaaaaaaaaaaaaaaaaa");
  for (const bad of ["javascript:alert(1)", "//evil.example/c/a/s/ses_aaaaaaaaaaaaaaaaaaaaaaaaaa", "/c/A/s/x", null]) expect(routeOf(bad)).toBeNull();
});

test("the deck: each ghost stands at its place for the sample day, facing its work", () => {
  const m = new DeckModel(post.map, shipped);
  m.set(sample.decks[0]);
  const at = (g: string) => [...m.figures.values()].find((f) => f.ghost === g)!;
  const want: [string, PlaceId | null][] = [["designer", "fabricator"], ["researcher", "fabricator"], ["builder", "rack"], ["tester", "holotable"],
    ["planner", "pad"], ["vector", "console"], ["reviewer", "booth"], ["scout", "fabricator"], ["security", "unknown"], ["analyst", null], ["ci_doctor", null], ["gatekeeper", null]];
  for (const [g, p] of want) {
    const f = at(g);
    if (p) expect(m.spots[p].stops, g).toContain(f.stop);
    else expect(f.stop, g).toBe(f.home);
  }
  expect(at("designer").look).toBe("weld");
  expect(at("builder").look).toBe("scan");
  expect(at("reviewer").look).toBe("idle");
  // the work loops face the thing: mirrored when the loop was painted facing the other way
  for (const g of ["designer", "builder", "vector"]) { const f = at(g), face = m.spots[f.work!.rule.place!].face; expect(f.flip, g).toBe(face !== f.body.side.work); }
  // two ghosts at one place never stand on one stop
  const stops = [...m.figures.values()].filter((f) => f.state === "at").map((f) => f.stop);
  expect(new Set(stops).size).toBe(stops.length);
  // the scheduled run is the press's own; the failed run stops it and lights the print shop red
  expect(m.machineLook("press")).toBe("idle");
  const press = m.spots.press.room!;
  expect(m.stuck(press)).toBe(true);
  expect(m.roomLook(m.spots.rack.room!)).toBe("work");
  expect(m.shuttleWanted).toBe(true);
});

test("the deck: whatever the store sends, every ghost stays on the floor", () => {
  const words = [...SHIFT_PHASES, "teleporting"];
  const ghosts = ["designer", "builder", "tester", "researcher", "planner", "reviewer", "analyst", "vector"];
  for (const [name, pack] of PACKS) {
    const m = new DeckModel(withBooth(post.map, pack.booth), pack);
    let seed = 7;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const base = sample.decks[0];
    for (let round = 0; round < 160; round++) {
      const work: Work[] = ghosts.filter(() => rnd() < 0.7).map((g, i) => {
        const word = words[Math.floor(rnd() * words.length)];
        return { key: `k${i}`, ghost: g, word, rule: phaseRule(word), title: `t${i}`, short: "", open: null, since: null, plain: "" };
      });
      const deck: Deck = { ...base, crew: ghosts, work, done: rnd() < 0.2 ? [{ key: `m${round}`, kind: "merged", at: null, ghost: null, title: "x" }] : [] };
      m.set(deck);
      for (let k = 0; k < 1 + Math.floor(rnd() * 40); k++) {
        m.step(0.05 + rnd() * 0.2);
        expect(m.off(), `${name} round ${round}`).toBeLessThan(0.75);
      }
    }
    // and every ghost that has work gets there in the end
    for (let k = 0; k < 600; k++) m.step(0.1);
    for (const it of m.work) if (it.who && it.stop) expect(m.figures.get(it.who)!.stop, `${name} ${it.w.word}`).toBe(it.stop);
  }
});

test("the deck: a hand-off carries the change to the next place", () => {
  const m = new DeckModel(post.map, shipped);
  const deck = (word: string): Deck => ({ ...sample.decks[0], crew: ["designer"], work: [{ key: "s", ghost: "designer", word, rule: phaseRule(word), title: "t", short: "GS-1", open: null, since: null, plain: "" }], done: [] });
  m.set(deck("writing"));
  m.set(deck("checks"));
  const f = m.figures.get("designer")!;
  expect(f.state).toBe("walk");
  m.step(0.2);
  expect(f.carry).not.toBe(0);
  for (let k = 0; k < 300 && f.state === "walk"; k++) m.step(0.1);
  expect([f.state, f.carry, f.look]).toEqual(["at", 0, "scan"]);
  // going home to rest carries nothing
  m.set(deck("waiting"));
  m.step(0.2);
  expect(f.carry).toBe(0);
});

test("the deck: a stuck ticket stops its ghost where it last worked", () => {
  const m = new DeckModel(post.map, shipped);
  const deck = (word: string, need = false): Deck => ({ ...sample.decks[0], crew: ["builder"], done: [],
    work: [{ key: need ? "n" : "s", ghost: "builder", word, rule: need ? needRule(word) : phaseRule(word), title: "t", short: "", open: null, since: null, plain: "" }] });
  m.set(deck("checks"));
  m.set(deck("stuck", true), true);
  const f = m.figures.get("builder")!;
  expect(m.spots.rack.stops).toContain(f.stop);
  expect(f.work?.rule.look).toBe("stuck");
  expect(m.stuck(m.spots.rack.room)).toBe(true);
});

test("the deck: a store that can't be read stands still, and one never read shows nobody", () => {
  const m = new DeckModel(post.map, shipped);
  m.set(sample.decks[0]);
  m.set({ ...sample.decks[0], work: [], state: "down" });
  expect(m.frozen).toBe(true);
  const where = [...m.figures.values()].map((f) => [...f.pos]);
  m.step(1);
  expect([...m.figures.values()].map((f) => [...f.pos])).toEqual(where);
  m.set({ ...sample.decks[0], state: "never" });
  expect(m.known).toBe(false);
  expect([...m.figures.values()].every((f) => !f.shown)).toBe(true);
});

test("the art folder: station.json is made to fit, and a body that can't walk and stand isn't one", () => {
  expect(saneStation(null)).toEqual({ bodies: {}, booth: null });
  const odd = saneStation({ bodies: { "../x": { tall: 0.05, loops: { to: 1, away: 1, idle: 1 } }, ok_one: { tall: 0.05, loops: { to: 1, away: 1, idle: 1, "x/y": 1.2 }, side: { to: -1 } },
    lame: { tall: 0.05, loops: { idle: 1 } }, huge: { tall: 9, loops: { to: 1, away: 1, idle: 1 } } }, booth: { tall: 4 } });
  expect(Object.keys(odd.bodies)).toEqual(["ok_one"]);
  expect(odd.bodies.ok_one.loops).toEqual({ to: 1, away: 1, idle: 1 });
  expect(odd.bodies.ok_one.side).toEqual({ to: -1, away: 1, work: 1 });
  expect(odd.booth).toBeNull();
  // every body that ships has its loops in the folder
  for (const [id, b] of Object.entries(shipped.bodies)) for (const k of Object.keys(b.loops)) expect(() => readFileSync(`${ART}g-${id}-${k}.webp`), `${id} ${k}`).not.toThrow();
});

// ---------------------------------------------------------------- the day, played back

test("the replay: each session is in the phase it entered last, and a merge sends it off", () => {
  const shift = readShift(contract("station-shift"));
  const ids: Record<string, string> = { "Tester · Tess": "tester", "Builder · Max": "builder", "Designer · Diego": "designer", "Planner · Owen": "planner", "Scout · Skye": "scout", "Researcher · Ian": "researcher", "Security · Kai": "security", "Analyst · Nate": "analyst", "Reviewer · Ruth": "reviewer" };
  const from = Date.parse("2026-11-30T08:00:00Z"), to = Date.parse("2026-11-30T18:00:00Z");
  const r = buildReplay(ov, shift, from, to, (c) => ids[c] ?? null);
  expect(r.sessions).toBeGreaterThan(8);
  expect(r.runs).toBeGreaterThan(4);
  expect(r.marks[0]).toBeGreaterThanOrEqual(from);
  const at = (iso: string, title: string) => r.at(Date.parse(iso)).decks[0].work.find((w) => w.title === title)?.word ?? null;
  expect(at("2026-11-30T08:00:00Z", "Parser: empty input no longer crashes")).toBeNull();
  expect(at("2026-11-30T08:35:00Z", "Parser: empty input no longer crashes")).toBe("writing");
  expect(at("2026-11-30T10:35:00Z", "Parser: empty input no longer crashes")).toBe("merging");
  expect(at("2026-11-30T11:00:00Z", "Parser: empty input no longer crashes")).toBeNull();
  expect(r.at(Date.parse("2026-11-30T11:00:00Z")).decks[0].done.some((d) => d.kind === "merged")).toBe(true);
  expect(at("2026-11-30T14:30:00Z", "Shift window: the week calendar")).toBe("fixing");
  // a scheduled run shows at the press while it runs, then is a finish
  expect(r.at(Date.parse("2026-11-30T09:06:00Z")).decks[0].work.some((w) => w.word === "scheduled")).toBe(true);
  expect(r.at(Date.parse("2026-11-30T09:30:00Z")).decks[0].work.some((w) => w.word === "scheduled")).toBe(false);
  // at the end of the day it agrees with the live answer on every session it read
  const live = sample.decks[0].work, end = r.at(to).decks[0].work;
  for (const w of end.filter((x) => !x.key.startsWith("ran:"))) {
    const same = live.find((x) => x.title === w.title);
    if (same && same.word !== "stuck") expect(w.word, w.title).toBe(same.word);
  }
});

// One deck's state, with no page in it: which ghost stands where for which piece of work, where
// everyone is on the floor, and what each room and machine is doing. The page (deck.ts) only
// draws this; the tests run it without a browser.
//
// It is moved by two things only: set(), with the deck as the store's answer has it now, and
// step(), with the time that passed. Nothing here invents a ghost, a piece of work or a finish:
// a ghost is drawn because the store lists it, and it stands where its work's rule says.
import { type Machine, type Room, type Stops, chart, head, offPath, pad, place, rooms, stopId, walk } from "../post/floor";
import type { PostMap, Pt } from "../post/types";
import { DONE, PLACE, RANK, RULES, type Act, type Look, type PlaceId, type Rule } from "./phases";
import type { Body, Deck, Finish, StationPack, Work } from "./types";

/** Stage pixels a second, walking; slower with a crate. */
export const SPEED = 135;
const LOADED = 0.7;
/** How long a finish shows (the room's flash), and how long the shuttle waits on the pad after the last change it carried. */
export const SHOWS = { flash: 1.3, room: 3 };
const FLIGHT = 3.4, LINGER = 2.2;
export const LEGS = 1.3;

/** The shells' bodies, for a ghost that has none of its own yet: the art folder's lineman, owl and exo loops. */
export const SHELLS: Record<string, Body> = {
  lineman: { loops: {}, side: { to: -1, away: 1, work: 1 }, tall: 0.0505 },
  owl: { loops: {}, side: { to: -1, away: 1, work: -1 }, tall: 0.042 },
  exo: { loops: {}, side: { to: -1, away: 1, work: 1 }, tall: 0.063 },
};

export type Loop = "to" | "away" | Act;

export interface Figure {
  /** The ghost's public id. */
  ghost: string;
  /** Its own body ("g-<id>") or the shell it wears until it has one ("lineman"). */
  art: string;
  body: Body;
  pos: Pt;
  stop: string;
  path: string[];
  /** Where it rests. */
  home: string;
  /** idle: resting; walk: on the way; at: standing at its place. */
  state: "idle" | "walk" | "at";
  /** The work it is drawn for (the one that ranks first, RANK), and that work's rule. */
  work: Work | null;
  /** The place it was last drawn at for some work: where a stuck one stops, and where a hand-off starts. */
  last: PlaceId | null;
  look: Loop;
  flip: boolean;
  /** A crate in its arms on a hand-off: 0 none, else the side it is held to. */
  carry: -1 | 0 | 1;
  /** Shown as a figure: false while the deck isn't known. */
  shown: boolean;
}

/** A place on the deck: its room and machine (the pad, the console and the junction have no machine), and where ghosts stand for it. */
export interface Spot {
  place: PlaceId;
  room: Room | null;
  machine: Machine | null;
  stops: string[];
  face: 1 | -1;
  at: Pt;
}

export interface News { what: "ok" | "fail" | "ship"; place: PlaceId; at: Pt }

const hash = (s: string) => [...s].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);

/** The station's own drawing with the comms booth docked in the galley, when it is painted. */
export function withBooth(map: PostMap, booth: StationPack["booth"]): PostMap {
  if (!booth) return map;
  const start = { ...map.start };
  for (const [dock, [type, mach]] of Object.entries(start)) if (type === "f") start[dock] = [type, ["booth" as never, ...mach.slice(1)]];
  return { ...map, start, machTall: { ...map.machTall, booth: booth.tall } };
}

/**
 * The one piece of work each ghost is drawn for: the first in rank (RANK). A scheduled job's machine
 * runs by itself and a failed run stops it, so nobody is sent to either; work on someone's own
 * computer isn't on the station.
 */
export function bestFor(deck: Deck): Map<string, Work> {
  const best = new Map<string, Work>();
  for (const w of deck.work) {
    if (!w.ghost || w.rule.look === "off" || w.rule.look === "machine" || w.word === "failed_run") continue;
    const now = best.get(w.ghost);
    if (!now || RANK[w.rule.look] < RANK[now.rule.look]) best.set(w.ghost, w);
  }
  return best;
}

export class DeckModel {
  readonly rooms: Room[];
  readonly stops: Stops;
  readonly spots: Record<PlaceId, Spot>;
  readonly homes: string[] = [];
  readonly figures = new Map<string, Figure>();
  /** The pieces of work on the deck now, each with the ghost drawn for it (null: nobody stands there). */
  work: { w: Work; who: string | null; place: PlaceId | null; stop: string | null }[] = [];
  readonly ship = { state: "away" as "away" | "in" | "landed" | "out", t: 0, wait: 0, at: [0, 0] as Pt, home: [0, 0] as Pt, far: 1, look: "fly" as "idle" | "fly" | "fold", folded: 1, call: 0 };
  clock = 0;
  known = false;
  /** The store can't be read: everything stands where it was, nothing walks or plays. */
  frozen = false;
  news: News[] = [];
  private ends: { how: "ok" | "fail"; place: PlaceId; t: number }[] = [];
  private seenDone = new Set<string>();
  private fresh = true;

  constructor(readonly map: PostMap, readonly pack: StationPack) {
    this.rooms = rooms(map);
    this.stops = chart(map, this.rooms);
    const P = pad(map), spots = {} as Record<PlaceId, Spot>;
    const roomOf = (type: string | null) => (type ? this.rooms.find((R) => R.type === type) ?? null : null);
    spots.pad = { place: "pad", room: null, machine: null, stops: [stopId.pad, ...P.rest.map((_, n) => stopId.padRest(n))], face: 1, at: P.spot };
    for (const R of this.rooms)
      for (const m of R.machines) {
        const id = m.kind as PlaceId;
        if (spots[id]) continue;
        const near = this.near(R, m.stand, `m${m.n}`, m.kind === "booth" ? 62 : 34);
        // at the comms booth a ghost stands beside it, so its amber lamp stays in sight; at a machine, in front of it
        const stops = id === "booth" ? [...near, stopId.machine(R.id, m.n)] : [stopId.machine(R.id, m.n), ...near];
        spots[id] = { place: id, room: R, machine: m, stops, face: R.flip ? -1 : 1, at: this.stops.get(stops[0])!.p };
      }
    // the lead's console: the control room's own fittings
    const b = roomOf(PLACE.console.room);
    // (a step along its desk from the room's own spot, so it doesn't stand on whoever tends the rack beside it)
    if (b) {
      const c = this.add(`k:${b.id}`, [b.spot[0] + (b.flip ? -60 : 60), b.spot[1] - 24], stopId.inside(b.id));
      spots.console = { place: "console", room: b, machine: null, stops: [c, stopId.spot(b.id)], face: b.face, at: this.stops.get(c)!.p };
    }
    // the comms booth: its own machine in the galley when it is painted, else the galley's own counter
    const f = roomOf(PLACE.booth.room);
    if (!spots.booth && f) spots.booth = { place: "booth", room: f, machine: null, stops: [stopId.spot(f.id), ...this.near(f, f.spot, "b")], face: f.face, at: f.spot };
    // the junction: anything the page doesn't know stands here, in the corridor, never in a room
    const j = this.stops.get("j")!.p, p0 = this.stops.get("p0")!.p;
    const unk = [0.18, 0.34, 0.5, 0.66].map((t, i) => this.add(`u${i}`, [j[0] + (p0[0] - j[0]) * t, j[1] + (p0[1] - j[1]) * t], "j"));
    spots.unknown = { place: "unknown", room: null, machine: null, stops: unk, face: 1, at: this.stops.get(unk[0])!.p };
    this.spots = spots;
    // where ghosts rest: the quarters' own spots, then more of its floor, then the galley's: spread out over the open floor,
    // clear of the room's own fittings and its machines, each a few steps from the next
    for (const type of ["a", "f"]) {
      const R = roomOf(type);
      if (!R) continue;
      R.rest.forEach((_, n) => this.homes.push(stopId.rest(R.id, n)));
      const busy: Pt[] = [R.spot, ...R.machines.map((m) => m.stand), ...R.rest, ...(type === "f" ? [this.spots.booth?.at ?? R.spot] : [])];
      const grid: Pt[] = [];
      for (let u = 0.22; u <= 0.8; u += 0.1) for (let v = 0.22; v <= 0.8; v += 0.1) grid.push(this.floor(R, u, v));
      const far = (p: Pt, q: Pt) => Math.hypot(p[0] - q[0], (p[1] - q[1]) * 2);
      const picked: Pt[] = [];
      for (const p of grid.sort((a, b) => Math.min(...busy.map((q) => far(b, q))) - Math.min(...busy.map((q) => far(a, q))))) {
        if (picked.length >= (type === "a" ? 6 : 5)) break;
        if ([...busy, ...picked].every((q) => far(p, q) > 40)) picked.push(p);
      }
      picked.forEach((p, n) => this.homes.push(this.add(`h:${R.id}:${n}`, p, stopId.inside(R.id))));
    }
    if (!this.homes.length) P.rest.forEach((_, n) => this.homes.push(stopId.padRest(n)));
    this.ship.home = P.ship; this.ship.at = [...P.ship] as Pt;
  }

  /** A point on a room's floor: u along its first axis, v along its second, 0 to 1 corner to corner. */
  private floor(R: Room, u: number, v: number): Pt {
    const [a, b, c, d] = R.poly, lerp = (p: Pt, q: Pt, t: number): Pt => [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t];
    return lerp(lerp(a, b, u), lerp(d, c, u), v);
  }

  /** A new stop, joined to one that is already there by the floor between them. */
  private add(id: string, p: Pt, to: string): string {
    this.stops.set(id, { p, to: [to] });
    this.stops.get(to)!.to.push(id);
    return id;
  }

  /** Three more stops near a place, toward the room's middle: a second, a third and a fourth ghost there stand at them. */
  private near(R: Room, at: Pt, tag: string, spread = 34): string[] {
    const mid = this.stops.get(stopId.inside(R.id))!.p;
    const dx = mid[0] - at[0], dy = mid[1] - at[1], d = Math.hypot(dx, dy) || 1, nx = -dy / d, ny = dx / d;
    // beside it to either side, and a step back: three more who can each be seen
    return ([[0.35, spread], [0.35, -spread], [0.8, 0]] as const).map(([t, side], i) =>
      this.add(`n:${R.id}:${tag}:${i}`, [at[0] + dx * t + nx * side, at[1] + dy * t + ny * side * 0.6], stopId.inside(R.id)));
  }

  // ---------------------------------------------------------------- the deck, as the store has it now

  private figure(ghost: string): Figure {
    let f = this.figures.get(ghost);
    if (f) return f;
    const own = this.pack.bodies[ghost], shell = Object.keys(SHELLS)[hash(ghost) % 3];
    const home = this.homes[this.figures.size % this.homes.length];
    f = { ghost, art: own ? `g-${ghost}` : shell, body: own ?? SHELLS[shell], pos: [...this.stops.get(home)!.p] as Pt, stop: home, path: [], home,
      state: "idle", work: null, last: null, look: "idle", flip: false, carry: 0, shown: true };
    this.figures.set(ghost, f);
    return f;
  }

  /**
   * The deck as the store has it now. Each ghost is drawn for the one piece of work that ranks
   * first (RANK); the others light their places. `still`: nobody walks and nothing is shown once,
   * everyone simply stands where they belong (reduced motion, a frozen deck, the first reading).
   */
  set(deck: Deck | null, still = false): void {
    if (!deck || deck.state === "never") {
      this.known = false; this.work = []; this.news = []; this.fresh = true;
      for (const f of this.figures.values()) { f.work = null; f.shown = false; this.rest(f); }
      return;
    }
    this.frozen = deck.state === "down";
    const instant = still || this.fresh || this.frozen;
    this.known = true; this.fresh = false;
    for (const g of [...deck.crew].sort()) this.figure(g);
    // finishes that are new since the last reading, shown once
    for (const d of deck.done) {
      if (this.seenDone.has(d.key)) continue;
      this.seenDone.add(d.key);
      if (!instant) this.finish(d);
    }
    // who is drawn for what: the first in rank for each ghost
    const best = bestFor(deck);
    const taken = new Set<string>();
    this.work = [];
    // ghosts already standing somewhere keep their stop; the rest take the next free one at their place
    const order = [...deck.work].sort((a, b) => (a.key < b.key ? -1 : 1));
    for (const w of order) {
      const place = this.placeOf(w);
      const who = w.ghost && best.get(w.ghost) === w ? w.ghost : null;
      this.work.push({ w, who, place, stop: null });
    }
    for (const it of this.work) {
      if (!it.who || !it.place) continue;
      const f = this.figure(it.who), stops = this.spots[it.place].stops;
      if (f.work?.key === it.w.key && stops.includes(f.path.length ? f.path[f.path.length - 1] : f.stop) && !taken.has(f.stop)) it.stop = f.path.length ? f.path[f.path.length - 1] : f.stop;
      else it.stop = stops.find((s) => !taken.has(s)) ?? stops[0];
      taken.add(it.stop);
    }
    for (const f of this.figures.values()) {
      f.shown = deck.crew.includes(f.ghost);
      const it = this.work.find((x) => x.who === f.ghost);
      const was = f.work, from = f.last;
      f.work = it ? it.w : null;
      if (it?.place && it.stop) {
        const handoff = !instant && was && was.key === it.w.key && from && from !== it.place && it.w.rule.look !== "ask";
        if (instant) { place(this.stops, f, it.stop); this.stand(f, it); }
        else if (f.stop === it.stop && !f.path.length) this.stand(f, it);
        else { head(this.stops, f, it.stop); f.state = "walk"; f.carry = handoff ? 1 : 0; }
        f.last = it.place;
      } else {
        f.carry = 0;
        if (instant) this.rest(f);
        else if (f.stop !== f.home || f.path.length) { head(this.stops, f, f.home); f.state = "walk"; }
        else this.rest(f);
        if (!it) f.last = was && was.rule.look === "stuck" ? null : f.last;
      }
    }
    if (instant) { this.news = []; this.ends = []; this.ship.state = this.wanted ? "landed" : "away"; this.fly(); }
  }

  /** Where a piece of work is drawn: its rule's place, except that stuck work stops where its ghost last worked. */
  private placeOf(w: Work): PlaceId | null {
    let p = w.rule.place;
    if (w.rule.look === "stuck" && w.ghost && w.word === "stuck") {
      const last = this.figures.get(w.ghost)?.last;
      if (last && last !== "booth" && last !== "unknown") p = last;
    }
    return p && this.spots[p] ? p : p ? "unknown" : null;
  }

  private finish(d: Finish): void {
    const rule = DONE[d.kind];
    if (rule.how === "ship") { this.ship.call = this.clock + LINGER; return; }
    this.ends.push({ how: rule.how, place: rule.place, t: this.clock });
    this.news.push({ what: rule.how, place: rule.place, at: this.spots[rule.place]?.at ?? this.spots.unknown.at });
  }

  private rest(f: Figure): void { place(this.stops, f, f.home); f.state = "idle"; f.look = "idle"; f.flip = false; f.carry = 0; }

  /** Standing at its place: at work in the place's loop facing the thing, or standing by, waiting or stopped in the plain standing one. */
  private stand(f: Figure, it: { w: Work; place: PlaceId | null }): void {
    f.state = "at"; f.carry = 0;
    const r = it.w.rule, face = it.place ? this.spots[it.place].face : 1;
    if (r.look === "run") { f.look = r.act; f.flip = face !== f.body.side.work; if (r.act === "lift") { f.look = "lift"; f.flip = false; } }
    else { f.look = "idle"; f.flip = false; }
  }

  // ---------------------------------------------------------------- time

  step(dt: number): void {
    if (this.frozen) return;
    this.clock += dt;
    for (const f of this.figures.values()) {
      if (f.state !== "walk") continue;
      const moved = walk(this.stops, f, SPEED * (f.carry ? LOADED : 1) * dt);
      if (moved) {
        const kind = moved[1] > 0 ? "to" : "away", dir = moved[0] >= 0 ? 1 : -1;
        f.look = kind; f.flip = dir !== f.body.side[kind];
        if (f.carry) f.carry = dir as 1 | -1;
      }
      if (f.path.length) continue;
      const it = this.work.find((x) => x.who === f.ghost && x.stop === f.stop);
      if (it) this.stand(f, it);
      else { f.state = "idle"; f.look = "idle"; f.flip = false; f.carry = 0; }
    }
    this.shuttle(dt);
    this.ends = this.ends.filter((e) => this.clock - e.t < SHOWS.room);
  }

  /** The shuttle comes in while a change is carried out at the pad, and leaves when a merge sends it off. */
  private get wanted(): boolean {
    return this.work.some((x) => x.place === "pad") || this.clock < this.ship.call;
  }

  private shuttle(dt: number): void {
    const s = this.ship, wanted = this.wanted;
    if (s.state === "away" && wanted) { s.state = "in"; s.t = 0; }
    else if (s.state === "in") { s.t += dt; if (s.t >= FLIGHT) { s.state = "landed"; s.wait = 0; } }
    else if (s.state === "landed") { s.wait = wanted ? 0 : s.wait + dt; if (s.wait > LINGER) { s.state = "out"; s.t = 0; this.news.push({ what: "ship", place: "pad", at: [s.home[0], s.home[1] + 30] }); } }
    else if (s.state === "out") { s.t += dt; if (wanted && s.t < FLIGHT * 0.3) { s.state = "in"; s.t = FLIGHT - s.t; } else if (s.t >= FLIGHT) s.state = "away"; }
    this.fly();
  }

  private fly(): void {
    const s = this.ship;
    const up = s.state === "landed" ? 0 : s.state === "in" ? FLIGHT - s.t : s.state === "out" ? s.t : FLIGHT;
    s.far = Math.pow(Math.max(0, Math.min(1, up / FLIGHT)), 2.4);
    s.look = s.state === "landed" ? "idle" : up < LEGS ? "fold" : "fly";
    s.folded = s.state === "landed" ? 0 : Math.max(0, Math.min(1, up / LEGS));
    s.at = [s.home[0] + 330 * s.far, s.home[1] - 900 * s.far + (s.far > 0 ? Math.sin(this.clock * 5) * 2 : 0)];
  }

  // ---------------------------------------------------------------- what the page draws

  /** The work at a place, and in a room. */
  at(p: PlaceId): Work[] { return this.work.filter((x) => x.place === p).map((x) => x.w); }
  inRoom(R: Room): Work[] { return this.work.filter((x) => x.place && this.spots[x.place].room === R).map((x) => x.w); }

  private looks(p: (place: PlaceId) => boolean): Set<Look> { return new Set(this.work.filter((x) => x.place && p(x.place)).map((x) => x.w.rule.look)); }

  /** A room's clip: busy while work runs there (or a machine runs by itself), the finish for a moment after one ended well. */
  roomLook(R: Room): "done" | "work" | "idle" {
    if (this.ends.some((e) => e.how === "ok" && this.spots[e.place]?.room === R)) return "done";
    const l = this.looks((p) => this.spots[p].room === R);
    return l.has("run") || l.has("stand") || l.has("machine") ? "work" : "idle";
  }

  /** A room whose light is red: something there is stuck. */
  stuck(R: Room | null): boolean { return this.looks((p) => this.spots[p].room === R && (R !== null || p === "pad")).has("stuck"); }
  /** A room whose light is amber: something there waits for you. */
  asks(R: Room | null): boolean { return this.looks((p) => this.spots[p].room === R && (R !== null || p === "pad")).has("ask"); }

  /** A machine's loop: running while work runs at it (or its scheduled job runs), finished for a moment after one ended well. */
  machineLook(p: PlaceId): "run" | "done" | "idle" {
    const l = this.looks((q) => q === p);
    if (l.has("stuck")) return "idle";
    // the comms booth's amber lamp is "needs you": it runs while a ghost waits there
    if (l.has("run") || l.has("stand") || l.has("machine") || (p === "booth" && l.has("ask"))) return "run";
    return this.ends.some((e) => e.how === "ok" && e.place === p) ? "done" : "idle";
  }

  flash(R: Room | null, how: "ok" | "fail"): boolean {
    return this.ends.some((e) => e.how === how && this.clock - e.t < SHOWS.flash && (this.spots[e.place]?.room ?? null) === R);
  }

  /** Work at a place with no ghost standing there (no ghost named, or its ghost is drawn for something else): the place is marked. */
  alone(p: PlaceId): Work[] { return this.work.filter((x) => x.place === p && !x.who).map((x) => x.w); }

  get shuttleWanted(): boolean { return this.wanted; }

  /** How far the worst-placed ghost is from the floor (0: everyone is on a path). */
  off(): number { return Math.max(0, ...[...this.figures.values()].map((f) => offPath(this.stops, f.pos))); }

  /** A ghost in words, for its hint and the strip: where it is and why. */
  where(f: Figure): string {
    const w = f.work;
    if (!w) return f.state === "walk" ? "walking back to rest" : `resting: ${RULES.rest.toLowerCase()}`;
    const p = w.rule.place ? PLACE[w.rule.place].name : "";
    const verb = { run: "working at", stand: "standing by at", ask: "waiting for you at", stuck: "stuck at", machine: "at", unknown: "at", rest: "resting near", off: "away from" }[w.rule.look];
    return `${f.state === "walk" ? `walking to the ${p}` : `${verb} the ${p}`}`;
  }
}

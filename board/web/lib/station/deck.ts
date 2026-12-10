// One company's deck on the page: the station's paintings, its ghosts, and what the pointer
// reaches. It draws the model (model.ts) and nothing else, so a ghost at a place, a ring or a lit
// room is always the session store's doing.
//
// The same rules as the post (lib/post/post.ts), under the same Content-Security-Policy: every
// element is made with createElement, the store's words reach the page only through `title`,
// `aria-label` and text nodes, every position and size is set through the CSSOM, and every
// picture is asked for under the art folder's own address by a name this module made (a ghost's
// id is checked against the roster's shape before it is part of an address). It shares the post's
// stylesheet (post.css: the root is `.post.st`) and adds station.css.
import { CORRIDOR_Z, type Room, band } from "../post/floor";
import type { PostPack, Pt } from "../post/types";
import { DONE, PLACE, RULES, type PlaceId } from "./phases";
import { type Figure, type Loop, type News, DeckModel, withBooth } from "./model";
import type { Deck, StationPack, Work } from "./types";

const NS = "http://www.w3.org/2000/svg";
const el = <K extends keyof HTMLElementTagNameMap>(tag: K, cls = ""): HTMLElementTagNameMap[K] => { const e = document.createElement(tag); if (cls) e.className = cls; return e; };
const svg = <K extends keyof SVGElementTagNameMap>(tag: K, cls = ""): SVGElementTagNameMap[K] => { const e = document.createElementNS(NS, tag); if (cls) e.setAttribute("class", cls); return e; };
const css = (e: HTMLElement | SVGElement, props: Record<string, string>) => { for (const k in props) e.style.setProperty(k, props[k]); };
const play = (v: HTMLVideoElement) => { v.play().catch(() => { /* a clip that can't play leaves the room's still */ }); };
/** A ghost id that may become part of an address: the roster's shape. */
const GHOST = /^[a-z][a-z0-9_]{0,40}$/;

/** An animated picture that can be held still: under reduced motion or a frozen deck its first frame is drawn on a canvas in its place. */
class Pic {
  readonly img = el("img");
  private cv: HTMLCanvasElement | null = null;
  private up = false;
  private still = false;
  constructor(private parent: HTMLElement, private src: string) {
    this.img.alt = ""; this.img.hidden = true; this.img.decoding = "async";
    this.img.addEventListener("load", () => this.sync());
    parent.append(this.img);
  }
  warm(): void { if (!this.img.getAttribute("src")) this.img.src = this.src; }
  show(up: boolean, still: boolean): void { if (up === this.up && still === this.still && (!up || this.img.getAttribute("src"))) return; this.up = up; this.still = still; if (up) this.warm(); this.sync(); }
  private sync(): void {
    const frozen = this.up && this.still;
    this.img.hidden = !this.up || this.still;
    if (frozen && this.img.complete && this.img.naturalWidth && !this.cv) {
      this.cv = el("canvas");
      this.cv.width = this.img.naturalWidth; this.cv.height = this.img.naturalHeight;
      css(this.cv, { height: this.img.style.getPropertyValue("height") });
      this.cv.getContext("2d")?.drawImage(this.img, 0, 0);
      this.parent.insertBefore(this.cv, this.img);
    }
    if (this.cv) this.cv.hidden = !frozen;
  }
}

type Clip = "idle" | "work" | "done";
interface RoomView { R: Room; glow: HTMLImageElement; clips: Partial<Record<Clip, HTMLVideoElement>>; clip: Clip | null; hit: HTMLElement; after: Element; plate: HTMLElement }
interface MachView { place: PlaceId; pics: Record<"idle" | "run" | "done", Pic>; hit: HTMLElement; mark: HTMLElement }
interface FigView { f: Figure; node: HTMLElement; pics: Partial<Record<Loop, Pic>>; shown: Loop | null; ring: SVGSVGElement; hit: HTMLElement; spark: number; crate: HTMLImageElement | null; held: number; tag: HTMLElement }
const WALL = 86;
const EVERY: Record<string, number> = { weld: 0.12, crank: 0.15, holo: 0.32, work: 0.2, scan: 1.15, pack: 0.8 };

export interface DeckOptions {
  deck: Deck;
  post: PostPack;
  pack: StationPack;
  /** Where the art is served ("/post/"), and the ghosts' portraits ("/ghosts/"). */
  base: string;
  faces: string;
  /** Names by id ("Builder · Max"): the cast, old lore callsigns as the new ghost of their role. Any other id is a plain mark, never named. */
  names: Record<string, string>;
  /** A portrait-less ghost's job mark ("B") by id: shown in its badge until its portrait lands. */
  marks?: Record<string, string>;
  /** The cast id whose portrait an id wears. */
  faceIds?: Record<string, string>;
  reduced?: boolean;
  /** A ghost or a line was pressed: the board's own route for its session ("c/<co>/s/<id>"). */
  onOpen?: (route: string) => void;
  /** A room (or the pad, or the junction) was pressed: its places, for the host's panel. */
  onRoom?: (room: { name: string; places: PlaceId[] }) => void;
}

export class DeckView {
  readonly root: HTMLElement;
  readonly model: DeckModel;
  private stage!: HTMLElement;
  private fx!: SVGSVGElement;
  private size: Pt;
  private roomViews: RoomView[] = [];
  private machViews: MachView[] = [];
  private figViews = new Map<string, FigView>();
  private hits!: HTMLElement;
  private padHit!: HTMLElement;
  private padGlow!: HTMLImageElement;
  private padPlate!: HTMLElement;
  private unkHit!: HTMLElement;
  private ship!: { node: HTMLElement; shade: HTMLElement; pics: { idle: Pic; fly: Pic }; fold: HTMLElement; frames: number; frame: number; strip: string | null; warmed: boolean };
  private lights: Animation[] = [];
  private sparks = 0;
  private undo: (() => void)[] = [];
  private dead = false;
  private seen = true;
  private raf = 0;
  private last = 0;
  private painted = 0;
  private deck: Deck;

  constructor(host: HTMLElement, private o: DeckOptions) {
    this.deck = o.deck;
    this.model = new DeckModel(withBooth(o.post.map, o.pack.booth), o.pack);
    this.size = o.post.map.size;
    this.root = el("div", "post st");
    this.root.setAttribute("role", "group");
    this.root.setAttribute("aria-label", `${o.deck.name}'s deck: its ghosts at their work. The strip under it says the same in words.`);
    host.appendChild(this.root);
    this.build();
  }

  private get reduced(): boolean { return !!this.o.reduced || (typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches); }
  private get still(): boolean { return this.reduced || this.model.frozen || !this.model.known; }
  private get running(): boolean { return !this.dead && !this.still && this.seen && !document.hidden; }
  private url(name: string): string { return this.o.base + name; }
  private left = (p: Pt) => `${((p[0] / this.size[0]) * 100).toFixed(3)}%`;
  private top = (p: Pt) => `${((p[1] / this.size[1]) * 100).toFixed(3)}%`;
  private name(ghost: string): string | null { return GHOST.test(ghost) ? this.o.names[ghost] ?? null : null; }

  // ---------------------------------------------------------------- building: once

  private build(): void {
    const m = this.model, map = m.map, [W, H] = this.size;
    const stage = (this.stage = el("div", "station"));
    css(stage, { "--ar": String(W / H) });
    for (let k = 0; k < 3; k++) {
      const cv = el("canvas", "stars"), g = cv.getContext("2d");
      cv.width = W / 2; cv.height = H / 2; cv.setAttribute("aria-hidden", "true");
      css(cv, { "--d": `${2.4 + k * 1.3}s`, "--w": `${-k * 1.1}s` });
      let seed = 11 + k * 97;
      const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
      if (g) for (let i = 0; i < 190; i++) {
        g.fillStyle = ["#ffffff", "#bfe9ff", "#ffe3b0"][i % 3]; g.globalAlpha = 0.35 + rnd() * 0.65;
        g.beginPath(); g.arc(rnd() * cv.width, rnd() * cv.height, rnd() < 0.12 ? 0.8 : 0.45, 0, 7); g.fill();
      }
      stage.append(cv);
    }
    const pods = el("div", "pods"), hits = (this.hits = el("div", "hits"));
    pods.setAttribute("aria-hidden", "true");
    stage.append(pods);
    m.rooms.forEach((R, i) => {
      const rect = (e: HTMLElement) => {
        css(e, { left: `${(R.rect[0] / W) * 100}%`, top: `${(R.rect[1] / H) * 100}%`, width: `${(R.rect[2] / W) * 100}%`, height: `${(R.rect[3] / H) * 100}%`, "z-index": String(R.z) });
        if (R.flip) e.classList.add("flip");
      };
      const still = el("img", "pod"), glow = el("img", "glow");
      still.alt = ""; still.src = this.url(`pod-${R.type}.webp`); rect(still);
      glow.alt = ""; glow.src = this.url(`glow-${R.type}.webp`); rect(glow);
      css(glow, { "--d": `${2.1 + ((i * 0.83) % 2.4)}s`, "--w": `${-(i * 1.37)}s` });
      pods.append(still, glow);
      const hit = this.hit("room");
      this.shape(hit, R.poly);
      const places = (Object.keys(m.spots) as PlaceId[]).filter((p) => m.spots[p].room === R);
      hit.addEventListener("click", () => this.o.onRoom?.({ name: R.name, places }));
      hit.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); this.o.onRoom?.({ name: R.name, places }); } });
      hit.setAttribute("role", "button"); hit.tabIndex = 0;
      const back = R.poly.reduce((a, b) => (b[1] < a[1] ? b : a)), high = back[1] - WALL < 150;
      this.roomViews.push({ R, glow, clips: {}, clip: null, hit, after: still, plate: this.plate(R.name, [back[0], high ? Math.max(6, back[1] - WALL - 65) : back[1] - WALL], high ? "top" : "") });
    });
    for (const place of Object.keys(m.spots) as PlaceId[]) {
      const spot = m.spots[place], mach = spot.machine, R = spot.room;
      if (!mach || !R) continue;
      const node = el("div", `mach${R.flip ? " flip" : ""}`);
      node.setAttribute("aria-hidden", "true");
      css(node, { left: this.left(mach.at), top: this.top(mach.at), height: `${mach.tall * 100}%`, "z-index": String(R.z + 1 + Math.round(mach.at[1])) });
      const pics = { idle: new Pic(node, this.url(`m-${place}-idle.webp`)), run: new Pic(node, this.url(`m-${place}-run.webp`)), done: new Pic(node, this.url(`m-${place}-done.webp`)) };
      stage.append(node);
      const hit = this.hit("mach at");
      css(hit, { left: this.left(mach.at), top: this.top(mach.at), height: `${mach.tall * 100}%` });
      hit.addEventListener("click", () => this.o.onRoom?.({ name: R.name, places: [place] }));
      this.machViews.push({ place, pics, hit, mark: this.mark(spot.at, R.z + 1 + Math.round(spot.at[1])) });
    }
    const frame = el("img", "frame");
    frame.alt = ""; frame.setAttribute("aria-hidden", "true"); frame.src = this.url("frame.webp");
    stage.append(frame);
    ["x1", "x2", "x3", "pad"].forEach((k, i) => {
      const g = el("img", `glow fr${k === "pad" ? "" : " tw"}`);
      g.alt = ""; g.setAttribute("aria-hidden", "true"); g.src = this.url(`glow-${k}.webp`);
      css(g, { "--d": `${4.3 + i * 1.7}s`, "--w": `${-(i * 1.9)}s` });
      stage.append(g);
      if (k === "pad") this.padGlow = g;
    });
    this.padHit = this.hit("pad");
    this.shape(this.padHit, map.padPoly);
    this.padHit.setAttribute("role", "button"); this.padHit.tabIndex = 0;
    this.padHit.addEventListener("click", () => this.o.onRoom?.({ name: "Landing pad", places: ["pad"] }));
    const low = map.padPoly.reduce((a, b) => (b[1] > a[1] ? b : a));
    this.padPlate = this.plate(PLACE.pad.name, [Math.max(...map.padPoly.map((q) => q[0])), low[1] + 16], "low");
    // the junction: a patch of corridor around the unknown spot
    const u = m.spots.unknown.at;
    this.unkHit = this.hit("unk at");
    css(this.unkHit, { left: this.left(u), top: this.top([u[0], u[1] + 20]) });
    this.unkHit.addEventListener("click", () => this.o.onRoom?.({ name: "Junction", places: ["unknown"] }));
    // the shuttle
    const node = el("div", "ship"), shade = el("div", "shipshade"), fold = el("div", "fold");
    node.setAttribute("aria-hidden", "true"); node.hidden = true; shade.hidden = true; fold.hidden = true;
    css(node, { width: `${(236 / W) * 100}%` });
    const sp = this.o.post.ship;
    if (sp) { css(node, { "aspect-ratio": `${sp.w} / ${sp.h}` }); css(fold, { "background-size": `${sp.frames * 100}% 100%` }); }
    css(shade, { left: this.left(m.ship.home), top: this.top([m.ship.home[0], m.ship.home[1] + 26]) });
    this.ship = { node, shade, pics: { idle: new Pic(node, this.url("ship-idle.webp")), fly: new Pic(node, this.url("ship-fly.webp")) }, fold, frames: sp?.frames ?? 0, frame: -1, strip: sp ? this.url("ship-fold.webp") : null, warmed: false };
    node.append(fold);
    stage.append(shade, node);
    this.fx = svg("svg", "fx");
    this.fx.setAttribute("viewBox", `0 0 ${W} ${H}`); this.fx.setAttribute("aria-hidden", "true");
    stage.append(this.fx, hits);
    this.root.append(stage);
    if (typeof IntersectionObserver === "function") {
      const io = new IntersectionObserver((es) => { this.seen = es[es.length - 1].isIntersecting; this.sync(); }, { rootMargin: "60px" });
      io.observe(this.root);
      this.undo.push(() => io.disconnect());
    }
    const hidden = () => this.sync();
    document.addEventListener("visibilitychange", hidden);
    this.undo.push(() => document.removeEventListener("visibilitychange", hidden));
    this.update(this.deck);
  }

  private hit(cls: string): HTMLElement {
    const h = el("div", `hit ${cls}`);
    this.hits.append(h);
    return h;
  }

  private plate(name: string, at: Pt, how: "" | "top" | "low"): HTMLElement {
    const node = el("div", `sign${how && ` ${how}`}`), words = el("span", "sign-name");
    words.textContent = name.slice(0, 28);
    node.setAttribute("aria-hidden", "true");
    css(node, { left: this.left(at), top: this.top(at) });
    node.append(words); this.stage.append(node);
    return node;
  }

  private shape(h: HTMLElement, poly: Pt[]): void {
    const [W, H] = this.size, xs = poly.map((p) => p[0]), ys = poly.map((p) => p[1]);
    const x0 = Math.min(...xs), y0 = Math.min(...ys), w = Math.max(...xs) - x0 || 1, hh = Math.max(...ys) - y0 || 1;
    css(h, {
      left: `${(x0 / W) * 100}%`, top: `${(y0 / H) * 100}%`, width: `${(w / W) * 100}%`, height: `${(hh / H) * 100}%`,
      "clip-path": `polygon(${poly.map((p) => `${(((p[0] - x0) / w) * 100).toFixed(2)}% ${(((p[1] - y0) / hh) * 100).toFixed(2)}%`).join(", ")})`,
    });
  }

  /** An amber ring alone on the floor: something waits for you at this place and no ghost stands there for it. */
  private mark(at: Pt, z: number): HTMLElement {
    const ring = svg("svg", "ring ask"), track = svg("ellipse", "track"), fill = svg("ellipse", "fill"), node = el("div", "mark");
    ring.setAttribute("viewBox", "-36 -18 72 36");
    for (const e of [track, fill]) { e.setAttribute("rx", "32"); e.setAttribute("ry", "16"); ring.append(e); }
    css(ring, { height: `${(36 / (0.05 * this.size[1])) * 100}%` });
    css(node, { left: this.left(at), top: this.top(at), "z-index": String(z) });
    node.setAttribute("aria-hidden", "true"); node.hidden = true;
    node.append(ring);
    this.stage.append(node);
    return node;
  }

  /** A ghost on the deck: its body, the ring under it, its portrait over its head and its name (shown when pointed at). */
  private figView(f: Figure): FigView {
    let v = this.figViews.get(f.ghost);
    if (v) return v;
    // VECTOR, the lead, is a hologram: its body is drawn as one (station.css)
    const H = this.size[1], node = el("div", `act${f.ghost === "vector" ? " vholo" : ""}`), ring = svg("svg", "ring"), track = svg("ellipse", "track"), fill = svg("ellipse", "fill");
    node.setAttribute("aria-hidden", "true");
    ring.setAttribute("viewBox", "-36 -18 72 36"); ring.setAttribute("hidden", "");
    css(ring, { height: `${(36 / (f.body.tall * H)) * 100}%` });
    for (const e of [track, fill]) { e.setAttribute("rx", "32"); e.setAttribute("ry", "16"); ring.append(e); }
    node.append(ring);
    // the badge: the ghost's own portrait, a small hologram that travels over its head
    const badge = el("span", "badge"), name = this.name(f.ghost);
    const mark = this.o.marks?.[f.ghost];
    if (name && mark) { badge.classList.add("job"); badge.textContent = mark; }
    else if (name) { const im = el("img"); im.alt = ""; im.src = `${this.o.faces}${this.o.faceIds?.[f.ghost] ?? f.ghost}-128.webp`; badge.append(im); }
    else { badge.classList.add("plain"); badge.textContent = "◇"; }
    const tag = el("span", "tag");
    tag.textContent = name ?? "Builder";
    node.append(badge, tag);
    this.stage.append(node);
    const hit = this.hit("fig at");
    css(hit, { height: `${f.body.tall * 100 * 1.25}%` });
    const open = () => { if (f.work?.open) this.o.onOpen?.(f.work.open); };
    hit.addEventListener("click", open);
    hit.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
    const named = (on: boolean) => () => node.classList.toggle("named", on);
    hit.addEventListener("pointerenter", named(true)); hit.addEventListener("pointerleave", named(false));
    hit.addEventListener("focus", named(true)); hit.addEventListener("blur", named(false));
    v = { f, node, pics: {}, shown: null, ring, hit, spark: 0, crate: null, held: 0, tag };
    for (const k of ["to", "away", "idle"] as const) this.loop(v, k).warm();
    this.figViews.set(f.ghost, v);
    return v;
  }

  /** A ghost's loop: its own body's, or its shell's; a work loop it doesn't have falls back to its plain work loop, then to standing. */
  private loop(v: FigView, k: Loop): Pic {
    const f = v.f, own = f.art.startsWith("g-"), rel = own ? f.body.loops : this.shellRel(f.art);
    let key: Loop = k;
    if (!(key in rel) && key !== "to" && key !== "away") key = key !== "idle" && "work" in rel ? "work" : "idle";
    let pic = v.pics[key];
    if (!pic) {
      pic = v.pics[key] = new Pic(v.node, this.url(`${f.art}-${key}.webp`));
      css(pic.img, { height: `${(rel[key] ?? 1) * 100}%` });
    }
    return pic;
  }

  private shellRel(shell: string): Partial<Record<Loop, number>> {
    const out: Partial<Record<Loop, number>> = { to: 1, away: 1 };
    for (const [k, r] of Object.entries(this.o.post.crew)) if (k.startsWith(`${shell}-`)) out[k.slice(shell.length + 1) as Loop] = r;
    return out;
  }

  // ---------------------------------------------------------------- the host's calls

  update(deck: Deck): void {
    this.deck = deck;
    const m = this.model;
    m.set(deck, this.reduced);
    if (!this.running) m.news = [];
    for (const f of m.figures.values()) this.figView(f);
    this.root.classList.toggle("frozen", m.frozen);
    this.root.classList.toggle("unknown", !m.known);
    this.root.classList.toggle("reduced", this.reduced);
    if (this.still) { for (const a of this.lights) a.cancel(); this.lights = []; for (const v of this.roomViews) { for (const c of Object.values(v.clips)) { c.classList.remove("on"); c.pause(); } v.clip = null; } }
    else if (!this.lights.length) this.chase();
    this.paint(); this.draw(); this.sync();
  }

  setReduced(on: boolean): void { this.o.reduced = on; this.update(this.deck); }

  unmount(): void {
    this.dead = true;
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
    for (const a of this.lights) a.cancel();
    for (const v of this.roomViews) for (const c of Object.values(v.clips)) c.pause();
    for (const f of this.undo) f();
    this.undo = [];
    this.root.remove();
  }

  private chase(): void {
    this.model.map.lanes.forEach((ln, i) => {
      for (let k = 0; k < ln[2]; k++) {
        const d = el("div", "chase");
        d.setAttribute("aria-hidden", "true");
        this.stage.append(d);
        const a = d.animate(
          [{ left: this.left(ln[0]), top: this.top(ln[0]), opacity: 0 }, { opacity: 1, offset: 0.08 }, { opacity: 1, offset: 0.92 }, { left: this.left(ln[1]), top: this.top(ln[1]), opacity: 0 }],
          { duration: ln[2] * 3000, iterations: Infinity, delay: -(k * 3000 + i * 700) });
        a.addEventListener("cancel", () => d.remove());
        this.lights.push(a);
      }
    });
  }

  private sync(): void {
    const on = this.running;
    this.root.classList.toggle("idle", !on && !this.still);
    if (on && !this.raf) {
      for (const a of this.lights) a.play();
      for (const v of this.roomViews) { const c = v.clip && v.clips[v.clip]; if (c) play(c); }
      this.last = performance.now();
      this.raf = requestAnimationFrame(this.tick);
    } else if (!on && this.raf) {
      cancelAnimationFrame(this.raf); this.raf = 0;
      for (const a of this.lights) a.pause();
      for (const v of this.roomViews) for (const c of Object.values(v.clips)) c.pause();
    }
  }

  private tick = (now: number): void => {
    this.raf = 0;
    if (!this.running) return;
    const m = this.model, dt = Math.min(0.25, Math.max(0, (now - this.last) / 1000));
    this.last = now;
    m.step(dt);
    for (const n of m.news.splice(0)) this.burst(n);
    for (const v of this.figViews.values()) if (v.f.state === "at" && v.f.work?.rule.look === "run") this.effect(v, dt);
    this.draw();
    if (now - this.painted > 200) this.paint();
    this.raf = requestAnimationFrame(this.tick);
  };

  // ---------------------------------------------------------------- drawing: every frame

  private draw(): void {
    const m = this.model, map = m.map, still = this.still;
    for (const v of this.figViews.values()) {
      const f = v.f, at = { left: this.left(f.pos), top: this.top(f.pos) }, shown = m.known && f.shown;
      v.node.hidden = !shown; v.hit.hidden = !shown;
      if (!shown) continue;
      css(v.node, { ...at, height: `${f.body.tall * 100}%`, "z-index": String(band(map, m.rooms, f.pos) + 1 + Math.round(f.pos[1])) });
      // the nearer ghost is the one the pointer reaches where two stand close
      css(v.hit, { ...at, "z-index": String(10 + Math.round(f.pos[1])) });
      const want = this.loop(v, f.look);
      if (v.shown !== f.look) { for (const p of Object.values(v.pics)) if (p !== want) p.show(false, still); v.shown = f.look; }
      want.show(true, still);
      v.node.classList.toggle("flip", f.flip);
      this.carry(v);
      const look = f.state === "at" && f.work ? f.work.rule.look : null;
      if (look) v.ring.removeAttribute("hidden"); else v.ring.setAttribute("hidden", "");
      for (const k of ["run", "stand", "ask", "stuck", "unknown"]) v.ring.classList.toggle(k, look === k);
      v.ring.classList.toggle("turn", look === "run");
    }
    const s = m.ship, away = s.state === "away", S = this.ship;
    S.node.hidden = away; S.shade.hidden = away;
    if (!away) {
      if (!S.warmed) { S.warmed = true; S.pics.idle.warm(); S.pics.fly.warm(); if (S.strip) { const strip = new Image(); strip.src = S.strip; css(S.fold, { "background-image": `url("${S.strip}")` }); } }
      const look = s.look === "fold" && !S.strip ? "fly" : s.look;
      S.pics.idle.show(look === "idle", still); S.pics.fly.show(look === "fly", still);
      S.fold.hidden = look !== "fold";
      if (look === "fold") {
        const fr = Math.round(s.folded * (S.frames - 1));
        if (fr !== S.frame) { S.frame = fr; css(S.fold, { "background-position-x": `${(fr / (S.frames - 1)) * 100}%` }); }
      }
      css(S.node, { left: this.left(s.at), top: this.top(s.at), "z-index": String(s.far > 0.02 ? 39000 : CORRIDOR_Z - 10 + Math.round(s.home[1])) });
      css(S.shade, { opacity: String(Math.max(0, 1 - s.far * 2.2)) });
    }
    this.padGlow.classList.toggle("busy", s.state === "in" || s.state === "out");
  }

  /** A crate in a ghost's arms on a hand-off, held to the side it walks toward. */
  private carry(v: FigView): void {
    const side = v.f.carry;
    if (!side && !v.crate) return;
    if (!v.crate) {
      v.crate = el("img", "carry");
      v.crate.alt = ""; v.crate.src = this.url("crate.webp");
      v.node.append(v.crate);
    }
    v.crate.hidden = !side;
    const dx = side * 0.2 * v.node.offsetHeight;
    if (side && dx !== v.held) { v.held = dx; css(v.crate, { transform: `translateX(calc(-50% + ${dx.toFixed(1)}px))` }); }
  }

  // ---------------------------------------------------------------- painting: on new data, and five times a second

  private paint(): void {
    const m = this.model, still = this.still;
    this.painted = performance.now();
    for (const v of this.roomViews) {
      const look = m.roomLook(v.R), here = m.inRoom(v.R);
      if (!still) this.clip(v, look);
      v.glow.classList.toggle("busy", look === "work");
      v.glow.classList.toggle("flash", m.flash(v.R, "ok"));
      v.glow.classList.toggle("stuck", m.stuck(v.R));
      v.hit.classList.toggle("failed", m.flash(v.R, "fail"));
      v.hit.classList.toggle("stuck", m.stuck(v.R));
      v.plate.classList.toggle("run", look === "work" && !m.stuck(v.R));
      v.plate.classList.toggle("ask", m.asks(v.R) && !m.stuck(v.R));
      v.plate.classList.toggle("stuck", m.stuck(v.R));
      this.say(v.hit, this.roomWords(v.R, here));
    }
    for (const v of this.machViews) {
      const want = m.machineLook(v.place);
      if (want !== "idle") v.pics.done.warm();
      for (const k of ["idle", "run", "done"] as const) v.pics[k].show(k === want, still);
      v.mark.hidden = !m.alone(v.place).some((w) => w.rule.look === "ask");
      this.say(v.hit, this.placeWords(v.place));
    }
    this.padGlow.classList.toggle("flash", m.flash(null, "ok"));
    this.padPlate.classList.toggle("run", m.at("pad").length > 0);
    this.say(this.padHit, this.placeWords("pad"));
    this.say(this.unkHit, this.placeWords("unknown"));
    for (const v of this.figViews.values()) {
      const f = v.f, name = this.name(f.ghost) ?? "Builder", w = f.work;
      const text = !m.known ? "The store hasn't been read, so nobody is shown at work."
        : w ? `${name}: ${m.where(f)}. ${quote(w)} ${w.rule.says}${w.open ? " Press to open it." : ""}`
          : `${name}: ${m.where(f)}.`;
      if (v.hit.title !== text) { v.hit.title = text; v.hit.setAttribute("aria-label", text); }
      if (w?.open) { v.hit.setAttribute("role", "button"); v.hit.tabIndex = 0; } else { v.hit.setAttribute("role", "img"); v.hit.removeAttribute("tabindex"); }
    }
  }

  private say(h: HTMLElement, text: string): void {
    if (h.title !== text) { h.title = text; h.setAttribute("aria-label", text); }
    if (!h.hasAttribute("role")) h.setAttribute("role", "img");
  }

  private placeWords(p: PlaceId): string {
    const m = this.model, here = m.at(p), name = PLACE[p].name;
    if (!m.known) return `The ${name}. The store hasn't been read.`;
    if (!here.length) return `The ${name}. Nothing is going on here now. Press for what runs here.`;
    return `The ${name}: ${here.map(quote).join(" ")} Press for the list.`;
  }

  private roomWords(R: Room, here: Work[]): string {
    const m = this.model, places = (Object.keys(m.spots) as PlaceId[]).filter((p) => m.spots[p].room === R).map((p) => `the ${PLACE[p].name}`);
    const what = places.length ? `, with ${places.join(" and ")}` : R.type === "a" ? `: ${RULES.rest}` : "";
    if (!m.known) return `The ${R.name.toLowerCase()}${what}. The store hasn't been read.`;
    return `The ${R.name.toLowerCase()}${what}. ${here.length ? `${here.length} going on here.` : "Nothing is going on here now."} Press for the list.`;
  }

  private clip(v: RoomView, look: Clip): void {
    const want = v.R.T.clips.includes(look) ? look : v.R.T.clips.includes("idle") ? "idle" : null;
    if (want === v.clip) return;
    const now = v.clip && v.clips[v.clip];
    if (now) { now.classList.remove("on"); now.pause(); }
    v.clip = want;
    if (!want) return;
    let next = v.clips[want];
    if (!next) {
      const R = v.R, [W, H] = this.size, c = (next = v.clips[want] = el("video", `pod${R.flip ? " flip" : ""}`));
      c.muted = true; c.defaultMuted = true; c.playsInline = true; c.loop = want !== "done"; c.preload = "auto"; c.disablePictureInPicture = true;
      c.setAttribute("aria-hidden", "true");
      css(c, { left: `${(R.rect[0] / W) * 100}%`, top: `${(R.rect[1] / H) * 100}%`, width: `${(R.rect[2] / W) * 100}%`, height: `${(R.rect[3] / H) * 100}%`, "z-index": String(R.z), "--m": `url("${this.url(`pod-${R.type}.webp`)}")` });
      c.addEventListener("error", () => c.classList.add("dead"));
      c.src = this.url(`pod-${R.type}-${want}.mp4`);
      v.after.after(c);
    }
    try { next.currentTime = 0; } catch { /* not loaded yet */ }
    next.classList.add("on");
    if (this.running) play(next);
  }

  private burst(n: News): void {
    if (this.still) return;
    const size = n.what === "ship" ? 2.2 : 1;
    for (let i = 0; i < 2; i++) {
      const e = svg("ellipse", n.what === "ok" ? "" : n.what === "ship" ? "land" : n.what);
      e.setAttribute("cx", String(n.at[0])); e.setAttribute("cy", String(n.at[1] - 2)); e.setAttribute("rx", String(32 * size)); e.setAttribute("ry", String(16 * size));
      this.fx.append(e);
      const a = e.animate([{ transform: "scale(1)", opacity: 1 }, { transform: "scale(3.4)", opacity: 0 }], { duration: 900, delay: i * 220, easing: "ease-out", fill: "both" });
      a.finished.then(() => e.remove(), () => e.remove());
    }
  }

  private effect(v: FigView, dt: number): void {
    const f = v.f, w = f.work, act = w?.rule.act ?? "idle", every = EVERY[act];
    if (!w || !every || w.rule.place === "pad") return;
    v.spark += dt;
    if (v.spark < every || this.sparks > 40) return;
    v.spark = 0;
    const side = w.rule.place ? this.model.spots[w.rule.place].face : 1, u = v.node.offsetHeight, r = Math.random, kind = act === "work" ? "type" : act, e = el("div", `p p-${kind}`);
    const at = (ax: number, ay: number) => css(e, { left: `calc(${this.left(f.pos)} + ${(side * ax * u).toFixed(1)}px)`, top: `calc(${this.top(f.pos)} - ${(ay * u).toFixed(1)}px)` });
    const T = (x: number, y: number, more = "") => `translate(${(x * u).toFixed(1)}px, ${(y * u).toFixed(1)}px) ${more}`;
    let fr: Keyframe[], ms = 700, ease = "ease-out";
    if (kind === "weld") { at(0.3, 0.55); fr = [{ transform: T(0, 0), opacity: 1 }, { transform: T(side * (0.1 + r() * 0.3), -(0.08 + r() * 0.34), "scale(.3)"), opacity: 0 }]; ms = 420 + r() * 380; }
    else if (kind === "crank") { at(0.34, 0.6); const an = r() * 6.283; fr = [{ transform: T(0, 0), opacity: 1 }, { transform: T(Math.cos(an) * 0.5, Math.sin(an) * 0.34, "scale(.4)"), opacity: 0 }]; ms = 520; }
    else if (kind === "holo") { at(0.15 + r() * 0.5, 0.7 + r() * 0.5); const sk = `skewY(${side * -26}deg)`; fr = [{ transform: T(0, 0.1, sk), opacity: 0 }, { transform: T(0, 0, sk), opacity: 1, offset: 0.25 }, { transform: T((r() - 0.5) * 0.4, -0.22, sk), opacity: 0 }]; ms = 1300; }
    else if (kind === "type") { at(0.28 + r() * 0.28, 0.82); fr = [{ transform: T(0, 0), opacity: 1 }, { transform: T(0, -0.45), opacity: 0 }]; ms = 900; }
    else if (kind === "scan") { at(0.42, 1.2); const sk = `translateX(-50%) skewY(${side * -26}deg)`; fr = [{ transform: T(0, 0, sk), opacity: 0.9 }, { transform: T(0, 1.0, sk), opacity: 0.9 }, { transform: T(0, 0, sk), opacity: 0.2 }]; ms = 1100; ease = "ease-in-out"; }
    else { at(0.3, 0.5); fr = [{ transform: T(0, 0), opacity: 1 }, { transform: T(side * 0.3, -0.3), opacity: 1, offset: 0.45 }, { transform: T(side * 0.62, 0.12), opacity: 0 }]; ms = 780; ease = "linear"; }
    e.setAttribute("aria-hidden", "true");
    this.stage.append(e);
    this.sparks++;
    const gone = () => { e.remove(); this.sparks--; };
    e.animate(fr, { duration: ms, easing: ease }).finished.then(gone, gone);
  }
}

const quote = (w: Work) => `“${w.title || "untitled"}”${w.short ? ` (${w.short})` : ""}.`;
export { DONE };

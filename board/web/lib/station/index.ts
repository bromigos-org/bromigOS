// THE STATION: every company's ghosts at their work, one deck per company, drawn from the session
// store's answer (GET /api/overview) by one table (phases.ts). The host (components/Station.tsx)
// loads the art once, mounts a DeckView per company and hands each its deck as the answer changes.
import { sanePack } from "../post/sane";
import type { PostPack } from "../post/types";
import type { Act } from "./phases";
import type { Body, StationPack } from "./types";

export { DeckView } from "./deck";
export { fromOverview, routeOf } from "./from-overview";
export { buildReplay, type Replay } from "./replay";
export { DONE, NEEDS, PHASES, PLACE, RULES, needRule, phaseRule } from "./phases";
export type * from "./types";

type Rec = Record<string, unknown>;
const rec = (v: unknown): Rec | null => (v && typeof v === "object" && !Array.isArray(v) ? (v as Rec) : null);
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const LOOPS: readonly string[] = ["to", "away", "idle", "work", "weld", "scan", "holo", "lift", "pack", "crank"] satisfies readonly ("to" | "away" | Act)[];
const side = (v: unknown): 1 | -1 => (v === -1 ? -1 : 1);

/** station.json, made to fit before anything is placed from it: a body's id is the roster's shape, a loop one the page has, a size a sane one. */
export function saneStation(input: unknown): StationPack {
  const d = rec(input) ?? {}, bodies: Record<string, Body> = {};
  for (const [id, v] of Object.entries(rec(d.bodies) ?? {})) {
    const b = rec(v), tall = b && num(b.tall), s = b && rec(b.side);
    if (!/^[a-z][a-z0-9_]{0,40}$/.test(id) || !b || tall === null || tall <= 0 || tall > 0.2) continue;
    const loops: Body["loops"] = {};
    for (const [k, r] of Object.entries(rec(b.loops) ?? {})) { const x = num(r); if (LOOPS.includes(k) && x !== null && x > 0.5 && x < 2) loops[k as keyof Body["loops"]] = x; }
    if (!loops.to || !loops.away || !loops.idle) continue;           // a body that can't walk and stand isn't one
    bodies[id] = { loops, tall, side: { to: side(s?.to), away: side(s?.away), work: side(s?.work) } };
  }
  const bt = num(rec(d.booth)?.tall);
  return { bodies, booth: bt !== null && bt > 0 && bt < 1 ? { tall: bt } : null };
}

/** The station's drawing and its ghosts' bodies, from the art folder. Throws when the drawing isn't one. */
export async function loadArt(base: string): Promise<{ post: PostPack; pack: StationPack }> {
  const get = async (name: string) => { const r = await fetch(base + name, { credentials: "same-origin" }); if (!r.ok) throw new Error(`${name} didn't arrive (${r.status}).`); return r.json(); };
  const [p, s] = await Promise.all([get("post.json"), get("station.json").catch(() => ({}))]);
  const post = sanePack(p);
  if (!post) throw new Error("The station's drawing isn't one the page can draw.");
  return { post, pack: saneStation(s) };
}

export const version = "station/1";

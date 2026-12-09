// The cast on the board (lib/ghost-roster.gen.json, made by scripts/art.mjs from desktop/art/ghosts/cast.json):
// every ghost is its job plus a short name, shown "Builder · Max" and called by its job (@builder). An old
// lore callsign a record still carries is the new ghost of its old role (`legacy`). A ghost the record
// failed to name is the ghost its session's kind implies (`kinds`), never "a ghost".
import roster from "@/lib/ghost-roster.gen.json";
import { newGhostId } from "@/lib/legacy";

export type CastGhost = { id: string; callsign: string; job: string; name: string; handle: string; icon: string; role: string; portrait: boolean };

const CAST = roster.ghosts as CastGhost[];
const BY_ID: Record<string, CastGhost> = Object.fromEntries(CAST.map((g) => [g.id, g]));
const BY_NAME: Record<string, CastGhost> = Object.fromEntries(CAST.map((g) => [g.callsign, g]));
const LEGACY = (roster as { legacy?: Record<string, string> }).legacy ?? {};
const KINDS = (roster as { kinds?: Record<string, string> }).kinds ?? {};

/** The cast ghost an id, an old lore callsign ("redline", "REDLINE") or a shown name ("Builder · Max") stands for. */
export function castGhost(v: string | null | undefined): CastGhost | undefined {
  if (!v) return undefined;
  if (BY_ID[v]) return BY_ID[v];
  if (BY_NAME[v]) return BY_NAME[v];
  // an old id or callsign as old records carry it ("fandroid", "FANDROID", "Governor Voss"): lib/legacy.ts
  const old = v.trim().toLowerCase().replace(/[\s-]+/g, "_");
  const id = newGhostId(v) ?? LEGACY[old];
  return id ? BY_ID[id] : undefined;
}

/** The ghost a session of this kind wears when its record names none (a fleet task's Builder). */
export const kindGhost = (kind: string | null | undefined): CastGhost | undefined => (kind ? BY_ID[KINDS[kind]] : undefined);

/** The shown name ("Builder · Max"), else the ghost the kind implies, else the job word; never "a ghost". */
export function ghostName(v: string | null | undefined, kind: string | null | undefined = "fleet_task"): string {
  return castGhost(v)?.callsign ?? kindGhost(kind)?.callsign ?? kindGhost("fleet_task")?.callsign ?? "Builder";
}

/** A portrait-less ghost's mark: its job's initials ("B", "CD"). */
export const monogram = (g: CastGhost): string => g.job.split(/\s+/).slice(0, 2).map((w) => w[0] ?? "").join("").toUpperCase();

/** How a ghost is called ("@builder"), shown beside its name; "" for no ghost of the cast. */
export const roleOf = (v: string | null | undefined): string => castGhost(v)?.handle ?? "";

export const CAST_GHOSTS = CAST;

// Before `next build`: STATIC's crew for Lamplight (lib/lamplight-assets.ts), from the repository's
// own mascot art, into public/lamplight/ (not committed: one copy of each painting, in mascot/).
//
//   crew/NAME.webp   the cut-outs that ship (mascot/crew/), copied as they are
//   still/NAME.webp  a shell's portrait: the first frame of its loop in the guide (mascot/static/),
//                    lifted out of the animated WebP as the picture it already is
//
// Nothing is decoded or encoded, so the build needs no image library and two builds are the same
// files. The mascot folder is two levels up in the repository; a build elsewhere (the package's)
// names it in BOARD_MASCOT.
import { copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const mascot = process.env.BOARD_MASCOT || new URL("../../../mascot/", import.meta.url).pathname;
const out = new URL("../public/lamplight/", import.meta.url).pathname;

const CREW = ["owl", "owl-scan", "lineman", "lineman-stand", "noir"];
// The cast (desktop/art/ghosts/cast.json, the agents repository's ghosts/cast.json): every ghost is its
// job plus a short name, "Builder · Max". Its portrait, ghosts/faces/<id>-128.webp, goes into
// public/ghosts/ when it exists (a ghost with none shows its job's mark), and the cast into
// lib/ghost-roster.gen.json, which the room imports. A build elsewhere names the folder in BOARD_GHOSTS.
const ghosts = process.env.BOARD_GHOSTS || new URL("../../../desktop/art/ghosts/", import.meta.url).pathname;
const faces = new URL("../public/ghosts/", import.meta.url).pathname;
const rosterOut = new URL("../lib/ghost-roster.gen.json", import.meta.url).pathname;
/** Each shell's loop in the guide: OWL searching, LINEMAN at a junction box, NOIR hosting. */
const STILLS = { owl: "antenna-168.webp", lineman: "whack-168.webp", noir: "host-168.webp" };

function fail(words) {
  console.error(`art: ${words}\n     STATIC's art is the repository's mascot/ folder; BOARD_MASCOT names it when the page is built elsewhere.`);
  process.exit(1);
}

/**
 * The first frame of an animated WebP, as a still WebP. The container is RIFF: after "WEBP" come
 * chunks (a four-letter name, a length, the bytes, padded to an even length). Each frame is an
 * ANMF chunk: sixteen bytes of placing and timing, then the frame's own picture chunks. A frame
 * that fills the canvas and is one plain "VP8 " picture is already a whole WebP file once it has
 * a RIFF header of its own.
 */
function firstFrame(file) {
  const b = readFileSync(file);
  if (b.toString("latin1", 0, 4) !== "RIFF" || b.toString("latin1", 8, 12) !== "WEBP") fail(`${file} isn't a WebP file.`);
  let canvas = null;
  for (let o = 12; o + 8 <= b.length; ) {
    const name = b.toString("latin1", o, o + 4), size = b.readUInt32LE(o + 4), at = o + 8;
    if (name === "VP8X") canvas = [b.readUIntLE(at + 4, 3) + 1, b.readUIntLE(at + 7, 3) + 1];
    if (name === "ANMF") {
      const x = b.readUIntLE(at, 3), y = b.readUIntLE(at + 3, 3), w = b.readUIntLE(at + 6, 3) + 1, h = b.readUIntLE(at + 9, 3) + 1;
      const pic = b.toString("latin1", at + 16, at + 20), len = b.readUInt32LE(at + 20);
      if (x || y || !canvas || w !== canvas[0] || h !== canvas[1] || pic !== "VP8 " || 24 + len + (len & 1) > size + (size & 1))
        fail(`${file}'s first frame isn't one plain picture the size of the loop, so it can't be lifted out as it is.`);
      const chunk = b.subarray(at + 16, at + 24 + len + (len & 1));
      const head = Buffer.alloc(12);
      head.write("RIFF", 0, "latin1");
      head.writeUInt32LE(4 + chunk.length, 4);
      head.write("WEBP", 8, "latin1");
      return Buffer.concat([head, chunk]);
    }
    o = at + size + (size & 1);
  }
  fail(`${file} has no frames.`);
}

rmSync(out, { recursive: true, force: true });
mkdirSync(join(out, "crew"), { recursive: true });
mkdirSync(join(out, "still"), { recursive: true });
for (const name of CREW) {
  const from = join(mascot, "crew", `${name}.webp`);
  if (!existsSync(from)) fail(`${from} is missing.`);
  copyFileSync(from, join(out, "crew", `${name}.webp`));
}
for (const [shell, loop] of Object.entries(STILLS)) {
  const from = join(mascot, "static", loop);
  if (!existsSync(from)) fail(`${from} is missing.`);
  writeFileSync(join(out, "still", `${shell}.webp`), firstFrame(from));
}
console.log(`art: ${CREW.length} cut-outs and ${Object.keys(STILLS).length} portraits in public/lamplight/`);

const castFile = join(ghosts, "cast.json");
if (!existsSync(castFile)) fail(`${castFile} is missing (the ghosts' cast lives in desktop/art/ghosts; BOARD_GHOSTS names it).`);
const cast = JSON.parse(readFileSync(castFile, "utf8"));
rmSync(faces, { recursive: true, force: true });
mkdirSync(faces, { recursive: true });
const ids = [];
const ID = /^[a-z][a-z0-9_]{0,40}$/;
for (const g of cast.ghosts ?? []) {
  if (!ID.test(g.id ?? "")) continue;
  const from = join(ghosts, "faces", `${g.id}-128.webp`);
  const portrait = existsSync(from);
  if (portrait) copyFileSync(from, join(faces, `${g.id}-128.webp`));
  ids.push({ id: g.id, callsign: String(g.display ?? `${g.job} · ${g.name}`), job: String(g.job ?? ""), name: String(g.name ?? ""),
             handle: String(g.handle ?? ""), icon: String(g.icon ?? ""), role: String((g.roles ?? [])[0] ?? ""), portrait });
}
const pick = (o) => Object.fromEntries(Object.entries(o ?? {}).filter(([k, v]) => ID.test(k) && ids.some((g) => g.id === v)));
writeFileSync(rosterOut, JSON.stringify({ ghosts: ids, legacy: pick(cast.legacy), kinds: pick(cast.kinds) }, null, 1) + "\n");
console.log(`art: the cast of ${ids.length} ghosts in lib/ghost-roster.gen.json, ${ids.filter((g) => g.portrait).length} with a portrait in public/ghosts/`);

// The old roster as old posts still name it (desktop/art/ghosts/legacy-callsigns.json, frozen): each old id
// and callsign -> the new ghost, for lib/legacy.ts, which shows "@FANDROID" as "@Builder · Max". A plain
// TypeScript module, not JSON, so the page's readers (lib/api/read.ts) load it anywhere.
const legacyOut = new URL("../lib/legacy.gen.ts", import.meta.url).pathname;
const callsignFile = join(ghosts, "legacy-callsigns.json");
const oldIds = pick(cast.legacy);
const shown = Object.fromEntries(ids.map((g) => [g.id, g.callsign]));
const callsigns = existsSync(callsignFile) ? JSON.parse(readFileSync(callsignFile, "utf8")).callsigns ?? {} : {};
const oldNames = Object.fromEntries(Object.entries(callsigns).filter(([k, v]) => typeof k === "string" && k.length <= 40 && oldIds[v])
  .map(([k, v]) => [k, oldIds[v]]));
writeFileSync(legacyOut, `// Written by scripts/art.mjs from desktop/art/ghosts (cast.json and legacy-callsigns.json). Not by hand.
export const LEGACY_IDS: Record<string, string> = ${JSON.stringify(oldIds)};
export const LEGACY_CALLSIGNS: Record<string, string> = ${JSON.stringify(oldNames)};
export const CAST_NAMES: Record<string, string> = ${JSON.stringify(shown)};
`);
console.log(`art: ${Object.keys(oldNames).length} old callsigns and ${Object.keys(oldIds).length} old ids in lib/legacy.gen.ts`);

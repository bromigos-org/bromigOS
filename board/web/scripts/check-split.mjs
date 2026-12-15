// The room's proof shelf (components/ProofShelf.tsx) and a ticket's page (views/Session.tsx) render
// apart: neither reaches the room (views/Room.tsx) or the other through its imports, followed
// through every relative and "@/" import. Run from anywhere: node board/web/scripts/check-split.mjs
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const SHELF = join(root, "components/ProofShelf.tsx");
const PAGE = join(root, "views/Session.tsx");
const ROOM = join(root, "views/Room.tsx");

function file(spec, from) {
  const base = spec.startsWith("@/") ? join(root, spec.slice(2)) : spec.startsWith(".") ? resolve(dirname(from), spec) : null;
  if (!base) return null; // a package: not the board's own code
  for (const f of [base, `${base}.tsx`, `${base}.ts`, join(base, "index.tsx"), join(base, "index.ts")])
    if (existsSync(f) && /\.(tsx?|mjs|js)$/.test(f)) return f;
  return null; // JSON, CSS or a generated file: no imports of its own to follow
}

/** Every board file `start` reaches through its imports (type-only imports too: they still couple). */
function reach(start) {
  const seen = new Set([start]);
  const todo = [start];
  while (todo.length) {
    const f = todo.pop();
    const text = readFileSync(f, "utf8");
    for (const m of text.matchAll(/(?:^|\n)\s*(?:import|export)\b[^;]*?from\s+["']([^"']+)["']/g)) {
      const next = file(m[1], f);
      if (next && !seen.has(next)) {
        seen.add(next);
        todo.push(next);
      }
    }
  }
  return seen;
}

const bad = [];
const shelf = reach(SHELF);
const page = reach(PAGE);
for (const [name, set, banned] of [["the proof shelf", shelf, [ROOM, PAGE]], ["the ticket's page", page, [ROOM, SHELF]]])
  for (const b of banned) if (set.has(b)) bad.push(`${name} imports ${relative(root, b)}`);
if (bad.length) {
  console.error(`not split: ${bad.join("; ")}`);
  process.exit(1);
}
console.log("ok: the proof shelf and the ticket's page render apart");

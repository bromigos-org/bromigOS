// The room's proof shelf (components/ProofShelf.tsx) and a ticket's page (views/Session.tsx) render
// apart: neither reaches the room (views/Room.tsx) or the other through its imports, followed
// through every relative and "@/" import. Run from anywhere: node board/web/scripts/check-split.mjs
// Its own tests: node --test board/web/scripts/check-split.test.mjs
// It needs nothing installed: no TypeScript, no packages, so it runs on a fresh checkout.
import { readFileSync, statSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const CODE = /\.(tsx?|mts|cts|jsx?|mjs|cjs)$/;
// What a bundler tries for a path without its extension, in the order tsconfig's "bundler" does
const EXTS = [".tsx", ".ts", ".mts", ".cts", ".jsx", ".js", ".mjs", ".cjs"];

function isFile(f) {
  try {
    return statSync(f).isFile();
  } catch {
    return false;
  }
}

/** The board file `spec` names from `from`: { file } for code to follow, { skip } for a package or
 *  a data file (JSON, CSS, a picture: no imports of its own), { missing } for code it cannot find. */
export function resolveSpec(spec, from, root) {
  const base = spec.startsWith("@/") ? join(root, spec.slice(2)) : spec.startsWith(".") ? resolve(dirname(from), spec) : null;
  if (!base) return { skip: true }; // a package: not the board's own code
  const tries = [base, ...EXTS.map((e) => base + e), ...EXTS.map((e) => join(base, `index${e}`))];
  // "./x.js" names x.ts too, the way TypeScript writes an ES module's import
  const js = base.match(/^(.*)\.(m|c)?jsx?$/);
  if (js) tries.push(...[".tsx", ".ts", `.${js[2] ?? ""}ts`].map((e) => js[1] + e));
  for (const f of tries) if (isFile(f) && CODE.test(f)) return { file: f };
  // A data file, there or written by the build (lib/ghost-roster.gen.json, by scripts/art.mjs)
  if (/\.[a-z0-9]+$/i.test(base) && !CODE.test(base)) return { skip: true };
  return { missing: true };
}

// ---- the scanner: reads the source the way the language does, so comments, strings and
// template literals are what they are, and an import is found by its tokens, whatever sits around them.

const WORD = /[A-Za-z0-9_$\u0080-￿]/;
// After these words an expression starts, so a "/" opens a regular expression, never a division
const BEFORE_EXPR = new Set(["return", "typeof", "instanceof", "in", "of", "new", "delete", "void", "throw", "case", "do", "else", "yield", "await"]);

/** The source's tokens: { t: "id" | "str" | "tpl" | "p", v }. "str" is a quoted string or a template
 *  literal without ${}; "tpl" a template with ${} (its value is not known). Comments are dropped. */
export function tokens(text) {
  const out = [];
  const braces = []; // for each open ${, the depth of "{" inside it
  let i = 0;
  const n = text.length;
  const regexOk = () => {
    const last = out[out.length - 1];
    if (!last) return true;
    if (last.t === "id") return BEFORE_EXPR.has(last.v);
    if (last.t === "p") return !/^[)\]}]$/.test(last.v);
    return false;
  };
  // Scans a template's text from i (just past ` or }) to its end or its next ${
  const template = () => {
    let raw = "";
    while (i < n) {
      const c = text[i];
      if (c === "\\") {
        raw += text[i + 1] ?? "";
        i += 2;
      } else if (c === "`") {
        i++;
        return { raw, open: false };
      } else if (c === "$" && text[i + 1] === "{") {
        i += 2;
        braces.push(0);
        return { raw, open: true };
      } else {
        raw += c;
        i++;
      }
    }
    return { raw, open: false };
  };
  while (i < n) {
    const c = text[i];
    if (/\s/.test(c)) {
      i++;
    } else if (c === "/" && text[i + 1] === "/") {
      while (i < n && text[i] !== "\n") i++;
    } else if (c === "/" && text[i + 1] === "*") {
      const end = text.indexOf("*/", i + 2);
      i = end < 0 ? n : end + 2;
    } else if (c === '"' || c === "'") {
      let v = "";
      i++;
      while (i < n && text[i] !== c && text[i] !== "\n") {
        if (text[i] === "\\") i++;
        v += text[i] ?? "";
        i++;
      }
      i++;
      out.push({ t: "str", v });
    } else if (c === "`") {
      i++;
      const { raw, open } = template();
      out.push(open ? { t: "tpl", v: raw } : { t: "str", v: raw });
    } else if (c === "/" && regexOk()) {
      let cls = false;
      i++;
      while (i < n && text[i] !== "\n") {
        if (text[i] === "\\") i++;
        else if (text[i] === "[") cls = true;
        else if (text[i] === "]") cls = false;
        else if (text[i] === "/" && !cls) break;
        i++;
      }
      i++;
      while (i < n && WORD.test(text[i])) i++; // flags
      out.push({ t: "re", v: "" });
    } else if (WORD.test(c)) {
      let v = "";
      while (i < n && WORD.test(text[i])) v += text[i++];
      out.push({ t: "id", v });
    } else {
      i++;
      if (braces.length && c === "{") braces[braces.length - 1]++;
      else if (braces.length && c === "}") {
        if (braces[braces.length - 1] === 0) {
          braces.pop();
          template(); // the rest of the template, through its next ${ or its end
          continue;
        }
        braces[braces.length - 1]--;
      }
      out.push({ t: "p", v: c });
    }
  }
  return out;
}

/** What a source text imports: { specs: module names, loose: the dynamic imports and requires
 *  whose path is not a literal (they cannot be followed, so the check refuses them). */
export function scan(text) {
  const tk = tokens(text);
  const specs = [];
  const loose = [];
  for (let k = 0; k < tk.length; k++) {
    const a = tk[k];
    const prev = tk[k - 1];
    if (a.t !== "id" || (prev && prev.t === "p" && prev.v === ".")) continue; // obj.import, x.require
    const b = tk[k + 1];
    const c = tk[k + 2];
    if (a.v === "from" && b?.t === "str") specs.push(b.v); // import ... from "m", export ... from "m"
    else if (a.v === "import" && b?.t === "str") specs.push(b.v); // import "m"
    else if ((a.v === "import" || a.v === "require") && b?.t === "p" && b.v === "(") {
      // import("m"), import("m", { with: ... }), require("m"); comments between are already gone
      if (c?.t === "str") specs.push(c.v);
      else loose.push(`${a.v}(${c?.v ?? ""}...)`);
    }
  }
  return { specs, loose };
}

// A second reading that needs no tokens, only the words around a path: it finds each literal
// import even where the source fools the scanner (text inside JSX, say), so a miss there cannot
// let an import through. A commented-out import counts here too, which only makes the check stricter.
const GAP = String.raw`(?:\s|/\*[\s\S]*?\*/|//[^\n]*\n)*`;
const Q = String.raw`(["'\x60])([^"'\x60$\n]+)\1`;
const LOOSE = [
  new RegExp(String.raw`\bfrom${GAP}${Q}`, "g"),
  new RegExp(String.raw`\bimport${GAP}${Q}`, "g"),
  new RegExp(String.raw`\b(?:import|require)${GAP}\(${GAP}${Q}`, "g"),
];

/** Every module name a source text imports, by both readings. */
export function specifiers(text) {
  const { specs } = scan(text);
  for (const re of LOOSE) for (const m of text.matchAll(re)) specs.push(m[2]);
  return [...new Set(specs)];
}

/** Every board file `start` reaches through its imports (type-only imports too: they still
 *  couple), and what it could not follow. */
export function reach(start, root) {
  const seen = new Set([start]);
  const todo = [start];
  const unfollowed = [];
  while (todo.length) {
    const f = todo.pop();
    const text = readFileSync(f, "utf8");
    for (const l of scan(text).loose) unfollowed.push(`${relative(root, f)}: ${l}`);
    for (const spec of specifiers(text)) {
      const r = resolveSpec(spec, f, root);
      if (r.missing) unfollowed.push(`${relative(root, f)}: "${spec}" names no file`);
      else if (r.file && !seen.has(r.file)) {
        seen.add(r.file);
        todo.push(r.file);
      }
    }
  }
  return { seen, unfollowed };
}

/** The split's faults under `root`: each a sentence; none when the shelf and the page are apart. */
export function check(root) {
  const SHELF = join(root, "components/ProofShelf.tsx");
  const PAGE = join(root, "views/Session.tsx");
  const ROOM = join(root, "views/Room.tsx");
  const bad = [];
  for (const [name, start, banned] of [
    ["the proof shelf", SHELF, [ROOM, PAGE]],
    ["the ticket's page", PAGE, [ROOM, SHELF]],
  ]) {
    if (!isFile(start)) {
      bad.push(`${name} is not at ${relative(root, start)}`);
      continue;
    }
    const { seen, unfollowed } = reach(start, root);
    for (const b of banned) if (seen.has(b)) bad.push(`${name} imports ${relative(root, b)}`);
    for (const u of unfollowed) bad.push(`${name} reaches an import it cannot follow (${u})`);
  }
  return bad;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
  const bad = check(root);
  if (bad.length) {
    console.error(`not split: ${bad.join("; ")}`);
    process.exit(1);
  }
  console.log("ok: the proof shelf and the ticket's page render apart");
}

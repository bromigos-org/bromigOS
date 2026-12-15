// The room's proof shelf (components/ProofShelf.tsx) and a ticket's page (views/Session.tsx) render
// apart: neither reaches the room (views/Room.tsx) or the other through its imports, followed
// through every relative and "@/" import. Run from anywhere: node board/web/scripts/check-split.mjs
// Its own tests: node --test board/web/scripts/check-split.test.mjs
// Uses the TypeScript version installed by board-web CI.
import { readFileSync, statSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const CODE = /\.(tsx?|mts|cts|jsx?|mjs|cjs)$/;
// Source extensions to try on a board-local path that omits its extension.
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

/** Find module edges using the same JS, JSX and TypeScript syntax the board compiles. */
export function scan(text, filename = "source.tsx") {
  const source = ts.createSourceFile(filename, text, ts.ScriptTarget.Latest);
  const specs = new Set();
  const loose = source.parseDiagnostics.map(({ messageText }) =>
    ts.flattenDiagnosticMessageText(messageText, "\n"),
  );

  function add(node, kind) {
    if (node && ts.isStringLiteralLike(node)) specs.add(node.text);
    else loose.push(`${kind}(nonliteral)`);
  }

  function visit(node) {
    if (node.kind === ts.SyntaxKind.ImportDeclaration || node.kind === ts.SyntaxKind.ExportDeclaration) {
      if (node.moduleSpecifier) add(node.moduleSpecifier, "module specifier");
    } else if (ts.isExternalModuleReference(node)) {
      add(node.expression, "require");
    } else if (ts.isImportTypeNode(node) && ts.isLiteralTypeNode(node.argument)) {
      add(node.argument.literal, "import type");
    } else if (ts.isCallExpression(node)) {
      const callee = node.expression;
      if (callee.kind === ts.SyntaxKind.ImportKeyword) add(node.arguments[0], "import");
      else if (ts.isIdentifier(callee) && callee.text === "require") add(node.arguments[0], "require");
    }
    ts.forEachChild(node, visit);
  }

  visit(source);
  return { specs: [...specs], loose };
}

/** Every board file `start` reaches through its imports (type-only imports too: they still
 *  couple), and what it could not follow. */
export function reach(start, root) {
  const seen = new Set([start]);
  const todo = [start];
  const unfollowed = [];
  while (todo.length) {
    const f = todo.pop();
    const { specs, loose } = scan(readFileSync(f, "utf8"), f);
    for (const l of loose) unfollowed.push(`${relative(root, f)}: ${l}`);
    for (const spec of specs) {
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
  console.log("ok: the proof shelf and the ticket's page have independent imports");
}

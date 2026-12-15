// check-split's own tests: node --test board/web/scripts/check-split.test.mjs
// Each builds a throwaway board (the shelf, the page, the room) in a temporary folder and expects
// the check to refuse a forbidden import written in one form, or to pass a tree that is apart.
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import assert from "node:assert/strict";
import { check, resolveSpec, scan } from "./check-split.mjs";

/** A board with the shelf, the page and the room; `files` adds or replaces files in it. */
function board(files) {
  const root = mkdtempSync(join(tmpdir(), "check-split-"));
  const all = {
    "components/ProofShelf.tsx": 'import { Face } from "@/components/ShiftParts";\nexport const ProofShelf = () => null;\n',
    "views/Session.tsx": 'import { Face } from "../components/ShiftParts";\nexport const Session = () => null;\n',
    "views/Room.tsx": 'import { ProofShelf } from "@/components/ProofShelf";\nimport { Session } from "./Session";\n',
    "components/ShiftParts.tsx": "export const Face = () => null;\n",
    ...files,
  };
  for (const [name, text] of Object.entries(all)) {
    mkdirSync(dirname(join(root, name)), { recursive: true });
    writeFileSync(join(root, name), text);
  }
  return root;
}

function faults(files) {
  const root = board(files);
  try {
    return check(root);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

test("a board whose shelf and page are apart passes", () => {
  assert.deepEqual(faults({}), []);
});

test("the real board passes", () => {
  assert.deepEqual(check(fileURLToPath(new URL("../", import.meta.url))), []);
});

// Each form names the room from the shelf; every one must be refused.
const FORMS = {
  "a static import": 'import { Room } from "@/views/Room";',
  "an import across lines": 'import {\n  Room,\n} from "@/views/Room";',
  "a type-only import": 'import type { Room } from "../views/Room";',
  "a re-export": 'export * from "@/views/Room";',
  "a side-effect import": 'import "@/views/Room";',
  "a dynamic import": 'const R = lazy(() => import("@/views/Room"));',
  "a comment before the path": 'const R = lazy(() => import(/* webpackChunkName: "room" */ "@/views/Room"));',
  "a line comment before the path": 'const R = import(\n  // the room\n  "@/views/Room"\n);',
  "a second argument": 'const R = import("@/views/Room", { with: { type: "module" } });',
  "an escaped path after a comment": String.raw`const R = import(/* room */ "@/views/R\u006fom", {});`,
  "a trailing comma": 'const R = import(\n  "@/views/Room",\n);',
  "a template literal": "const R = await import(`@/views/Room`);",
  "a require": 'const R = require("../views/Room");',
  "a require with a comment": 'const R = require(/* the room */ "../views/Room");',
  "an import inside a template's ${}": "const s = `${await import(\"@/views/Room\")}`;",
  "a path with an extension": 'import { Room } from "@/views/Room.tsx";',
  "a .js path for a .tsx file": 'import { Room } from "@/views/Room.js";',
};
for (const [form, line] of Object.entries(FORMS))
  test(`the shelf reaching the room by ${form} is refused`, () => {
    // The room imports the page, so the page is reached too
    assert.deepEqual(faults({ "components/ProofShelf.tsx": `${line}\nexport const ProofShelf = () => null;\n` }), [
      "the proof shelf imports views/Room.tsx",
      "the proof shelf imports views/Session.tsx",
    ]);
  });

test("a hop through an extensionless JavaScript file is followed", () => {
  const got = faults({
    "components/ProofShelf.tsx": 'import { go } from "@/lib/hop";\n',
    "lib/hop.js": 'export { go } from "./hop2";\n',
    "lib/hop2.mjs": 'export * from "../views/Session";\n',
  });
  assert.deepEqual(got, ["the proof shelf imports views/Session.tsx"]);
});

test("the resolver finds JavaScript files and directory indexes without extensions", (t) => {
  const root = board({
    "lib/bridge.js": "",
    "lib/nested/index.jsx": "",
  });
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const from = join(root, "components/ProofShelf.tsx");
  assert.deepEqual(resolveSpec("@/lib/bridge", from, root), { file: join(root, "lib/bridge.js") });
  assert.deepEqual(resolveSpec("../lib/nested", from, root), { file: join(root, "lib/nested/index.jsx") });
});

test("a hop through a folder's index file is followed", () => {
  const got = faults({
    "views/Session.tsx": 'import { x } from "@/lib/parts";\n',
    "lib/parts/index.ts": 'export { x } from "../../components/ProofShelf";\n',
  });
  assert.deepEqual(got, ["the ticket's page imports components/ProofShelf.tsx"]);
});

test("a dynamic import whose path is not written out is refused, since it cannot be followed", () => {
  const got = faults({ "components/ProofShelf.tsx": 'const v = "@/views/Room";\nconst R = import(v);\n' });
  assert.equal(got.length, 1);
  assert.match(got[0], /the proof shelf reaches an import it cannot follow/);
});

test("an import of a board file that is not there is refused", () => {
  const got = faults({ "views/Session.tsx": 'import { x } from "./Gone";\n' });
  assert.deepEqual(got, ['the ticket\'s page reaches an import it cannot follow (views/Session.tsx: "./Gone" names no file)']);
});

test("a computed specifier starting with a literal is refused", () => {
  const got = faults({
    "components/ProofShelf.tsx": 'const suffix = "Room";\nconst R = import("@/views/" + suffix);',
  });
  assert.deepEqual(got, [
    "the proof shelf reaches an import it cannot follow (components/ProofShelf.tsx: import(nonliteral))",
  ]);
});

test("JSX text and comments mentioning a forbidden import do not add dependencies", () => {
  const got = faults({
    "components/ProofShelf.tsx": '/* import("../views/Room") */\nexport const ProofShelf = () => <p>import("../views/Room")</p>;',
  });
  assert.deepEqual(got, []);
});

test("data files and packages are not followed", () => {
  assert.deepEqual(
    faults({ "components/ProofShelf.tsx": 'import roster from "@/lib/roster.gen.json";\nimport "./x.css";\nimport { useState } from "react";\n' }),
    [],
  );
});

test("the scanner keeps strings, comments and regular expressions apart", () => {
  // An import written in a string or a comment is not one; a "/" that divides is not a regular expression
  const text = [
    'const s = "import(\\"./a\\")";',
    "const r = /from \"\\.\\/b\"/g;",
    "const half = total / 2; // import(\"./c\")",
    "/* import(\"./d\") */",
    'const e = await import("./e");',
    "const f = obj.import;",
  ].join("\n");
  const result = scan(text);
  assert.deepEqual(result, { specs: ["./e"], loose: [] });
  assert.ok(result.specs.includes("./e"));
});

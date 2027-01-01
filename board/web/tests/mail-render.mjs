// Render the actual React view without a browser or fixture server.
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { registerHooks } from "node:module";
import { test } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const root = new URL("../", import.meta.url);
const hooks = registerHooks({
  resolve(specifier, context, next) {
    const url = specifier.startsWith("@/") ? new URL(specifier.slice(2), root)
      : specifier.startsWith(".") && context.parentURL ? new URL(specifier, context.parentURL) : null;
    if (url?.href.startsWith(root.href)) {
      for (const suffix of [".ts", ".tsx", "/index.ts"]) {
        const file = new URL(url.href + suffix);
        if (existsSync(file)) return next(file.href, context);
      }
    }
    return next(specifier, context);
  },
  load(url, context, next) {
    if (!url.startsWith(root.href) || !/\.tsx?$/.test(url)) return next(url, context);
    const source = readFileSync(new URL(url), "utf8");
    return {
      format: "module",
      shortCircuit: true,
      source: ts.transpileModule(source, {
        fileName: new URL(url).pathname,
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
      }).outputText,
    };
  },
});
const { Mail } = await import("../views/Mail.tsx");
const { readOverview } = await import("../lib/api/read.ts");
const { parse } = await import("../lib/routes.ts");
hooks.deregister();

const fixture = JSON.parse(readFileSync(new URL("./mail-preview.json", import.meta.url), "utf8"));
const companies = [{ slug: "example-co", name: "Example Co", color: 0 }, { slug: "example-labs", name: "Example Labs", color: 1 }];
const cos = new Map(companies.map((c) => [c.slug, c]));
const render = (mail, only = []) => renderToStaticMarkup(createElement(Mail, {
  mail, cos, only: new Set(only), now: Date.parse("2026-11-30T17:05:00Z"),
}));

test("the unified lists show local sample rows from both companies", () => {
  assert.equal(parse("#room/mail").tab, "mail");
  const html = render(readOverview({ companies }, fixture).mail);
  for (const text of ["Inbox", "A follow-up to send", "Make this a filter?", "Action history", "Archived",
    "Example Co", "Example Labs", "Would have: marked read", "Decision log", "Decided: Make the filter", "Decided: Send · sent"]) {
    assert.ok(html.includes(text), text);
  }
});

test("the chain opens the ticket, session and pull request in order and shows the result", () => {
  const html = render(readOverview({ companies }, fixture).mail);
  assert.match(html, /href="https:\/\/tracker\.example\.com\/example-co\/browse\/EX-31\/".*href="#c\/example-co\/s\/ses_01hzx0000000000000000000a4".*href="https:\/\/github\.com\/example-co\/app\/pull\/412".*>Merged</s);
});

test("mail is unavailable without explicit preview data", () => {
  const html = render(readOverview({ companies, mail: fixture }).mail);
  assert.match(html, /role="status">Mail data is unavailable/);
  assert.doesNotMatch(html, /aria-label="Inbox"/);
});

test("a missing company in a partial preview is unavailable, while reported rows remain visible", () => {
  const { mail } = readOverview({ companies }, { ...fixture, companies: fixture.companies.slice(0, 1) });
  assert.match(render(mail), /Mail data is unavailable for Example Labs/);
  assert.match(render(mail), /A follow-up to send/);
  assert.match(render(mail, ["example-labs"]), /Mail data is unavailable for Example Labs/);
  assert.doesNotMatch(render(mail, ["example-labs"]), /aria-label="Inbox"/);
});

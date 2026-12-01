// The rail and the top bar wear the Ghost UI (docs/board.md, "The look"): every colour they paint,
// on the elements and on their ::before and ::after, is one of the world's Ghost UI tokens (the
// GHOST UI block of styles/tokens.css), in every world, hovered or not, with the You menu and the
// search's list open. A DRIFTGLASS token (--phosphor, --static, --line, ...) or a fixed colour
// there is the old style showing through. A fixed colour that happens to equal a token's value
// is caught too: each check runs again with every Ghost UI token moved to a colour of its own,
// and a part that follows no token stays behind. The check is shown to catch all three, at the end.
import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { WORLDS } from "../lib/api/types";
import { open, STATES } from "./helpers";

// the Ghost UI tokens' names, read from the generated block (tools/board/ghost-tokens.py)
const TOKENS_CSS = readFileSync(new URL("../styles/tokens.css", import.meta.url), "utf8");
const GHOST_BLOCK = TOKENS_CSS.slice(TOKENS_CSS.indexOf("/* GHOST UI"), TOKENS_CSS.indexOf("/* END GHOST UI */"));
const GHOST_NAMES = [...new Set([...GHOST_BLOCK.matchAll(/(--[a-z0-9-]+)\s*:\s*(?:#|rgba?\()/g)].map((m) => m[1]))];

// the DRIFTGLASS tokens: none of them may reach the rail or the top bar
const OLD_NAMES = [...new Set([...TOKENS_CSS.slice(0, TOKENS_CSS.indexOf("/* GHOST UI")).matchAll(/(--[a-z0-9-]+)\s*:/g)].map((m) => m[1]))].filter(
  (n) => !GHOST_NAMES.includes(n) && !/^--(mono|sans|r-|rack-tint|sw-)/.test(n),
);

const PARTS = ".sh-rail, .sh-top";

/** Every colour the rail and the top bar paint that is not a Ghost UI token: "where: property colour". */
async function offPalette(page: Page): Promise<string[]> {
  return page.evaluate(
    ({ names, parts }) => {
      type RGBA = [number, number, number, number];
      const parse = (s: string): RGBA | null => {
        let m = s.match(/^rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)(?:[\s,/]+([\d.]+%?))?\s*\)$/);
        if (m) return [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : m[4].endsWith("%") ? parseFloat(m[4]) / 100 : +m[4]];
        m = s.match(/^color\(srgb\s+([-\d.e]+)\s+([-\d.e]+)\s+([-\d.e]+)(?:\s*\/\s*([\d.e]+%?))?\s*\)$/);
        if (m) return [+m[1] * 255, +m[2] * 255, +m[3] * 255, m[4] === undefined ? 1 : m[4].endsWith("%") ? parseFloat(m[4]) / 100 : +m[4]];
        return null;
      };
      // a token's colour, resolved the way the page resolves it
      const probe = document.createElement("i");
      document.body.append(probe);
      const palette: RGBA[] = [];
      for (const n of names) {
        probe.style.color = `var(${n})`;
        const c = parse(getComputedStyle(probe).color);
        if (c) palette.push(c);
      }
      probe.remove();
      const ok = (c: RGBA) => c[3] === 0 || palette.some((p) => Math.abs(p[0] - c[0]) < 1.6 && Math.abs(p[1] - c[1]) < 1.6 && Math.abs(p[2] - c[2]) < 1.6);
      const COLOUR = /(?:rgba?|color|hsla?|hwb|lab|lch|oklab|oklch)\([^()]*\)/g;
      const bad: string[] = [];
      const look = (where: string, prop: string, value: string) => {
        for (const s of value.match(COLOUR) ?? []) {
          const c = parse(s);
          if (!c || !ok(c)) bad.push(`${where}: ${prop} ${s}`);
        }
      };
      const name = (el: Element) => `${el.tagName.toLowerCase()}${el.id ? `#${el.id}` : ""}${[...el.classList].map((c) => `.${c}`).join("")}`;
      const sample = (where: string, cs: CSSStyleDeclaration, svg: boolean) => {
        look(where, "color", cs.color);
        if (cs.backgroundColor) look(where, "background-color", cs.backgroundColor);
        look(where, "background-image", cs.backgroundImage);
        for (const side of ["top", "right", "bottom", "left"]) {
          const style = cs.getPropertyValue(`border-${side}-style`);
          if (style !== "none" && style !== "hidden" && parseFloat(cs.getPropertyValue(`border-${side}-width`)) > 0)
            look(where, `border-${side}-color`, cs.getPropertyValue(`border-${side}-color`));
        }
        if (cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) > 0) look(where, "outline-color", cs.outlineColor);
        look(where, "box-shadow", cs.boxShadow);
        look(where, "text-shadow", cs.textShadow);
        if (cs.textDecorationLine !== "none") look(where, "text-decoration-color", cs.textDecorationColor);
        if (svg) {
          look(where, "fill", cs.fill);
          look(where, "stroke", cs.stroke);
        }
      };
      for (const root of document.querySelectorAll(parts))
        for (const el of [root, ...root.querySelectorAll("*")]) {
          // drawn: laid out, not hidden, and not inside a closed <details>
          if (!el.checkVisibility({ visibilityProperty: true, contentVisibilityAuto: true })) continue;
          const cs = getComputedStyle(el);
          sample(name(el), cs, el instanceof SVGElement);
          for (const pseudo of ["::before", "::after"]) {
            const ps = getComputedStyle(el, pseudo);
            if (ps.content === "none" || ps.content === "normal" || ps.display === "none") continue;
            sample(`${name(el)}${pseudo}`, ps, false);
          }
          if (el instanceof HTMLInputElement) look(`${name(el)}::placeholder`, "color", getComputedStyle(el, "::placeholder").color);
        }
      return [...new Set(bad)];
    },
    { names: GHOST_NAMES, parts: PARTS },
  );
}

/** Every colour, at rest and with each of the rail's and the top bar's controls hovered in turn. */
async function offPaletteHovered(page: Page): Promise<string[]> {
  const bad = new Set(await offPalette(page));
  const controls = page.locator(".sh-rail a, .sh-top a, .sh-top summary, .sh-top button");
  for (let i = 0; i < (await controls.count()); i++) {
    const c = controls.nth(i);
    if (!(await c.isVisible())) continue;
    await c.hover();
    for (const b of await offPalette(page)) bad.add(`hovered: ${b}`);
  }
  return [...bad];
}

/** A rule laid over the page's own (the page's CSP refuses a <style> element; an adopted sheet is the page's own). */
async function addRule(page: Page, css: string) {
  await page.evaluate((text) => {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(text);
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
  }, css);
}

/** Paint every DRIFTGLASS token a colour no world has, so a part still on one shows. */
const OLD_TOKENS_LOUD = () => `html:root { ${OLD_NAMES.map((n) => `${n}: rgb(255, 0, 255) !important;`).join(" ")} }`;

/**
 * Move every Ghost UI token to a colour of its own that no world has, on every element: a part that
 * takes its colour from a token moves with it, and a fixed colour that only matched a token's value
 * stays where it was and shows.
 */
const GHOST_TOKENS_TRACED = () =>
  `:root, :root *, :root *::before, :root *::after { ${GHOST_NAMES.map((n, k) => `${n}: rgb(37, ${3 + 8 * k}, 211) !important;`).join(" ")} }`;

/** The check twice: on the world's own colours, then with the tokens traced (the rule stays on). */
async function offPaletteTraced(page: Page, check: (page: Page) => Promise<string[]>): Promise<string[]> {
  const bad = await check(page);
  await addRule(page, GHOST_TOKENS_TRACED());
  for (const b of await check(page)) bad.push(`traced: ${b}`);
  return bad;
}

async function openWorld(page: Page, world: string) {
  await page.route("**/fixtures/healthy.json", async (route) => {
    const doc = await (await route.fetch()).json();
    await route.fulfill({ json: { ...doc, door: { ...doc.door, world } } });
  });
  await open(page, "healthy", "home");
  await expect(page.locator("html")).toHaveAttribute("data-world", world);
}

test("the check knows both sets of tokens", () => {
  for (const n of ["--canvas", "--side", "--s1", "--s2", "--s3", "--ink", "--ink2", "--ink3", "--accent", "--accent-text", "--ring", "--stage"]) expect(GHOST_NAMES).toContain(n);
  for (const n of ["--void", "--panel", "--phosphor", "--soft", "--dim", "--text", "--static", "--faint", "--amber", "--line", "--rule", "--glow", "--frame", "--lit"])
    expect(OLD_NAMES).toContain(n);
  // each traced colour is the token's alone
  expect(GHOST_NAMES.length).toBeLessThanOrEqual(31);
});

for (const world of WORLDS)
  test(`the rail and the top bar paint only Ghost UI tokens: ${world}`, async ({ page }) => {
    await openWorld(page, world);
    await addRule(page, OLD_TOKENS_LOUD());
    expect(await offPaletteTraced(page, offPaletteHovered)).toEqual([]);
  });

for (const state of STATES)
  test(`the rail and the top bar paint only Ghost UI tokens, the page ${state}`, async ({ page }) => {
    await open(page, state, "home");
    await addRule(page, OLD_TOKENS_LOUD());
    expect(await offPaletteTraced(page, offPalette)).toEqual([]);
  });

const SEARCH = "Ask VECTOR or search";

for (const world of WORLDS) {
  // the You menu is in the top bar at every width
  test(`the open You menu paints only Ghost UI tokens: ${world}`, async ({ page }) => {
    await openWorld(page, world);
    await addRule(page, OLD_TOKENS_LOUD());
    await page.locator(".menu.um > summary").click();
    await expect(page.locator(".menu.um .menu-list")).toBeVisible();
    expect(await offPaletteTraced(page, offPaletteHovered)).toEqual([]);
  });

  // the search is in the top bar on a desktop; at phone width the bar leaves it out (styles/shell.css)
  test(`the open search list paints only Ghost UI tokens: ${world}`, async ({ page }, info) => {
    await openWorld(page, world);
    await addRule(page, OLD_TOKENS_LOUD());
    const box = page.getByRole("searchbox", { name: SEARCH });
    if (info.project.name === "phone") {
      await expect(box).toBeHidden();
      expect(await offPaletteTraced(page, offPalette)).toEqual([]);
      return;
    }
    await box.fill("sup");
    await expect(page.locator(".sh-found")).toBeVisible();
    expect(await offPaletteTraced(page, offPaletteHovered)).toEqual([]);
  });
}

test("the search list with nothing found paints only Ghost UI tokens", async ({ page }, info) => {
  await openWorld(page, "tidewell");
  await addRule(page, OLD_TOKENS_LOUD());
  const box = page.getByRole("searchbox", { name: SEARCH });
  if (info.project.name === "phone") {
    await expect(box).toBeHidden();
    return;
  }
  await box.fill("nothing by this name");
  await expect(page.locator(".sh-found li.none")).toBeVisible();
  expect(await offPaletteTraced(page, offPalette)).toEqual([]);
});

test("the shell's You menu shadow stays with the shell: a You menu elsewhere keeps the menus' own", async ({ page }) => {
  await openWorld(page, "tidewell");
  // two menus outside the top bar, as the pages' own menus are: a plain one, and one with the You menu's classes
  await page.evaluate(() => {
    for (const cls of ["menu probe-plain", "menu um probe-um"]) {
      const d = document.createElement("details");
      d.className = cls;
      d.open = true;
      d.innerHTML = '<summary>m</summary><div class="menu-list"><a href="#home">x</a></div>';
      document.querySelector(".sh-view")!.prepend(d);
    }
  });
  const inside = await page.locator(".sh-top .menu.um .menu-list").evaluate((el) => {
    (el.closest("details") as HTMLDetailsElement).open = true;
    return getComputedStyle(el).boxShadow;
  });
  const plain = await page.locator(".probe-plain .menu-list").evaluate((el) => getComputedStyle(el).boxShadow);
  const outside = await page.locator(".probe-um .menu-list").evaluate((el) => getComputedStyle(el).boxShadow);
  expect(inside).not.toMatch(/rgb\(0, 0, 0\)/);
  // the menus' own shadow (styles/ghost.css, .menu-list) falls to black, and a You menu outside the top bar keeps it
  expect(plain).toMatch(/rgb\(0, 0, 0\)/);
  expect(outside).toEqual(plain);
});

// the check itself: each of these is a part painted the old way, and the check must see it
const CAUGHT: [string, string, RegExp][] = [
  ["a fixed colour on a pseudo-element's border", ".sh-i.on::before { border: 2px solid rgb(18, 52, 86); }", /sh-i\.on::before: border-top-color rgb\(18, 52, 86\)/],
  ["a fixed colour on a pseudo-element's own", ".sh-rail::after { content: ''; display: block; width: 4px; height: 4px; background: rgb(18, 52, 86); }", /sh-rail::after: background-color rgb\(18, 52, 86\)/],
  ["a DRIFTGLASS token", ".sh-sep { background: var(--phosphor); }", /sh-sep: background-color rgb\(255, 0, 255\)/],
  ["a fixed text shadow", ".sh-crumb { text-shadow: 0 0 8px rgb(18, 52, 86); }", /sh-crumb: text-shadow rgb\(18, 52, 86\)/],
  ["a fixed outline", ".sh-search { outline: 1px solid rgb(18, 52, 86); }", /sh-search: outline-color rgb\(18, 52, 86\)/],
  ["a fixed colour in a gradient", ".sh-top { background-image: linear-gradient(rgb(18, 52, 86), transparent); }", /sh-top: background-image rgb\(18, 52, 86\)/],
  ["a fixed box shadow, mixed half away", ".sh-lab-em { box-shadow: 0 0 0 1px color-mix(in srgb, rgb(18, 52, 86) 50%, transparent); }", /sh-lab-em: box-shadow color\(srgb 0\.07/],
  ["opaque black", ".sh-sep { background: rgb(0, 0, 0); }", /sh-sep: background-color rgb\(0, 0, 0\)/],
  ["half-clear black", ".sh-sep { background: rgba(0, 0, 0, 0.5); }", /sh-sep: background-color rgba\(0, 0, 0, 0\.5\)/],
];
test("the check sees a fixed colour equal to a Ghost UI token's value", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "the check is the same at every width");
  await openWorld(page, "tidewell");
  await addRule(page, OLD_TOKENS_LOUD());
  // the world's own ink, written out as a fixed colour
  const ink = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--ink").trim());
  expect(ink).toMatch(/^#[0-9a-f]{6}$/);
  await addRule(page, `.sh-sep { background: ${ink}; }`);
  // on the world's own colours it passes for the token
  expect(await offPalette(page)).toEqual([]);
  // traced, it stays behind and shows
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(ink.slice(i, i + 2), 16));
  const bad = await offPaletteTraced(page, offPalette);
  expect(bad.filter((l) => l.startsWith("traced: ") && l.endsWith(`.sh-sep: background-color rgb(${r}, ${g}, ${b})`))).toHaveLength(1);
});

for (const [what, css, seen] of CAUGHT)
  test(`the check sees ${what}`, async ({ page }, info) => {
    test.skip(info.project.name === "phone", "the check is the same at every width");
    await openWorld(page, "tidewell");
    await addRule(page, OLD_TOKENS_LOUD());
    expect(await offPalette(page)).toEqual([]);
    await addRule(page, css);
    expect((await offPalette(page)).join("\n")).toMatch(seen);
  });

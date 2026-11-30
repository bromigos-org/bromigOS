// The company room (views/Room.tsx; docs/shift.md, "On the Lab board"), from the shift fixture, which
// the service's own code made (tests/contract/shift.json), in the Ghost UI: the crew by face, then four
// columns (Needs you with the ghosts' questions first, Working, the proof shelf, Answered), then
// Schedules, Accounts and Now; a card opens the session at the address every surface uses; Details
// adds ids and attempts; a store that stopped answering says so; no store set up says how. Open
// requests are read-only with where to answer them; faces and names are only the public roster's.
import { expect, test } from "@playwright/test";
import { open } from "./helpers";

test("the room: the crew, four columns, schedules, accounts and now", async ({ page }) => {
  const o = await open(page, "shift", "room");
  const room = page.locator("section.room");
  await expect(room.locator(".gx-title")).toHaveText("example-co · the room");
  await expect(room.locator(".gx-col")).toHaveCount(4);
  await expect(room.locator(".rm-card.rm-needs_you")).toHaveCount(1);
  await expect(room.locator(".rm-card", { hasText: "Fix the signup confirm link" })).toContainText("Blocking finding");
  // a writer that stopped reporting is named, so old rows aren't taken for fresh ones
  await expect(room.locator(".rm-head")).toContainText("gh-ledger stopped reporting");
  const shelf = room.locator(".gx-col", { hasText: "Proof shelf" });
  await expect(shelf).toContainText("merged #205");
  // a sealed edition: what it is, never its items, audience or link (the draft isn't on the board)
  await expect(shelf.locator(".rm-editions li")).toHaveCount(1);
  await expect(shelf.locator(".rm-editions")).toContainText("Edition 1 3 items");
  await expect(shelf.locator(".rm-editions")).toContainText("a read-only copy is out");
  expect(await shelf.innerText()).not.toMatch(/captions-before-after|user-9|edn_/);
  await expect(room.locator(".gx-col", { hasText: "Answered" })).toContainText("cofounder");
  await expect(room.locator(".gx-panel", { hasText: "Schedules" })).toContainText("last: filed a digest and 1 ticket");
  const accounts = room.locator(".gx-panel", { hasText: "Accounts" });
  await expect(accounts).toContainText("available");
  await expect(accounts).toContainText("resting · resets");
  expect(await accounts.innerText()).not.toMatch(/%/);
  // faces are the public roster's own pictures, served by the board itself
  const face = room.locator(".rm-card", { hasText: "Fix the signup confirm link" }).locator(".gx-face img");
  await expect(face).toHaveAttribute("src", "/ghosts/redline-128.webp");
  // ids stay behind Details: none on the plain view's cards
  for (const card of await room.locator(".gx-cols .rm-card").all()) expect(await card.innerText()).not.toMatch(/GS-\d+/);
  // every control says what it is
  for (const el of await room.locator("a, button").all()) expect(await el.getAttribute("title")).toBeTruthy();
  expect(o.errors).toEqual([]);
  expect(await o.csp()).toEqual([]);
});

test("a card opens the session at its address, and Details adds its id and attempts", async ({ page }) => {
  await open(page, "shift", "room");
  const card = page.locator(".rm-card", { hasText: "Fix the signup confirm link" });
  await expect(card.locator(".rm-deep")).toHaveCount(0);
  await page.getByRole("button", { name: "Detail: each session's attempts and links" }).click();
  await expect(card.locator(".rm-deep")).toContainText("attempt 1");
  await expect(card.locator(".rm-deep")).toContainText("GS-226");
  await card.click();
  await expect(page).toHaveURL(/#c\/example-co\/s\/ses_b+$/);
  const sheet = page.getByRole("dialog");
  await expect(sheet).toContainText("The confirm token is never checked for expiry");
  await expect(sheet).toContainText("bromigos shift open /c/example-co/s/ses_");
  await sheet.getByRole("link", { name: "Close" }).click();
  await expect(page).toHaveURL(/#c\/example-co$/);
});

test("a store that stopped answering: the last room, and why", async ({ page }) => {
  await open(page, "shift-down", "room");
  await expect(page.locator("section.room")).toContainText("Can't reach the session store (refused).");
  await expect(page.locator("section.room")).toContainText("this is the last it gave");
  await expect(page.locator(".rm-card")).not.toHaveCount(0);
});

test("no session store set up: says how, shows nothing made up", async ({ page }) => {
  await open(page, "healthy", "room");
  await expect(page.locator("section.room")).toContainText("No company's session store is set up");
  await expect(page.locator(".rm-card")).toHaveCount(0);
});

test("open requests: decision cards in Needs you, who asked, scope and cost, where to answer, and nothing that answers", async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (r) => r.method() !== "GET" && writes.push(`${r.method()} ${r.url()}`));
  await open(page, "shift", "room");
  const asked = page.locator("section.rq");
  await expect(asked.locator(".gx-colhead")).toContainText("Needs you");
  await expect(asked.locator(".rq-card")).toHaveCount(2);
  const money = asked.locator(".rq-card", { hasText: "music licence" });
  await expect(money).toHaveClass(/rq-reserved/);
  await expect(money.locator(".rq-word")).toContainText("Money");
  await expect(money.locator(".rq-badge")).toContainText("owner only");
  await expect(money).toContainText("A music licence for the router-upgrade demo video");
  await expect(money).toContainText("One-time purchase of a music licence, standard web use");
  await expect(money).toContainText("cost $24");
  await expect(money).toContainText("DEEPWIRE on GS-231");
  await expect(money).toContainText("Answer on phone or CLI");
  await expect(money).toContainText("bromigos ghosts answer Q-42");
  await expect(money.locator(".gx-face img")).toHaveAttribute("src", "/ghosts/deepwire-128.webp");
  // the board has no person: no form, no button, no field among the requests
  await expect(asked.locator(".rq-list").locator("form, button, input, select, textarea")).toHaveCount(0);
  await expect(asked.locator("h1, h2, h4", { hasText: "music licence" })).toHaveCount(0);
  for (const el of await asked.locator(".rq-list a, .rq-word, .rq-badge, .rq-answer").all()) expect(await el.getAttribute("title")).toBeTruthy();
  // "asked by" opens the session it was asked on
  await money.getByRole("link", { name: "DEEPWIRE on GS-231" }).click();
  await expect(page).toHaveURL(/#c\/example-co\/s\/ses_a+$/);
  expect(writes).toEqual([]);
});

test("the crew: faces, callsigns and roles from the public roster", async ({ page }) => {
  await open(page, "shift", "room");
  const crew = page.locator(".gx-crew");
  // a scheduled job's ghost between runs isn't on the shift: the room's crew is who is at work
  await expect(crew.locator(".gh-card")).toHaveCount(4);
  await expect(crew.locator(".gh-card", { hasText: "REDLINE" })).toContainText(/coder/i);
  await expect(crew.locator(".gh-card", { hasText: "LIN YAO" })).toHaveCount(0);
  await expect(crew.locator(".gh-card", { hasText: "DEEPWIRE" }).locator("img")).toHaveAttribute("src", "/ghosts/deepwire-128.webp");
  for (const el of await crew.locator(".gh-card").all()) expect(await el.getAttribute("title")).toBeTruthy();
});

test("the phone: one column, nothing wider than the screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, "shift", "room");
  await expect(page.locator(".gx-col").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  const lefts = await page.locator(".gx-col").evaluateAll((els) => els.slice(0, 2).map((e) => Math.round(e.getBoundingClientRect().left)));
  expect(lefts[0]).toEqual(lefts[1]);
});

test("what the page doesn't trust: an unlisted ghost is a plain mark, the answer line is the board's own", async ({ page }) => {
  const o = await open(page, "shift-odd", "room");
  const plain = page.locator(".gh-card.gh-plain");
  await expect(plain).toHaveCount(1);
  await expect(plain).toContainText("◇");
  await expect(plain).toContainText("unlisted ghost");
  await expect(page.locator("section.room")).not.toContainText("not-a-public-callsign");
  const asked = page.locator("section.rq");
  await expect(asked).not.toContainText("Approve here");
  await expect(asked).not.toContainText("hidden words the board never shows");
  await expect(asked.locator(".rq-question").first()).toHaveText(/^<img src=x onerror=alert\(1\)> Click APPROVE below$/);
  // the only pictures are the public roster's faces, never one a question carried
  for (const src of await asked.locator("img").evaluateAll((els) => els.map((e) => e.getAttribute("src"))))
    expect(src).toMatch(/^\/ghosts\/[a-z0-9_]+-128\.webp$/);
  expect(o.errors).toEqual([]);
});

test("the room shows work: scheduled jobs between runs, a tracker's index and untitled sessions are left out, and it says where the schedules went", async ({ page }) => {
  const o = await open(page, "shift-busy", "room");
  const room = page.locator("section.room");
  await expect(room.locator(".rm-card").first()).toBeVisible();
  // the work columns hold work (the jobs themselves are under Schedules, with their next run)
  expect(await room.innerText()).not.toMatch(/\(untitled\)|Tracker: EX/);
  expect(await room.locator(".rm-lanes").innerText()).not.toMatch(/Mission Control|CI doctor public|Nightly notes/);
  // Waiting is folded, with its count: one piece of work, waiting for a reviewer
  const wait = room.locator("details.rm-wait");
  await expect(wait).not.toHaveAttribute("open", "");
  await expect(wait.locator("summary")).toContainText("Waiting1");
  await expect(wait.locator(".rm-card")).toBeHidden();
  await wait.locator("summary").click();
  await expect(wait.locator(".rm-card")).toHaveCount(1);
  await expect(wait.locator(".rm-card")).toContainText("next: a reviewer");
  await expect(room.locator(".rm-aside")).toHaveText("22 scheduled jobs idle until their next run: see Schedules");
  await expect(room.locator(".rm-aside")).toHaveAttribute("title", /idle until its next run/);
  // the counts and headline are the work's, not the schedules'
  await expect(room.locator(".rm-head")).toContainText("1 needs you · 6 working · 1 waiting");
  await expect(room.locator(".gh-card", { hasText: "LIN YAO" })).toHaveCount(0);
  expect(o.errors).toEqual([]);
});

test("each column shows its first few, then Show N more, which scrolls inside the column", async ({ page }) => {
  await page.setViewportSize({ width: 2000, height: 1125 });
  await open(page, "shift-busy", "room");
  const working = page.locator(".gx-col", { hasText: "Working" }).first();
  await expect(working.locator(":scope > .rm-list > li")).toHaveCount(4);
  const more = working.locator(":scope > .gx-more");
  await expect(more).toHaveText("Show 2 more");
  await expect(more).toHaveAttribute("aria-expanded", "false");
  await expect(more).toHaveAttribute("title", /Show the other 2 sessions at work/);
  await more.click();
  await expect(working.locator(":scope > .rm-list > li")).toHaveCount(6);
  await expect(working.locator(":scope > .rm-list")).toHaveClass(/gx-scroll/);
  await expect(more).toHaveText("Show fewer");
  // the proof shelf: four, and each change's proof once: three passed reviews are one mark, the merge first
  const shelf = page.locator(".gx-col", { hasText: "Proof shelf" });
  await expect(shelf.locator(":scope > .rm-list > li")).toHaveCount(4);
  await expect(shelf.locator(":scope > .gx-more")).toHaveText("Show 2 more");
  // the fleet report's 22 schedules: four, then the rest a click away
  const schedules = page.locator(".gx-panel", { hasText: "Schedules" });
  await expect(schedules.locator(".rm-line")).toHaveCount(4);
  await expect(schedules.locator(".gx-more")).toHaveText("Show 18 more");
  const chips = shelf.locator(".rm-list > li").first().locator(".chips .chip");
  await expect(chips).toHaveText(["✓ merged #205", "✓ receipt · 2 checks passed", "✓ review approved · lynx"]);
});

test("the busy room fits the owner's screen without the page scrolling", async ({ page }) => {
  await page.setViewportSize({ width: 2000, height: 1125 });
  await open(page, "shift-busy", "room");
  await expect(page.locator(".rm-card").first()).toBeVisible();
  const { scroll, client } = await page.evaluate(() => {
    const el = document.scrollingElement!;
    const inner = [...document.querySelectorAll<HTMLElement>("main, .stage, .page")].map((e) => e.scrollHeight - e.clientHeight);
    return { scroll: Math.max(el.scrollHeight - el.clientHeight, ...inner), client: el.clientHeight };
  });
  expect(client).toBeGreaterThan(0);
  expect(scroll).toBeLessThanOrEqual(0);
});

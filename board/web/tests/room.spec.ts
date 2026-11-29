// The company room (views/Room.tsx; docs/shift.md, "On the Lab board"), from the shift fixture, which
// the service's own code made (tests/contract/shift.json): who moves next, the proof shelf, who
// answered, schedules and accounts; a card opens the session at the address every surface uses;
// DETAIL adds attempts; a store that stopped answering says so; no store set up says how. Open requests
// are read-only with where to answer them; ghost cards name only public callsigns.
import { expect, test } from "@playwright/test";
import { open } from "./helpers";

test("the room: lanes, proof shelf, answered-by, schedules and accounts", async ({ page }) => {
  const o = await open(page, "shift", "room");
  const room = page.locator("section.room");
  await expect(room.getByText("example-co", { exact: true }).first()).toBeVisible();
  await expect(room.locator(".rm-lane")).toHaveCount(3);
  await expect(room.locator(".rm-card.rm-needs_you")).toHaveCount(1);
  await expect(room.locator(".rm-card", { hasText: "Fix the signup confirm link" })).toContainText("Blocking finding");
  // a writer that stopped reporting is named, so old rows aren't taken for fresh ones
  await expect(room.locator(".rm-head")).toContainText("gh-ledger stopped reporting");
  await expect(room.locator(".panel", { hasText: "PROOF SHELF" })).toContainText("merged #205");
  // a sealed edition: what it is, never its items, audience or link (the draft isn't on the board)
  const shelf = room.locator(".panel", { hasText: "PROOF SHELF" });
  await expect(shelf.locator(".rm-editions li")).toHaveCount(1);
  await expect(shelf.locator(".rm-editions")).toContainText("EDITION 1 3 items");
  await expect(shelf.locator(".rm-editions")).toContainText("a read-only copy is out");
  expect(await shelf.innerText()).not.toMatch(/captions-before-after|user-9|edn_/);
  await expect(room.locator(".panel", { hasText: "ANSWERED" })).toContainText("cofounder");
  await expect(room.locator(".panel", { hasText: "SCHEDULES" })).toContainText("last: filed a digest and 1 ticket");
  const accounts = room.locator(".panel", { hasText: "ACCOUNTS" });
  await expect(accounts).toContainText("available");
  await expect(accounts).toContainText("resting · resets");
  expect(await accounts.innerText()).not.toMatch(/%/);
  // every control says what it is
  for (const el of await room.locator("a, button").all()) expect(await el.getAttribute("title")).toBeTruthy();
  expect(o.errors).toEqual([]);
  expect(await o.csp()).toEqual([]);
});

test("a card opens the session at its address, and DETAIL adds its attempts", async ({ page }) => {
  await open(page, "shift", "room");
  const card = page.locator(".rm-card", { hasText: "Fix the signup confirm link" });
  await expect(card.locator(".rm-deep")).toHaveCount(0);
  await page.getByRole("button", { name: "Detail: each session's attempts and links" }).click();
  await expect(card.locator(".rm-deep")).toContainText("attempt 1");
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

test("open requests: who asked, scope and cost, where to answer, and nothing that answers", async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (r) => r.method() !== "GET" && writes.push(`${r.method()} ${r.url()}`));
  await open(page, "shift", "room");
  const asked = page.locator("section.rq");
  await expect(asked).toContainText("ASKED · 2");
  const money = asked.locator(".rq-card", { hasText: "Q-42" });
  await expect(money).toHaveClass(/rq-reserved/);
  await expect(money.locator(".rq-word")).toContainText("Money");
  await expect(money.locator(".rq-badge")).toContainText("reserved");
  await expect(money).toContainText("A music licence for the router-upgrade demo video");
  await expect(money).toContainText("One-time purchase of a music licence, standard web use");
  await expect(money).toContainText("cost $24");
  await expect(money).toContainText("DEEPWIRE on GS-231");
  await expect(money).toContainText("Answer on phone or CLI");
  await expect(money).toContainText("bromigos ghosts answer Q-42");
  // the board has no person: no form, no button, no field among the requests
  await expect(asked.locator("form, button, input, select, textarea")).toHaveCount(0);
  await expect(asked.locator("h1, h2, h4", { hasText: "music licence" })).toHaveCount(0);
  for (const el of await asked.locator("a, .rq-word, .rq-badge, .rq-answer").all()) expect(await el.getAttribute("title")).toBeTruthy();
  // "asked by" opens the session it was asked on
  await money.getByRole("link", { name: "DEEPWIRE on GS-231" }).click();
  await expect(page).toHaveURL(/#c\/example-co\/s\/ses_a+$/);
  expect(writes).toEqual([]);
});

test("ghost cards: callsigns from the public roster, the sessions they're on", async ({ page }) => {
  await open(page, "shift", "room");
  const on = page.locator(".panel", { hasText: "ON SHIFT" });
  await expect(on.locator(".gh-card")).toHaveCount(5);
  await expect(on.locator(".gh-card", { hasText: "DEEPWIRE" })).toContainText("GS-231");
  await expect(on.locator(".gh-card", { hasText: "LIN YAO" })).toContainText("waiting");
  for (const el of await on.locator(".gh-card").all()) expect(await el.getAttribute("title")).toBeTruthy();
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
  await expect(asked.locator("img")).toHaveCount(0);
  expect(o.errors).toEqual([]);
});

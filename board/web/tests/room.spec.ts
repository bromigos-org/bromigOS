// The company room (views/Room.tsx; docs/shift.md, "On the Lab board"), from the shift fixture, which
// the service's own code made (tests/contract/shift.json): who moves next, the proof shelf, who
// answered, schedules and accounts; a card opens the session at the address every surface uses;
// DETAIL adds attempts; a store that stopped answering says so; no store set up says how.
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

// Snoozing a Needs you item on the Command Center (views/Overview.tsx, lib/snooze.ts; docs/shift.md,
// "Snooze"): a clock icon on each card sets it aside until a chosen time, never past the item's own
// expiry; the column counts what is snoozed and shows it on a click, each with Wake; a snoozed item
// comes back by itself when its time comes. Read from the command fixture, which the service's own
// code made (tests/contract/overview.json); its clock is scripts/make-overview-contract.py's NOW.
import AxeBuilder from "@axe-core/playwright";
import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { readOverview } from "../lib/api/read";
import { alive, choices, clamp, limitOf, needKey } from "../lib/snooze";
import { open } from "./helpers";

const NOW = new Date("2026-11-30T18:00:00Z");   // a Monday, 10:00 in the tests' time zone (America/Los_Angeles)
const HOUR = 3_600_000;
const contract = readOverview(JSON.parse(readFileSync(new URL("./contract/overview.json", import.meta.url), "utf8")));
const need = (kind: string) => contract.needs_you.find((n) => n.kind === kind)!;

// ---------------------------------------------------------------- without a browser

test.describe("lib/snooze", () => {
  test.beforeEach(({}, info) => test.skip(info.project.name !== "desktop", "no browser needed: once is enough"));
  // These run in Node, not the browser, so the page's timezoneId doesn't reach them: pin the zone
  // the expected instants below are written in, and put the runner's own back after.
  let zone: string | undefined;
  test.beforeAll(() => {
    zone = process.env.TZ;
    process.env.TZ = "America/Los_Angeles";
  });
  test.afterAll(() => {
    if (zone === undefined) delete process.env.TZ;
    else process.env.TZ = zone;
  });
  const now = NOW.getTime();
  const at = (iso: string) => Date.parse(iso);
  // Every expected instant is written out by hand, from the fixture's text and the clock: never read
  // back from lib/snooze.ts. The trailer question (Q-41) expires 2026-12-01T17:00:00Z, Tue 09:00 local.
  const EXPIRY = at("2026-12-01T17:00:00Z");

  test("a request's expiry is the limit, and no choice reaches past it", () => {
    const q = need("request");
    expect(q.request!.short_id).toBe("Q-41");
    expect(limitOf(q, now)).toBe(EXPIRY);
    const offer = choices(q, now);
    // 10:00 Monday local: tomorrow 09:00 is the expiry itself and Monday 09:00 a week on, both past it,
    // so both give way to "Until it expires"
    expect(offer.map((c) => [c.label, c.until])).toEqual([
      ["1 hour", at("2026-11-30T19:00:00Z")],
      ["4 hours", at("2026-11-30T22:00:00Z")],
      ["Until it expires", EXPIRY],
    ]);
    expect(offer.map((c) => c.hint)).toEqual(["Snooze until 11:00", "Snooze until 14:00",
      "Snooze until it expires, 1 Dec 09:00: a snooze never lasts past that"]);
    // a chosen time past it is cut to it; one before it is kept
    expect(clamp(q, at("2026-12-30T18:00:00Z"), now)).toBe(EXPIRY);
    expect(clamp(q, at("2026-11-30T19:00:00Z"), now)).toBe(at("2026-11-30T19:00:00Z"));
    // never a time already gone
    expect(clamp(q, at("2026-11-30T17:59:59Z"), now)).toBeNull();
  });

  test("an item with no expiry takes every choice; one already expired takes none", () => {
    const stuck = need("stuck");
    expect(stuck.request).toBeNull();
    expect(stuck.due_at).toBeNull();
    expect(limitOf(stuck, now)).toBeNull();
    // Monday 09:00 from a Monday is next week's: 7 Dec 09:00 local (17:00Z)
    expect(choices(stuck, now).map((c) => [c.label, c.until])).toEqual([
      ["1 hour", at("2026-11-30T19:00:00Z")],
      ["4 hours", at("2026-11-30T22:00:00Z")],
      ["Tomorrow 09:00", at("2026-12-01T17:00:00Z")],
      ["Monday 09:00", at("2026-12-07T17:00:00Z")],
    ]);
    expect(clamp(stuck, at("2026-12-30T18:00:00Z"), now)).toBe(at("2026-12-30T18:00:00Z"));
    const q = need("request");
    const late = at("2026-12-01T17:00:01Z");
    expect(choices(q, late)).toEqual([]);
    expect(clamp(q, at("2026-12-01T18:00:00Z"), late)).toBeNull();
  });

  test("a due date ahead limits it; one already past doesn't", () => {
    const due = { ...need("stuck"), due_at: "2026-11-30T20:00:00Z" };
    expect(choices(due, now).map((c) => [c.label, c.until])).toEqual([
      ["1 hour", at("2026-11-30T19:00:00Z")],
      ["Until it's due", at("2026-11-30T20:00:00Z")],
    ]);
    const overdue = { ...need("stuck"), due_at: "2026-11-30T17:00:00Z" };
    expect(limitOf(overdue, now)).toBeNull();
  });

  test("each item has its own key, and what the browser kept is read with care", () => {
    expect(contract.needs_you.map(needKey)).toEqual([
      "example-co|request|Q-41", "example-labs|schedule_draft|Q-7", "example-co|failed_run|GS-12",
      "example-co|stuck|GS-199", "example-labs|proposal|GS-29", "example-co|intake|EX-40",
    ]);
    expect(alive({ a: now + 1, b: now - 1, c: "soon", d: null }, now)).toEqual({ a: now + 1 });
    expect(alive([1, 2], now)).toEqual({});
    expect(alive("x", now)).toEqual({});
  });
});

// ---------------------------------------------------------------- on the Command Center

async function command(page: Page) {
  await page.clock.install({ time: NOW });
  const o = await open(page, "command", "room");
  const col = page.locator("section.ov .gx-col", { hasText: "Needs you" });
  await expect(col.locator(".ov-need").first()).toBeVisible();
  return { o, col, head: col.locator(".gx-colhead .gx-count"), sub: page.locator("section.ov .gx-sub") };
}

test("a Needs you card snoozed for an hour leaves the list, is counted, and comes back by itself", async ({ page }) => {
  const { o, col, head, sub } = await command(page);
  await expect(head).toHaveText("6");
  const first = col.locator(".ov-need").first();
  await expect(first).toContainText("Which track for the trailer?");
  const icon = first.locator("details.ov-snooze > summary");
  await expect(icon).toHaveAttribute("aria-label", /^Snooze: set "Which track for the trailer\?" aside until later$/);
  await expect(icon).toHaveAttribute("title", /comes back by itself/);
  await expect(icon).toHaveAttribute("title", /when it expires \(Tue 1 09:00\) at the latest/);
  await icon.click();
  const menu = first.locator(".ov-snooze-menu");
  await expect(menu.locator("button.ov-snooze-pick")).toHaveText(["1 hour", "4 hours", "Until it expires", "Snooze"]);
  await menu.getByRole("button", { name: "1 hour" }).click();
  // out of the list, counted in the column and the status line
  await expect(col.locator(".ov-need", { hasText: "Which track for the trailer?" })).toHaveCount(0);
  await expect(head).toHaveText("5");
  await expect(sub).toContainText("5 need you · 1 snoozed");
  const count = col.locator("button.ov-snoozed");
  await expect(count).toHaveText("1 snoozed");
  await expect(count).toHaveAttribute("aria-expanded", "false");
  await count.click();
  const asleep = col.locator(".ov-asleep");
  await expect(asleep).toHaveCount(1);
  await expect(asleep).toContainText("Which track for the trailer?");
  await expect(asleep.locator(".ov-back")).toHaveText("back 11:00");
  // an hour later it comes back by itself, with no reload
  await page.clock.fastForward(HOUR + 60_000);
  await expect(col.locator(".ov-need").first()).toContainText("Which track for the trailer?");
  await expect(head).toHaveText("6");
  await expect(count).toHaveCount(0);
  await expect(sub).not.toContainText("snoozed");
  expect(o.errors).toEqual([]);
});

test("a snooze never lasts past the item's expiry: a later time is cut to it, and says until it expires", async ({ page }) => {
  const { o, col } = await command(page);
  const first = col.locator(".ov-need").first();
  await first.locator("details.ov-snooze > summary").click();
  const at = first.getByLabel(/^Snooze "Which track for the trailer\?" until a date and time$/);
  // the picker itself stops at the expiry (Tue 1 Dec 09:00 local)
  await expect(at).toHaveAttribute("max", "2026-12-01T09:00");
  await expect(first.getByRole("button", { name: "Snooze", exact: true })).toBeDisabled();
  await at.fill("2026-12-05T09:00");
  await first.getByRole("button", { name: "Snooze", exact: true }).click();
  await col.locator("button.ov-snoozed").click();
  const asleep = col.locator(".ov-asleep");
  await expect(asleep.locator(".ov-back")).toHaveText("until it expires · Tue 1 09:00");
  // the expiry passes: it is back, not still hidden
  await page.clock.fastForward(24 * HOUR);
  await expect(col.locator(".ov-need", { hasText: "Which track for the trailer?" })).toHaveCount(1);
  await expect(col.locator("button.ov-snoozed")).toHaveCount(0);
  expect(o.errors).toEqual([]);
});

test("Wake puts a snoozed item back at once; a snooze is kept in this browser across a reload", async ({ page }) => {
  const { o, col, head } = await command(page);
  await col.locator(".ov-need").first().locator("details.ov-snooze > summary").click();
  await col.locator(".ov-need").first().getByRole("button", { name: "4 hours" }).click();
  await expect(head).toHaveText("5");
  await page.reload();
  await expect(col.locator(".ov-need").first()).toBeVisible();
  await expect(head).toHaveText("5");
  await col.locator("button.ov-snoozed").click();
  const wake = col.locator(".ov-asleep .ov-wake");
  await expect(wake).toHaveAttribute("aria-label", 'Wake: put "Which track for the trailer?" back in Needs you now');
  await expect(wake).toHaveAttribute("title", /Wake/);
  await wake.click();
  await expect(head).toHaveText("6");
  await expect(col.locator(".ov-asleep")).toHaveCount(0);
  await expect(col.locator(".ov-need").first()).toContainText("Which track for the trailer?");
  expect(await page.evaluate(() => localStorage.getItem("board.overview.snoozed"))).toBe("{}");
  expect(o.errors).toEqual([]);
});

test("the snooze controls each say what they do, and pass axe opened", async ({ page }) => {
  const { o, col } = await command(page);
  const first = col.locator(".ov-need").first();
  await first.locator("details.ov-snooze > summary").click();
  for (const el of await first.locator(".ov-snooze button, .ov-snooze input, .ov-snooze summary").all()) expect(await el.getAttribute("title")).toBeTruthy();
  await first.getByRole("button", { name: "1 hour" }).click();
  await col.locator("button.ov-snoozed").click();
  for (const el of await col.locator(".ov-snoozed, .ov-asleep button").all()) expect(await el.getAttribute("title")).toBeTruthy();
  await col.locator(".ov-need").first().locator("details.ov-snooze > summary").click();
  const axe = await new AxeBuilder({ page }).include("section.ov").analyze();
  expect(axe.violations.map((v) => v.id)).toEqual([]);
  expect(o.errors).toEqual([]);
});

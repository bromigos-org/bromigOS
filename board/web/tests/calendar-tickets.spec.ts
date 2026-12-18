// A ticket's due date on the Command Center's calendar opens the ticket itself, in the company's
// tracker (Plane, Linear), in a new tab (views/Overview.tsx's CalLine; docs/shift.md, "The Command
// Center on the Lab board"). From the command fixtures, which the service's own code made
// (tests/contract/overview.json): EX-12 and EX-13 carry their tracker address, the day's folded line
// carries none and stays a link to the company's room. Coming up lists today's lines the same way.
import { expect, test, type Page } from "@playwright/test";
import { open } from "./helpers";

/** The company's room the store's `open` names for each due line (lib/routes.ts routeHash). */
const ROOM = "#c/example-co/s/ses_aaaaaaaaaaaaaaaaaaaaaaa1t1";

test("a ticket's due date links to its ticket; a day's folded line does not", async ({ page }) => {
  await open(page, "command", "room/calendar");
  const ov = page.locator("section.ov");
  const due = ov.locator("a.ov-cal.ov-k-due", { hasText: "EX-12 due: Ship the settings page" }).first();
  await expect(due).toHaveAttribute("href", "https://tracker.example.com/example-co/browse/EX-12/");
  await expect(due).toHaveAttribute("target", "_blank");
  await expect(due).toHaveAttribute("rel", /noopener/);
  await expect(due).toHaveAttribute("title", /Opens EX-12 in the company's tracker/);
  // the signed-in person's own ticket links to its ticket too
  const mine = ov.locator("a.ov-cal.ov-yours", { hasText: "EX-13" }).first();
  await expect(mine).toHaveAttribute("href", "https://tracker.example.com/example-co/browse/EX-13/");
  // "23 tickets due" names many tickets: it has no single ticket to open, so it keeps the room
  const fold = ov.locator(".ov-cal.ov-k-due", { hasText: "23 tickets due" }).first();
  await expect(fold).toHaveAttribute("href", ROOM);
  await expect(fold).not.toHaveAttribute("target", "_blank");
});

// The fixture's day (generated_at) moved to a ticket's due day, so Coming up's "Today" lists it
async function onDay(page: Page, at: string) {
  await page.route("**/fixtures/command.json", async (route) => {
    const doc = await (await route.fetch()).json();
    doc.overview.generated_at = at;
    await route.fulfill({ json: doc });
  });
  await open(page, "command", "room");
  return page.locator("section.ov section[aria-label='Coming up'] .ov-today");
}

test("Coming up: a ticket due today links to its ticket", async ({ page }) => {
  const today = await onDay(page, "2026-12-02T08:00:00Z");   // EX-12's and EX-13's day, midnight on the tests' clock
  const due = today.locator("a.ov-cal.ov-k-due", { hasText: "EX-12 due: Ship the settings page" });
  await expect(due).toHaveAttribute("href", "https://tracker.example.com/example-co/browse/EX-12/");
  await expect(due).toHaveAttribute("target", "_blank");
  await expect(today.locator("a.ov-cal.ov-yours", { hasText: "EX-13" })).toHaveAttribute("href", "https://tracker.example.com/example-co/browse/EX-13/");
});

test("Coming up: a day's folded due dates keep the room", async ({ page }) => {
  const today = await onDay(page, "2026-12-03T08:00:00Z");   // the fold's day
  const fold = today.locator("a.ov-cal.ov-k-due", { hasText: "23 tickets due" });
  await expect(fold).toHaveAttribute("href", ROOM);
  await expect(fold).not.toHaveAttribute("target", "_blank");
});

test("a fresh ticket list says nothing of its age", async ({ page }) => {
  await open(page, "command", "room");
  await expect(page.locator("section.ov .gx-sub")).toBeVisible();
  await expect(page.locator(".ov-old-tickets")).toHaveCount(0);
});

test("an old ticket list says how old, in the head", async ({ page }) => {
  await page.route("**/fixtures/command.json", async (route) => {
    const doc = await (await route.fetch()).json();
    const list = { ...doc.overview.ticket_lists[0], synced_at: "2026-11-30T11:58:00Z", age: "6 hours", stale: true };
    // two projects of one company: one line, the older list's
    doc.overview.ticket_lists = [{ ...list, project: "OPS", synced_at: "2026-11-30T17:20:00Z", age: "40 minutes" }, list];
    await route.fulfill({ json: doc });
  });
  const o = await open(page, "command", "room");
  const line = page.locator(".ov-old-tickets");
  await expect(line).toHaveCount(1);
  await expect(line).toHaveText(/Example Co: tickets as of \d\d:\d\d, 6 hours old$/);
  await expect(line).toHaveAttribute("title", /Example Co's tickets \(EX\) last came from its tracker then/);
  expect(o.errors).toEqual([]);
});

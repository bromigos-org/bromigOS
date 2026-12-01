// A ticket's due date on the Command Center's calendar opens the ticket itself, in the company's
// tracker (Plane, Linear), in a new tab (views/Overview.tsx's CalLine; docs/shift.md, "The Command
// Center on the Lab board"). From the command fixtures, which the service's own code made
// (tests/contract/overview.json): EX-12 and EX-13 carry their tracker address, the day's folded line
// carries none and stays a link to the company's room.
import { expect, test } from "@playwright/test";
import { open } from "./helpers";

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
  await expect(fold).not.toHaveAttribute("href", /^https:/);
});

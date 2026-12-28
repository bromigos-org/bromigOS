// Mail rendering uses local component data in the fixture build.
import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { open } from "./helpers";

const MAIL = JSON.parse(readFileSync(new URL("./mail-preview.json", import.meta.url), "utf8"));

async function withMail(page: Page, mail: unknown) {
  await page.route("**/fixtures/command.json", async (route) => {
    const doc = await (await route.fetch()).json();
    doc.mailPreview = mail;
    await route.fulfill({ json: doc });
  });
}

test("the tab is there, beside Accounts", async ({ page }) => {
  await withMail(page, MAIL);
  await open(page, "command", "room");
  const tab = page.locator("section.ov .sh-tab", { hasText: "Mail" });
  await expect(tab).toHaveAttribute("href", "#room/mail");
});

test("the inbox, the action history and the decision log, every company in each", async ({ page }) => {
  await withMail(page, MAIL);
  const o = await open(page, "command", "room/mail");
  const ml = page.locator("section.ov .ml");
  const inbox = ml.locator("section[aria-label='Inbox']");
  await expect(inbox.locator(".ml-item")).toHaveCount(2);
  await expect(inbox).toContainText("A follow-up to send");
  await expect(inbox).toContainText("Make this a filter?");
  await expect(inbox).toContainText("bromigos mail send r-512 --company example-co");
  const history = ml.locator("section[aria-label='Action history']");
  await expect(history.locator(".ml-item")).toHaveCount(5);
  await expect(history).toContainText("Archived");
  await expect(history).toContainText("Example Labs");
  await expect(history).toContainText("Would have: marked read");
  const log = ml.locator("section[aria-label='Decision log']");
  await expect(log.locator(".ml-item")).toHaveCount(2);
  await expect(log).toContainText("Decided: Make the filter");
  await expect(log).toContainText("Decided: Send · sent");
  expect(o.errors).toEqual([]);
});

test("the chain: from the mail to its ticket, session and pull request", async ({ page }) => {
  await withMail(page, MAIL);
  await open(page, "command", "room/mail");
  const item = page.locator("section[aria-label='Action history'] .ml-item", { hasText: "a customer asked for a bigger export limit" });
  const chain = item.locator("ol.ch");
  await expect(chain).toHaveAttribute("aria-label", "From this mail to the work it led to");
  await expect(chain.locator(".ch-step")).toHaveText(["Mail", /EX-31/, /GS-77/, "example-co/app#412", "Merged"]);
  await expect(chain.locator("a.ch-ticket")).toHaveAttribute("href", "https://tracker.example.com/example-co/browse/EX-31/");
  await expect(chain.locator("a.ch-session")).toHaveAttribute("href", "#c/example-co/s/ses_01hzx0000000000000000000a4");
  await expect(chain.locator("a.ch-pull")).toHaveAttribute("href", "https://github.com/example-co/app/pull/412");
  // a send's chain starts at its thread in Gmail
  const send = page.locator("section[aria-label='Inbox'] .ml-item", { hasText: "A follow-up to send" });
  await expect(send.locator("a.ch-mail")).toHaveAttribute("href", "https://mail.google.com/mail/u/0/#all/18c2f0a1b2c3d4e5");
  await expect(send.locator(".ch-step")).toHaveText(["Mail", /EX-29/]);
});

test("narrowed to one company, only its mail", async ({ page }) => {
  await withMail(page, MAIL);
  await open(page, "command", "room/mail");
  await page.locator("section.ov .ov-cochip", { hasText: "Example Labs" }).click();
  await expect(page.locator("section[aria-label='Inbox'] .ml-item")).toHaveCount(0);
  await expect(page.locator("section[aria-label='Action history'] .ml-item")).toHaveCount(1);
});

test("mail is unavailable without a data source", async ({ page }) => {
  await withMail(page, undefined);
  const o = await open(page, "command", "room/mail");
  await expect(page.getByRole("status").filter({ hasText: "Mail data is unavailable" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Inbox", exact: true })).toHaveCount(0);
  expect(o.errors).toEqual([]);
});

test("mail is unavailable for a company missing from a partial fixture", async ({ page }) => {
  await withMail(page, { ...MAIL, companies: [MAIL.companies[0]] });
  await open(page, "command", "room/mail");
  await expect(page.getByRole("status").filter({ hasText: "Mail data is unavailable for Example Labs" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Inbox", exact: true })).toContainText("A follow-up to send");
  await page.locator("section.ov .ov-cochip", { hasText: "Example Labs" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Mail data is unavailable for Example Labs" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Inbox", exact: true })).toHaveCount(0);
});

// What a ticket's page says about Stop (views/Session.tsx, issue #300): what Stop does and how to
// stop the ghost, only when the session store offers a usable Stop for that ticket (its control
// capability, available or elsewhere, with a place to do it). A ticket's issue link proves nothing:
// a working ticket with one and no Stop says nothing about Stop and never tells anyone to take
// `agent-ready` off. From the shift fixture (tests/contract/shift.json, scripts/make-shift-contract.py).
import { expect, test } from "@playwright/test";
import { open } from "./helpers";

const STOP_WORDS = /Stop ends|doesn't start again by itself|Stop it in/;

test("a working ticket with an issue link and no usable Stop: no Stop words, no agent-ready", async ({ page }) => {
  const o = await open(page, "shift", "c/example-co/s/GS-235");
  const tp = page.locator("section.tp");
  await expect(tp.locator(".tp-title")).toHaveText("Tidy the widget docs");
  await expect(tp.locator(".tp-chip")).toHaveText("At work");
  // it does link its ticket: the issue link is there, and still no Stop
  await expect(tp.getByRole("link", { name: /Ticket app#236/ })).toHaveAttribute("href", "https://github.com/example-co/app/issues/236");
  await expect(tp.getByRole("region", { name: "Stop", exact: true })).toHaveCount(0);
  const text = await tp.innerText();
  expect(text).not.toMatch(STOP_WORDS);
  expect(text).not.toMatch(/agent-ready/);
  expect(o.errors).toEqual([]);
});

test("a ticket where the store offers Stop: what it does, and where to do it", async ({ page }) => {
  const o = await open(page, "shift", "c/example-co/s/GS-226");
  const stop = page.locator("section.tp").getByRole("region", { name: "Stop", exact: true });
  await expect(stop).toContainText(
    "Stop ends REDLINE's run now. Its work goes to the checks and the reviewer, and the ticket doesn't start again by itself.",
  );
  // how, in the store's own words, and the place it names
  await expect(stop).toContainText("take agent-ready off to stop");
  const link = stop.getByRole("link", { name: "Stop it in GitHub ↗" });
  await expect(link).toHaveAttribute("href", "https://github.com/example-co/app/issues/211");
  await expect(link).toHaveAttribute("title", /.+/);
  expect(o.errors).toEqual([]);
  expect(await o.csp()).toEqual([]);
});

test("Stop done in a place only a desktop opens: the words, the store's sentence, no link", async ({ page }) => {
  await open(page, "shift", "c/example-co/s/GS-233");
  const stop = page.locator("section.tp").getByRole("region", { name: "Stop", exact: true });
  await expect(stop).toContainText("Stop ends");
  await expect(stop).toContainText("Stop it in BRODEC (signed).");
  await expect(stop.getByRole("link")).toHaveCount(0);
});

test("a finished ticket has no run to stop: no Stop words", async ({ page }) => {
  await open(page, "shift", "c/example-co/s/GS-214");
  const tp = page.locator("section.tp");
  await expect(tp.locator(".tp-title")).toBeVisible();
  await expect(tp.getByRole("region", { name: "Stop", exact: true })).toHaveCount(0);
  expect(await tp.innerText()).not.toMatch(STOP_WORDS);
});

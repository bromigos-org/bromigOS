// Going on now's Stop on the Lab board (views/Overview.tsx NowLine; bromigOS#506): a run whose store
// names where it is stopped (tests/contract/now-stop.json, the stop the service's own code keeps of
// the store's control capability, board/tests/test_overview_stop.py) has a round icon button that
// opens that place; a run that names none has no button. The board opens the place, never stops a run.
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { open } from "./helpers";

const STOP = JSON.parse(readFileSync(new URL("./contract/now-stop.json", import.meta.url), "utf8")) as { row: { open: string; say: string } };

test("a run with a Stop place: a round icon button that opens it; the others have none", async ({ page }) => {
  const o = await open(page, "command", "room");
  const col = page.locator("section.ov .gx-col", { hasText: "Going on now" });
  await expect(col.locator(".ov-now")).toHaveCount(3);
  const stop = col.getByRole("link", { name: "Open stop controls", exact: true });
  await expect(stop).toHaveCount(1);
  // on the line of the run the store named it for, and on no other
  const row = col.locator(".ov-nowrow");
  await expect(row).toHaveCount(1);
  await expect(row.locator(".ov-now")).toContainText("Fix the checkout redirect");
  await expect(row.locator(".ov-stop")).toHaveCount(1);
  for (const title of ["Shift doctor", "Shift window: week calendar"])
    await expect(col.locator("li", { hasText: title }).locator(".ov-stop")).toHaveCount(0);
  // it opens the store's place, in a new tab, and is an icon with its name and a matching hint
  await expect(stop).toHaveAttribute("href", STOP.row.open);
  await expect(stop).toHaveAttribute("target", "_blank");
  await expect(stop).toHaveAttribute("title", /^Open stop controls: /);
  await expect(stop).toHaveAttribute("title", new RegExp(STOP.row.say.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  await expect(stop).toHaveText("");
  await expect(stop.locator("svg use")).toHaveAttribute("href", /#i-stop$/);
  // round: as wide as it is tall, with a pill's corners
  const box = (await stop.boundingBox())!;
  expect(Math.abs(box.width - box.height)).toBeLessThanOrEqual(1);
  // the line itself still opens its company's room
  await expect(row.locator("a.ov-now")).toHaveAttribute("href", /^#c\/example-labs\//);
  const axe = await new AxeBuilder({ page }).include("section.ov .gx-col[aria-label='Going on now']").analyze();
  expect(axe.violations).toEqual([]);
  expect(o.errors).toEqual([]);
});

test("a Stop address that isn't a web address opens nothing: no button", async ({ page }) => {
  // command-odd: the Shift doctor's run (GS-5) has a javascript: stop; GS-31 keeps the web address the store named for it
  const o = await open(page, "command-odd", "room");
  const col = page.locator("section.ov .gx-col", { hasText: "Going on now" });
  await expect(col.locator("li", { hasText: "Shift doctor" }).locator(".ov-stop")).toHaveCount(0);
  await expect(col.locator(".ov-stop")).toHaveCount(1);
  const kept = col.locator("li", { hasText: "Fix the checkout redirect" }).getByRole("link", { name: "Open stop controls", exact: true });
  await expect(kept).toHaveAttribute("href", STOP.row.open);
  for (const a of await col.locator("a").all()) expect(await a.getAttribute("href")).not.toMatch(/^javascript:/i);
  expect(o.errors).toEqual([]);
});

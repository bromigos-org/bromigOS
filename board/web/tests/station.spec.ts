// The station (#room/station): every company's ghosts at their work, one deck each, drawn from the
// Command Center's answer under the board's Content-Security-Policy. Each ghost stands at its
// phase's place with its own portrait over its head, a ghost opens its session's own page, a room
// lists what goes on there, a store that can't be read stands still and says so, the store's words
// are only ever text, the strip under each deck says it all in words (readable on a phone), and
// "Show me today" plays the day back. The sample data says it is sample data.
import { expect, test, type Page } from "@playwright/test";
import { open } from "./helpers";
import { PATIENCE } from "./patience";

async function station(page: Page, fixture: string) {
  await page.clock.install({ time: new Date("2026-11-30T18:00:00Z") });
  await page.clock.resume();
  const h = await open(page, fixture, "room/station");
  await expect(page.locator(".stn-deck .post.st .station").first()).toBeVisible({ timeout: 30_000 * PATIENCE });
  return h;
}
const deck = (page: Page, name: string) => page.locator(".stn-deck", { has: page.locator(".stn-plate h3", { hasText: name }) });
const ghost = (page: Page, co: string, callsign: string) => deck(page, co).locator(`.hit.fig[title^="${callsign}:"]`);

test("every company's deck, its ghosts at their work, labelled sample data", async ({ page }) => {
  const { errors, csp } = await station(page, "station");
  await expect(page.locator(".stn-deck")).toHaveCount(2);
  await expect(page.locator(".stn-plate h3")).toHaveText(["Example Co", "Night Block"]);
  await expect(page.locator(".stn-bar .stn-sample")).toHaveText("Sample data");
  await expect(page.locator(".stn-sampletag")).toHaveCount(2);
  const co = deck(page, "Example Co");
  // each ghost at its phase's place, with its own portrait over its head
  await expect(ghost(page, "Example Co", "Designer · Diego")).toHaveAttribute("title", /^Designer · Diego: working at the workshop bench\. “Calendar: drag a job to another day” \(GS-301\)\./);
  await expect(ghost(page, "Example Co", "Builder · Max")).toHaveAttribute("title", /^Builder · Max: working at the server rack\./);
  await expect(ghost(page, "Example Co", "Tester · Tess")).toHaveAttribute("title", /^Tester · Tess: standing by at the hologram table\./);
  await expect(ghost(page, "Example Co", "Planner · Owen")).toHaveAttribute("title", /^Planner · Owen: working at the landing pad\./);
  await expect(ghost(page, "Example Co", "Lead · VECTOR")).toHaveAttribute("title", /^Lead · VECTOR: working at the lead's console\./);
  await expect(ghost(page, "Example Co", "Reviewer · Ruth")).toHaveAttribute("title", /^Reviewer · Ruth: waiting for you at the comms booth\./);
  await expect(ghost(page, "Example Co", "Scout · Skye")).toHaveAttribute("title", /^Scout · Skye: stuck at the workshop bench\./);
  await expect(ghost(page, "Example Co", "Security · Kai")).toHaveAttribute("title", /^Security · Kai: at the junction\..*doesn't know/);
  await expect(ghost(page, "Example Co", "Analyst · Nate")).toHaveAttribute("title", /^Analyst · Nate: resting/);
  // every ghost wears a badge: its portrait, or its job's mark until the portrait is painted (never "a ghost");
  // every ghost of the cast has its portrait now
  await expect(co.locator(".act .badge img, .act .badge.job")).toHaveCount(12);
  await expect(co.locator('.act .badge img[src="/ghosts/vector-128.webp"]')).toHaveCount(1);
  await expect(co.locator('.act .badge img[src="/ghosts/designer-128.webp"]')).not.toHaveCount(0);
  await expect(co.locator(".act .badge.job")).toHaveCount(0);
  await expect(co.locator(".act svg.ring.ask:not([hidden])")).toHaveCount(1);
  await expect(co.locator(".act svg.ring.stuck:not([hidden])")).toHaveCount(1);
  await expect(co.locator(".act svg.ring.unknown:not([hidden])")).toHaveCount(1);
  // the room's light: the print shop is red for the failed run, the plates wear what happens there
  await expect(co.locator(".sign.stuck")).not.toHaveCount(0);
  // the only words on the picture are the rooms' names (a ghost's name shows only when pointed at)
  const words = await co.locator(".station .sign-name").allTextContents();
  expect(words.sort()).toEqual(["Control room", "Galley", "Greenhouse", "Print shop", "Quarters", "Workshop", "landing pad"].sort());
  await expect(co.locator(".act .tag").first()).toBeHidden();
  await ghost(page, "Example Co", "Designer · Diego").focus();
  await expect(co.locator(".act.named .tag")).toHaveText("Designer · Diego");
  // the strip says the same in words
  await expect(co.locator(".stn-strip")).toContainText("Designer · Diego");
  await expect(co.locator(".stn-strip")).toContainText("working at the workshop bench");
  await expect(co.locator(".stn-strip")).toContainText("its last run failed");
  expect(errors).toEqual([]);
  expect(await csp()).toEqual([]);
});

test("pressing a ghost opens its session's page; pressing a room lists what goes on there and the jobs that run there", async ({ page }) => {
  await station(page, "station");
  const co = deck(page, "Example Co");
  // (from the keyboard: ghosts stand close together, and each is a button)
  await ghost(page, "Example Co", "Builder · Max").focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#c\/example-co\/s\/ses_e0{22}12a$/);
  await page.goBack();
  await expect(co.locator(".post.st .station")).toBeVisible({ timeout: 30_000 * PATIENCE });
  await co.locator('.hit.room[title^="The print shop"]').focus();
  await page.keyboard.press("Enter");
  const panel = co.locator(".stn-panel");
  await expect(panel).toContainText("Print shop");
  await expect(panel).toContainText("Competitor watch failed");
  await expect(panel).toContainText("Jobs that run here");
  await expect(panel).toContainText("Mission Control");
  await co.locator('.hit.room[title^="The control room"]').focus();
  await page.keyboard.press("Enter");
  await expect(panel).toContainText("Checkout: the redirect after paying");
  await expect(panel.locator('a[href^="#c/example-co/s/"]')).not.toHaveCount(0);
});

test("a store that can't be read: its deck stands still as it last was, and says so", async ({ page }) => {
  await station(page, "station-down");
  const nb = deck(page, "Night Block");
  await expect(nb.locator(".stn-frozen")).toContainText("Night Block's store isn't answering");
  await expect(nb.locator(".post.st.frozen")).toHaveCount(1);
  await expect(deck(page, "Example Co").locator(".post.st.frozen")).toHaveCount(0);
  const feet = () => nb.locator(".act").evaluateAll((all) => all.map((e) => `${(e as HTMLElement).style.left},${(e as HTMLElement).style.top}`));
  const before = await feet();
  await page.waitForTimeout(1500);
  expect(await feet()).toEqual(before);
  // nothing plays on a frozen deck
  expect(await nb.locator("video.pod.on").count()).toBe(0);
});

test("the store's words are only text; a phase, a ghost and a card the page doesn't know aren't put in a room", async ({ page }) => {
  const { errors, csp } = await station(page, "station-odd");
  await expect(page.locator("img[src='x']")).toHaveCount(0);
  const co = deck(page, "Example Co");
  await expect(co.locator(".hit.fig[title*='<img src=x']")).toHaveCount(1);
  await expect(co.locator(".hit.fig[title*='<img src=x']")).toHaveAttribute("title", /at the junction/);
  // a ghost id that is no id is never part of an address, and a ghost off the roster is a plain mark
  const srcs = await page.locator(".act img").evaluateAll((all) => all.map((i) => (i as HTMLImageElement).getAttribute("src") ?? ""));
  expect(srcs.filter((s) => s.includes(".."))).toEqual([]);
  await expect(co.locator(".act .badge.plain")).not.toHaveCount(0);
  expect(errors).toEqual([]);
  expect(await csp()).toEqual([]);
});

test("show me today: the same decks played back through the day", async ({ page }) => {
  await station(page, "station");
  await page.getByRole("button", { name: "Show me today" }).click();
  const bar = page.locator(".stn-replay");
  await expect(bar).toBeVisible();
  await expect(bar).toContainText("Played back from");
  await page.getByRole("button", { name: "Pause" }).click();
  const slider = bar.locator("input[type=range]");
  await slider.fill(String(Date.parse("2026-11-30T10:35:00Z")));   // 02:35 here: the parser fix was going out
  await expect(page.locator(".stn-state")).toContainText("Replay of today: 02:35");
  await expect(page.locator(".stn-bar .stn-sample")).toHaveText("Sample data");
  await expect(ghost(page, "Example Co", "Tester · Tess")).toHaveAttribute("title", /landing pad/);
  await page.getByRole("button", { name: "Back to live" }).click();
  await expect(ghost(page, "Example Co", "Tester · Tess")).toHaveAttribute("title", /hologram table/);
});

test("on a phone: the strip says who is where, and a deck zooms in", async ({ page }, info) => {
  test.skip(info.project.name !== "phone", "the phone's width");
  await station(page, "station");
  const co = deck(page, "Example Co");
  const row = co.locator(".stn-who", { hasText: "Designer · Diego" });
  await expect(row).toBeVisible();
  const box = await row.boundingBox();
  expect(box!.width).toBeGreaterThan(300);
  await co.getByRole("button", { name: "Zoom" }).click();
  const w = await co.locator(".post.st .station").evaluate((e) => e.getBoundingClientRect().width);
  expect(w).toBeGreaterThan(700);
  // the page itself never scrolls sideways
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

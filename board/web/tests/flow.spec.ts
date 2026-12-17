// Flow (#room/flow; components/Flow.tsx; docs/shift.md, "Flow"), from the command fixtures the
// service's own code made (tests/contract/overview.json, its flow_line from bromigos_homelab.flowline):
// every company's line with its stations, each piece of work a train at the station it reached with
// its checks' ring, the stopped work on the siding, the Actions runs going now with their jobs, the
// week and the runners. Links only to the board's own pages and to GitHub; nothing moves under
// reduced motion; what the service must not send is never shown as given.
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { open } from "./helpers";

test("the merge line opens a repository's runs and keeps session and GitHub links separate", async ({ page }) => {
  await open(page, "command", "room/flow");
  const line = page.getByRole("region", { name: "The merge line" });
  await expect(line).toBeVisible();
  await expect(line.locator(".ml-free span")).toHaveCount(1);
  await expect(line).toContainText("Pending · 1/2");
  await expect(line).toContainText("Unit tests failed; failing: test_export_menu");
  await expect(line.locator("a.ml-body", { hasText: "Retry the upload" })).toHaveAttribute("href", "#c/example-co/s/ses_aaaaaaaaaaaaaaaaaaaaaaaba7");
  await expect(line.locator('a[href="https://github.com/example-co/app/pull/51"]')).toBeVisible();
  const repo = line.getByRole("button", { name: /app main/ });
  await expect(line.locator(".ml-run")).toHaveCount(0);
  await repo.click();
  await expect(repo).toHaveAttribute("aria-expanded", "true");
  const run = line.locator(".ml-run", { hasText: "Unit tests" });
  await expect(run).toContainText("Runner wait 2 min");
  await expect(run).toContainText("Run time 16 min");
  await repo.click();
  await expect(line.locator(".ml-run")).toHaveCount(0);
});

test("the line: every company, eight stations, a train for each piece of work", async ({ page }) => {
  const o = await open(page, "command", "room/flow");
  const fl = page.locator("div.fl");
  await expect(page.locator("nav [aria-current='page']", { hasText: "Flow" })).toBeVisible();
  const lines = fl.locator(".fl-line");
  await expect(lines).toHaveCount(2);
  await expect(lines.first().locator(".fl-stop")).toHaveCount(8);
  for (const s of ["Queued", "Picked up", "Coding", "Checks", "Review", "Merge", "Pin", "Live"]) await expect(lines.first().locator(".fl-label", { hasText: s })).toBeVisible();
  // Example Labs' ghost has its checks running: the train is at Checks with its ring, and opens its page
  const labs = fl.locator(".fl-line", { hasText: "Example Labs" });
  await expect(labs.locator(".fl-stop.fl-checks .fl-count")).toHaveText("1");
  // the numbers agree: the station's work and the runs for it; a run no ghost on the line opened is said apart
  await expect(labs.locator(".fl-stop.fl-checks")).toHaveAttribute("title", /1 Actions runs going for work on this line$/);
  await expect(labs.locator(".fl-line-head")).toContainText("1 of 1 runs for this work");
  await expect(fl.locator(".fl-line", { hasText: "Example Co" }).locator(".fl-line-head")).toContainText("0 of 1 runs for this work");
  const train = labs.locator(".fl-train", { has: page.locator(".fl-ring") }).first();
  await expect(train).toHaveAttribute("href", "#c/example-labs/s/ses_aaaaaaaaaaaaaaaaaaaaaaaa3b");
  await expect(train).toHaveAttribute("title", /checks running: 2 of 4 jobs, 14 of 25 steps/);
  await expect(train).not.toHaveAttribute("title", /GS-\d+/);
  // the merged change waits for the lab's pin, the week's done work is Live
  await expect(labs.locator(".fl-stop.fl-pin .fl-count")).toHaveText("1");
  await expect(labs.locator(".fl-stop.fl-live .fl-count")).toHaveText("1");
  // Example Co's stuck work and its question wait beside the line, not on it
  const co = fl.locator(".fl-line", { hasText: "Example Co" });
  await expect(co.locator(".fl-siding-label")).toHaveText(/2 stopped/);
  await expect(co.locator(".fl-side")).toHaveCount(2);
  // every hoverable says what it is
  for (const el of await fl.locator(".fl-stop, .fl-train, .fl-side, .fl-job, .fl-runner").all()) await expect(el).toHaveAttribute("title", /\S/);
  expect(o.errors).toEqual([]);
  expect(await o.csp()).toEqual([]);
});

test("the checks: each run going now, its jobs, links to the pull request and the run on GitHub", async ({ page }) => {
  await open(page, "command", "room/flow");
  const runs = page.locator(".fl-checks .fl-run");
  await expect(runs).toHaveCount(2);
  const pr = runs.filter({ hasText: "game #88" });
  await expect(pr.locator(".fl-job")).toHaveCount(4);
  await expect(pr.locator(".fl-job.fl-passed")).toHaveCount(2);
  await expect(pr.locator(".fl-job.fl-running")).toHaveCount(1);
  await expect(pr.locator("a[href='https://github.com/example-labs/game/pull/88']")).toBeVisible();
  await expect(pr.locator("a[href='https://github.com/example-labs/game/actions/runs/9001']")).toBeVisible();
  // a run no ghost started says what it is, and waits for a runner
  const deploy = runs.filter({ hasText: "Deploy the site" });
  await expect(deploy.locator(".fl-job.fl-queued")).toHaveText(/waiting/);
  // the runners and the week
  await expect(page.locator(".fl-runner", { hasText: "example-agents" })).toHaveAttribute("title", /2 running of 3, 1 waiting/);
  await expect(page.locator(".fl-week .fl-chart canvas")).toBeVisible();
});

test("a company chip narrows the line; the page has no accessibility violations", async ({ page }) => {
  await open(page, "command", "room/flow");
  await page.locator("button.ov-cochip", { hasText: "Example Labs" }).click();
  await expect(page.locator(".ml")).toHaveCount(0);
  await expect(page.locator(".fl-line")).toHaveCount(1);
  await expect(page.locator(".fl-line")).toContainText("Example Labs");
  const axe = await new AxeBuilder({ page }).include("div.fl").analyze();
  expect(axe.violations.map((v) => v.id)).toEqual([]);
});

test("reduced motion: nothing moves", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await open(page, "command", "room/flow");
  await expect(page.locator(".fl-train").first()).toBeVisible();
  const moving = await page.evaluate(() => [...document.querySelectorAll("div.fl *")].filter((e) => {
    const s = getComputedStyle(e);
    return (s.animationName !== "none" && s.animationPlayState === "running") || (s.transitionDuration.split(",").some((d) => parseFloat(d) > 0) && s.transitionProperty !== "none");
  }).length);
  expect(moving).toBe(0);
});

test("what the service must not send is never shown as given", async ({ page }) => {
  const o = await open(page, "command-odd", "room/flow");
  const fl = page.locator("div.fl");
  await expect(fl.locator(".fl-line")).toHaveCount(2);
  await expect(fl).not.toContainText("A company the store didn't list");
  await expect(fl.locator("img[src='x']")).toHaveCount(0);
  await expect(fl.locator("a[href^='javascript:']")).toHaveCount(0);
  await expect(fl.locator("a[href*='evil.example.com']")).toHaveCount(0);
  await expect(fl.locator(".ml a[href^='#c/night-block/']")).toHaveCount(0);
  expect(o.errors).toEqual([]);
});

test("a store never read says so, and draws no line", async ({ page }) => {
  await open(page, "command-never", "room/flow");
  await expect(page.locator(".fl-line")).toHaveCount(0);
});

test("every stack stays inside its card: three faces at most, then a chip that names the rest", async ({ page }) => {
  await open(page, "command", "room/flow");
  await expect(page.locator(".fl-train").first()).toBeVisible();
  const out = await page.evaluate(() => [...document.querySelectorAll(".fl-line")].flatMap((line) => {
    const box = line.getBoundingClientRect();
    return [...line.querySelectorAll(".fl-train")].map((t) => t.getBoundingClientRect())
      .filter((r) => r.left < box.left - 0.5 || r.right > box.right + 0.5).map((r) => `${r.left}-${r.right} outside ${box.left}-${box.right}`);
  }));
  expect(out).toEqual([]);
});

test("a long stack: three faces, then +N naming the rest, inside the card at the line's end", async ({ page }) => {
  await open(page, "command-busy", "room/flow");
  const co = page.locator(".fl-line", { hasText: "Example Co" });
  await expect(co.locator(".fl-stop.fl-live .fl-count")).toHaveText("7");
  const more = co.locator(".fl-train.fl-more");
  await expect(more).toHaveText("+4");
  await expect(more).toHaveAttribute("title", /^4 more at Live: Shipped change 4.*; Shipped change 7/);
  const [line, chip] = [await co.boundingBox(), await more.boundingBox()];
  expect(chip!.x + chip!.width).toBeLessThanOrEqual(line!.x + line!.width);
  await expect(co.locator(".fl-train:not(.fl-more)")).toHaveCount(3 + (await co.locator(".fl-stop:not(.fl-live) .fl-count").allTextContents()).reduce((a, n) => a + Math.min(3, Number(n)), 0));
});

// Home's smart plugs tile (bromigOS#875): read-only, marked planned, listing the smart plugs the
// server reports (none yet: nothing on the server reads them), with a Hard Power Cycle button
// drawn on it that sends nothing.
import { expect, test } from "@playwright/test";
import { open } from "./helpers";

for (const fixture of ["healthy", "lab", "needs-you"])
  test(`${fixture}: the smart plugs tile, planned, with Hard Power Cycle drawn and off`, async ({ page }) => {
    await open(page, fixture, "home");
    const tile = page.locator(".hm-plugs");
    await expect(tile).toHaveCount(1);
    await expect(tile.locator(".ph")).toContainText("SMART PLUGS · 0");
    await expect(tile.locator(".pl")).toHaveCount(1);
    await expect(tile.getByRole("listitem")).toHaveCount(0);
    await expect(tile).toContainText("No smart plug is read yet");
    const cycle = tile.getByRole("button", { name: "Hard Power Cycle" });
    await expect(cycle).toBeVisible();
    await expect(cycle).toBeDisabled();
    await expect(cycle).toHaveAttribute("title", /Planned: it sends nothing yet/);
  });

test("the button sends nothing to the server", async ({ page }) => {
  await open(page, "healthy", "home");
  const asked: string[] = [];
  page.on("request", (r) => { if (r.method() !== "GET") asked.push(`${r.method()} ${r.url()}`); });
  await page.locator(".hm-plugs").getByRole("button", { name: "Hard Power Cycle" }).click({ force: true });
  await page.waitForTimeout(300);
  expect(asked).toEqual([]);
});

test("first run: the tile is there too", async ({ page }) => {
  await open(page, "setup", "home");
  await expect(page.locator(".hm-plugs").getByRole("button", { name: "Hard Power Cycle" })).toBeDisabled();
});

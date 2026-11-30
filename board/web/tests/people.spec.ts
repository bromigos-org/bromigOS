// People › Ways in (and Settings › Sign-in, the same): the browsers signed in to the board (the
// service's own list) with the account each signed in with and its role, signing one out, and the
// two ways another one gets in: a Bromigos account, or a one-time code made where the board runs.
// Household stays planned.
import { expect, test } from "@playwright/test";
import { open } from "./helpers";
import { copy, openReal, real, Service, whole } from "./service";

const rows = ".pp-browsers li";

test("Ways in: how you are signed in, and each signed-in browser", async ({ page }) => {
  await open(page, "healthy", "people/ways");
  await expect(page.locator(".sh-crumb")).toHaveText(/People › Ways in$/);
  await expect(page.locator(".pp-me")).toContainText("Signed in with a one-time code on Firefox on Linux");
  await expect(page.locator(".pp-me")).toContainText("Owner");
  await expect(page.locator(".pp-list .gcount")).toHaveText("2");
  await expect(page.locator(rows)).toHaveCount(2);
  // this browser first, said to be this one
  await expect(page.locator(rows).first()).toContainText("Firefox on Linux");
  await expect(page.locator(rows).first()).toContainText("this browser");
  await expect(page.locator(rows).nth(1)).toContainText("Safari on a Mac");
  await expect(page.locator(rows).nth(1)).toContainText("last used 2 days ago");
});

test("signing another browser out takes it off the list, and says so", async ({ page }) => {
  await open(page, "healthy", "people/ways");
  await page.getByRole("button", { name: "Sign out Safari on a Mac" }).click();
  await expect(page.locator(rows)).toHaveCount(1);
  await expect(page.locator(".pp-list [role=status]")).toHaveText("Safari on a Mac is signed out.");
  await expect(page.locator(".pp-list .gcount")).toHaveText("1");
});

test("signing this browser out goes back to the door", async ({ page }) => {
  await open(page, "healthy", "people/ways");
  await page.getByRole("button", { name: "Sign this browser out" }).click();
  await expect(page.locator(".sh-crumb")).toHaveText(/The door$/);
});

test("the ways another browser gets in: the account, and the code made where the board runs", async ({ page }) => {
  await open(page, "healthy", "people/ways");
  const steps = page.locator(".pp-new");
  await expect(steps.locator("ol li")).toHaveCount(2);
  await expect(steps).toContainText("myserver.local");
  // a server with no members listed: the account way says how it's turned on
  await expect(steps.locator("ol li").nth(0)).toContainText("Not set up here");
  await expect(steps.locator("ol li").nth(1)).toContainText("sudo bromigos server board code");
  // approving from BRODEC isn't built: marked planned
  await expect(steps.locator(".gc-planned")).toContainText("planned");
  // the one thing to press is copying the command
  await expect(steps.getByRole("button")).toHaveCount(1);
  await expect(steps.getByRole("button", { name: "Copy the command" })).toBeVisible();
});

test("on a cluster, signed in with an account as a member: the face, the callsign, the role and kubectl", async ({ page }) => {
  await open(page, "member", "people/ways");
  await expect(page.locator(".pp-me h2")).toHaveText("SPARROW");
  await expect(page.locator(".pp-me")).toContainText("Signed in with your Bromigos account");
  await expect(page.locator(".pp-me")).toContainText("Member");
  await expect(page.locator(rows).first()).toContainText("SPARROW");
  await expect(page.locator(rows).first()).toContainText("Account");
  await expect(page.locator(".pp-new")).toContainText("kubectl -n board exec deploy/board -- bromigos-board code");
  await expect(page.locator(".pp-new ol li").nth(0)).toContainText("Sign in with Bromigos");
  // a member doesn't get the command that lists everyone
  await expect(page.locator(".pp-list .gcmd")).toHaveCount(0);
  await expect(page.locator(".menu.um > summary")).toContainText("SPARROW");
});

test("Settings › Sign-in is the same list", async ({ page }) => {
  await open(page, "healthy", "settings/signin");
  await expect(page.locator(".sh-crumb")).toHaveText(/Settings › Sign-in$/);
  await expect(page.locator(rows)).toHaveCount(2);
  await page.getByRole("button", { name: "Sign out Safari on a Mac" }).click();
  await expect(page.locator(rows)).toHaveCount(1);
});

test("Household is planned, and shows no made-up person", async ({ page }) => {
  await open(page, "healthy", "people");
  await expect(page.locator(".stub")).toContainText("People › Household");
  await expect(page.locator(".stub .pl")).toHaveCount(1);
  await expect(page.locator(rows)).toHaveCount(0);
});

test.describe("the real client, the service's real answers", () => {
  test.beforeEach(({}, info) => test.skip(info.project.name !== "desktop", "the contract is the same at every width"));

  test("the real session: its one browser, and the list read again when the tab is opened", async ({ page }) => {
    const s = new Service();
    const w = await openReal(page, s, "home");
    const before = s.count("/api/session");
    await page.getByRole("link", { name: "People", exact: true }).click();
    await page.getByRole("link", { name: "Ways in" }).click();
    await expect(page.locator(rows)).toHaveCount(1);
    await expect(page.locator(rows).first()).toContainText(real.http.session_signed_in.body.browsers[0].name);
    await expect.poll(() => s.count("/api/session")).toBeGreaterThan(before);
    expect(s.seen.filter((x) => x.method !== "GET")).toEqual([]);
    await whole(page, w, "ways in");
  });

  test("signing another browser out: the service's DELETE, with its header, and its new list", async ({ page }) => {
    const s = new Service();
    const mine = copy(real.http.session_signed_in.body.browsers[0]);
    s.browsers = [mine, { ...mine, id: "00000000000000a2", name: "Safari on a Mac", current: false, last_seen_at: mine.last_seen_at - 3 * 86_400_000 }];
    await openReal(page, s, "people/ways");
    await expect(page.locator(rows)).toHaveCount(2);
    await page.getByRole("button", { name: "Sign out Safari on a Mac" }).click();
    await expect(page.locator(rows)).toHaveCount(1);
    const del = s.seen.filter((x) => x.method === "DELETE");
    expect(del.map((x) => x.path)).toEqual(["/api/session/00000000000000a2"]);
    expect(del[0].headers["x-bromigos-board"]).toBe("1");
    expect(del[0].headers["content-type"]).toMatch(/^application\/json/);
  });

  test("a browser that was signed out elsewhere already: the server's words, and the list read again", async ({ page }) => {
    const s = new Service();
    const mine = copy(real.http.session_signed_in.body.browsers[0]);
    s.browsers = [mine, { ...mine, id: "00000000000000a2", name: "Safari on a Mac", current: false }];
    await openReal(page, s, "people/ways", { quiet: /404/ });
    await expect(page.locator(rows)).toHaveCount(2);
    s.browsers = [mine]; // it signed out by itself meanwhile
    await page.getByRole("button", { name: "Sign out Safari on a Mac" }).click();
    await expect(page.locator(".pp-list [role=status]")).toHaveText(real.http.signout_other_unknown.body.error.words);
    await expect(page.locator(rows)).toHaveCount(1);
  });
});

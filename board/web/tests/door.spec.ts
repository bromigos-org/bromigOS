// The door's ways in: a Bromigos account (a code and a QR code to approve on any signed-in device,
// then in, with the account's face, callsign and role), the one-time code as the way in that works
// offline, made where the board runs (at a server's console, or in a cluster with kubectl), and
// approving from BRODEC, planned. Against fixtures, and against the service's real answers.
import { expect, test } from "@playwright/test";
import { open } from "./helpers";
import { copy, openReal, real, Service } from "./service";
import { PATIENCE } from "./patience";

test("a server's door: the code made at the server, with a copy button; the account not set up", async ({ page }) => {
  await open(page, "door");
  const code = page.getByRole("region", { name: "Sign in with a one-time code" });
  await expect(code).toContainText("sudo bromigos server board code");
  await expect(code.getByRole("button", { name: "Copy the command" })).toBeVisible();
  await expect(code).toContainText("Works offline");
  const acct = page.getByRole("region", { name: "Sign in with your Bromigos account" });
  await expect(acct).toContainText("Not set up on this lab");
  await expect(acct.getByRole("button")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Approve on your phone (BRODEC)" })).toContainText("Planned");
});

test("a cluster's door says to make the code with kubectl, in the board's namespace", async ({ page }) => {
  await open(page, "door-cluster");
  const code = page.getByRole("region", { name: "Sign in with a one-time code" });
  await expect(code).toContainText("kubectl -n board exec deploy/board -- bromigos-board code");
  await expect(code).not.toContainText("sudo");
  await page.getByRole("link", { name: "Type a code" }).click();
  await expect(page.getByRole("dialog", { name: "Sign in with a code" })).toContainText("kubectl -n board exec deploy/board -- bromigos-board code");
});

test("the copy button copies the command, and says so", async ({ page, context }, info) => {
  test.skip(info.project.name !== "desktop", "the clipboard is the same at every width");
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await open(page, "door-cluster");
  await page.getByRole("button", { name: "Copy the command" }).click();
  await expect(page.getByRole("button", { name: "Copied the command" })).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe("kubectl -n board exec deploy/board -- bromigos-board code");
});

test("signing in with a Bromigos account: the code, the page and a QR code, then in as a member", async ({ page }) => {
  await open(page, "door-account");
  await page.getByRole("button", { name: "Sign in with Bromigos" }).click();
  const wait = page.getByRole("region", { name: "Approve this sign-in" });
  await expect(wait.locator(".acct-code")).toHaveText("KPGG-ZFVT");
  await expect(wait).toContainText("account.example.test/device");
  await expect(wait.getByRole("img", { name: /QR code: opens account\.example\.test\/device/ })).toBeVisible();
  await expect(wait.getByRole("link", { name: "Open the account page" })).toHaveAttribute("href", real.http.account_start.body.verification_uri_complete);
  await expect(wait.getByRole("status")).toContainText("Waiting for you to approve the code.");
  // approved on another device: the board signs this browser in, as the account the lab lists
  await expect(page.locator(".sh-crumb")).toHaveText(/Home$/, { timeout: 20_000 * PATIENCE });
  await expect(page.locator(".menu.um > summary")).toContainText("SPARROW");
  await page.locator(".menu.um > summary").click();
  await expect(page.locator(".menu.um .menu-list")).toContainText("Member");
});

test("an account the lab isn't shared with is told so, and can still use a code", async ({ page }) => {
  await open(page, "door-account");
  await page.evaluate(() => ((window as { __boardAccount?: string }).__boardAccount = "not-shared"));
  await page.getByRole("button", { name: "Sign in with Bromigos" }).click();
  const acct = page.getByRole("region", { name: "Sign in with your Bromigos account" });
  await expect(acct.getByRole("alert")).toContainText("This lab isn't shared with this account", { timeout: 20_000 * PATIENCE });
  await expect(acct.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Type a code" })).toBeVisible();
  await expect(page.locator(".sh-rail")).toHaveCount(0);
});

test("a declined sign-in says so", async ({ page }) => {
  await open(page, "door-account");
  await page.evaluate(() => ((window as { __boardAccount?: string }).__boardAccount = "denied"));
  await page.getByRole("button", { name: "Sign in with Bromigos" }).click();
  await expect(page.getByRole("region", { name: "Sign in with your Bromigos account" }).getByRole("alert")).toContainText("declined", { timeout: 20_000 * PATIENCE });
});

test("cancelling goes back to the button", async ({ page }) => {
  await open(page, "door-account");
  await page.getByRole("button", { name: "Sign in with Bromigos" }).click();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("button", { name: "Sign in with Bromigos" })).toBeVisible();
});

test.describe("the real client, the service's real answers", () => {
  test.beforeEach(({}, info) => test.skip(info.project.name !== "desktop", "the contract is the same at every width"));

  test("the account sign-in as the service answers it: its header, the flow sent back, then the member's session", async ({ page }) => {
    const s = new Service();
    s.door = copy(real.doors.cluster_account);
    s.signedIn = false;
    await openReal(page, s, "");
    await page.getByRole("button", { name: "Sign in with Bromigos" }).click();
    await expect(page.locator(".acct-code")).toHaveText("KPGG-ZFVT");
    await expect(page.locator(".sh-crumb")).toHaveText(/Home$/, { timeout: 20_000 * PATIENCE });
    const posts = s.seen.filter((x) => x.method === "POST");
    expect(posts.map((x) => x.path)).toEqual(["/api/session/account", "/api/session/account/poll", "/api/session/account/poll"]);
    for (const p of posts) expect(p.headers["x-bromigos-board"]).toBe("1");
    expect(JSON.parse(posts[1].body ?? "{}")).toEqual({ flow: real.http.account_start.body.flow });
    await expect(page.locator(".menu.um > summary")).toContainText(real.http.session_member.body.account.callsign);
  });

  test("the account system unreachable: the service's words, and the code still there", async ({ page }) => {
    const s = new Service();
    s.door = copy(real.doors.cluster_account);
    s.accountStart = "account_unreachable";
    s.signedIn = false;
    await openReal(page, s, "", { quiet: /502/ });
    await page.getByRole("button", { name: "Sign in with Bromigos" }).click();
    await expect(page.getByRole("region", { name: "Sign in with your Bromigos account" }).getByRole("alert")).toHaveText(real.http.account_unreachable.body.error.words);
    await expect(page.getByRole("region", { name: "Sign in with a one-time code" })).toContainText(real.doors.cluster_account.signin.code_command);
  });
});

import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";
import { CODE, openReal, real, Service } from "./service";

const helper = fileURLToPath(new URL("../../tests/test_power_cycle.py", import.meta.url));

function configured() {
  const service = new Service();
  const actions = JSON.parse(execFileSync("python3", [helper, "offered"], { encoding: "utf8" }));
  service.board = { ...real.boards.healthy, actions };
  return service;
}

test("Home sends one confirmed Hard Power Cycle to the catalogue executor", async ({ page }) => {
  const service = configured();
  await openReal(page, service, "home");
  const calls: string[][] = [];
  let requests = 0;
  await page.route("**/api/actions", async (route) => {
    const request = route.request();
    requests++;
    expect(service.signedIn && !service.member).toBe(true);
    expect(request.url()).toBe(new URL("/api/actions", page.url()).href);
    expect(request.method()).toBe("POST");
    expect(request.headers()["x-bromigos-board"]).toBe("1");
    expect(request.headers()["content-type"]).toContain("application/json");
    expect(request.postDataJSON()).toEqual({ verb: "power-cycle", app: "bench", code: CODE });
    const backend = JSON.parse(execFileSync("python3", [helper], {
      input: request.postDataBuffer()!, encoding: "utf8",
    }));
    expect(backend.result.ok).toBe(true);
    calls.push(...backend.calls);
    expect(calls).toEqual([backend.command]);
    await route.fulfill({ status: 202, json: backend.result });
  });

  const tile = page.locator(".hm-plugs");
  const cycle = tile.getByRole("button", { name: "Hard Power Cycle" });
  await expect(cycle).toBeDisabled();
  await tile.getByLabel("One-time code").fill(CODE);
  expect(requests).toBe(0);
  await cycle.click();
  await expect(tile.getByRole("status")).toHaveText("Cycling power to bench.");
  await expect(cycle).toBeDisabled();
  expect(requests).toBe(1);
  expect(calls).toEqual([["/usr/bin/systemctl", "start", "bromigos-hard-power-cycle@bench.service"]]);
});

test("a member cannot cycle a configured plug", async ({ page }) => {
  const service = configured();
  service.member = true;
  await openReal(page, service, "home");
  const tile = page.locator(".hm-plugs");
  await expect(tile.getByRole("listitem")).toContainText("bench");
  await expect(tile.getByRole("button", { name: "Hard Power Cycle" })).toBeDisabled();
  await expect(tile.getByLabel("One-time code")).toHaveCount(0);
});

// Each ticket's Stop link goes to that ticket's own issue (views/Session.tsx, issue #300): a Stop
// link to another ticket's issue would have someone take `agent-ready` off the wrong ticket and stop
// the wrong ghost. Every ticket in the shift fixture (tests/contract/shift.json) whose page offers
// Stop with a link is opened, and its link must be its own issue, and no other ticket's.
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { open } from "./helpers";

type Ref = { display: string; url: string };
type Row = { short: string; lane: string; refs?: Ref[]; stop: { state: string; place: string; open: string } };

const contract = JSON.parse(readFileSync(new URL("./contract/shift.json", import.meta.url), "utf8"));
const rows: Row[] = [];
const walk = (o: unknown): void => {
  if (Array.isArray(o)) return o.forEach(walk);
  if (o && typeof o === "object") {
    const r = o as Record<string, unknown>;
    if (typeof r.short === "string" && r.stop && typeof r.stop === "object") rows.push(r as unknown as Row);
    Object.values(r).forEach(walk);
  }
};
walk(contract);
const byShort = new Map(rows.map((r) => [r.short, r]));
const offered = [...byShort.values()].filter(
  (r) => r.lane !== "finished" && ["available", "elsewhere"].includes(r.stop.state) && r.stop.place && r.stop.open,
);
const issue = /\/issues\/\d+$/;

test("the fixture has tickets with a Stop link to check, the lock-screen ticket among them", () => {
  expect(offered.length).toBeGreaterThan(1);
  expect(byShort.get("GS-240")?.stop.open).toBe("https://github.com/example-co/app/issues/250");
});

for (const row of offered) {
  test(`${row.short}'s Stop link goes to its own issue, no other ticket's`, async ({ page }) => {
    const own = (row.refs ?? []).map((r) => r.url).filter((u) => issue.test(u));
    const others = rows.filter((r) => r.short !== row.short).flatMap((r) => (r.refs ?? []).map((x) => x.url)).filter((u) => issue.test(u) && !own.includes(u));
    expect(own).toContain(row.stop.open);
    expect(others).not.toContain(row.stop.open);
    await open(page, "shift", `c/example-co/s/${row.short}`);
    const stop = page.locator("section.tp").getByRole("region", { name: "Stop", exact: true });
    await expect(stop.getByRole("link", { name: `Stop it in ${row.stop.place} ↗` })).toHaveAttribute("href", row.stop.open);
  });
}

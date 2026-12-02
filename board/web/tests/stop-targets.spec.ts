// Each ticket's Stop link goes to that ticket's own issue (views/Session.tsx, issue #300): a Stop
// link to another ticket's issue would have someone take `agent-ready` off the wrong ticket and stop
// the wrong ghost. Every ticket in the shift fixture (tests/contract/shift.json) whose page offers
// Stop with a link is opened, and its link must be the issue written down for it below, by hand, and
// no other ticket's issue. The expected links are fixed here, not read back from the ticket itself, so a
// ticket that carries another's Stop (as the lock-screen ticket once carried #230) fails.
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
// each ticket's own issue, as the generator (scripts/make-shift-contract.py) gives it
const EXPECTED: Record<string, string> = {
  "GS-226": "https://github.com/example-co/app/issues/211",
  "GS-231": "https://github.com/example-co/app/issues/230",
  "GS-240": "https://github.com/example-co/app/issues/250",
};

test("every ticket offering a Stop link has its expected link written down, and no two share one", () => {
  expect(offered.map((r) => r.short).sort()).toEqual(Object.keys(EXPECTED).sort());
  expect(new Set(Object.values(EXPECTED)).size).toBe(Object.keys(EXPECTED).length);
});

for (const row of offered) {
  test(`${row.short}'s Stop link goes to its own issue, no other ticket's`, async ({ page }) => {
    const want = EXPECTED[row.short];
    // the other tickets' issues, every one of them: none may be where this ticket stops
    const others = rows.filter((r) => r.short !== row.short).flatMap((r) => (r.refs ?? []).map((x) => x.url)).filter((u) => issue.test(u));
    expect(others).not.toContain(want);
    expect(row.stop.open).toBe(want);
    await open(page, "shift", `c/example-co/s/${row.short}`);
    const stop = page.locator("section.tp").getByRole("region", { name: "Stop", exact: true });
    await expect(stop.getByRole("link", { name: `Stop it in ${row.stop.place} ↗` })).toHaveAttribute("href", want);
  });
}

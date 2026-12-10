// The old roster in old records: a session from before the cast, its ghost "fandroid" and its words
// "@FANDROID I narrowed…" and "@Governor Voss approved…". The board reads it as the new ghosts: no old
// callsign reaches the Command Center, the company room or the station (lib/legacy.ts, lib/api/read.ts).
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { readOverview, readShift } from "../lib/api/read";
import { LEGACY_CALLSIGNS, LEGACY_IDS } from "../lib/legacy.gen";
import { newGhostId, unlegacy } from "../lib/legacy";
import { sanePack } from "../lib/post/sane";
import { saneStation } from "../lib/station";
import { fromOverview } from "../lib/station/from-overview";
import { DeckModel } from "../lib/station/model";

const ART = new URL("../public/post/", import.meta.url).pathname;
const contract = (n: string) => JSON.parse(readFileSync(new URL(`./contract/${n}.json`, import.meta.url), "utf8"));
const POSTS = ["@FANDROID I narrowed agents#1286 to the parser fix.", "@Governor Voss approved agents#1136, low risk."];
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const OLD = new RegExp(`(?<![A-Za-z])(${[...Object.keys(LEGACY_CALLSIGNS), ...Object.keys(LEGACY_IDS)].sort((a, b) => b.length - a.length).map(esc).join("|")})(?![A-Za-z])`, "i");

test("an old post's words: a mention or a named callsign is the new ghost, every other word stays", () => {
  expect(POSTS.map(unlegacy)).toEqual(["@Builder · Max I narrowed agents#1286 to the parser fix.", "@Release · Leo approved agents#1136, low risk."]);
  expect(unlegacy("Sable asks for a review; REDLINE picked this up; from Lynx about the gate"))
    .toBe("Planner · Owen asks for a review; Builder · Max picked this up; from Reviewer · Ruth about the gate");
  expect(unlegacy("sage advice, sable fur and a lynx")).toBe("sage advice, sable fur and a lynx");
  expect([newGhostId("fandroid"), newGhostId("FANDROID"), newGhostId("Governor Voss"), newGhostId("builder"), newGhostId("nobody")])
    .toEqual(["builder", "builder", "release", "builder", null]);
});

test("the Command Center and the station: an old ghost id and old words read as the new ghost", () => {
  const doc = contract("station-overview");
  const now = doc.now.find((n: { company: string }) => n.company === "example-co");
  doc.now = [{ ...now, ghost: "fandroid", title: POSTS[0], phrase: POSTS[1] }, ...doc.now];
  doc.crew = [{ ...doc.crew[0], ghost: "fandroid" }, ...doc.crew];
  const ov = readOverview(doc);
  const shown = JSON.stringify(ov);
  expect(shown).not.toMatch(OLD);
  expect(ov.now[0].ghost).toBe("builder");
  expect(ov.now[0].title).toBe("@Builder · Max I narrowed agents#1286 to the parser fix.");
  // its body on the deck is the new ghost's own (station.json is keyed by cast ids), never an old one
  const pack = saneStation(JSON.parse(readFileSync(`${ART}station.json`, "utf8")));
  expect(Object.keys(pack.bodies).filter((id) => LEGACY_IDS[id])).toEqual([]);
  const m = new DeckModel(sanePack(JSON.parse(readFileSync(`${ART}post.json`, "utf8")))!.map, pack);
  m.set(fromOverview(ov, true).decks[0]);
  const arts = [...m.figures.values()].map((f) => `${f.ghost} ${f.art}`).join("\n");
  expect(arts).not.toMatch(OLD);
  expect([...m.figures.values()].find((f) => f.ghost === "builder")?.art).toBe("g-builder");
});

test("the company room: an old callsign on the crew and in a row's words reads as the new ghost", () => {
  const doc = contract("shift");
  const co = doc.companies[0];
  co.ghosts = [{ ...co.ghosts[0], callsign: "FANDROID", now: POSTS[0] }, ...co.ghosts];
  co.lanes[0].rows[0] = { ...co.lanes[0].rows[0], title: POSTS[0], phrase: POSTS[1] };
  const shift = readShift(doc);
  expect(JSON.stringify(shift)).not.toMatch(OLD);
  expect(shift.companies[0].ghosts[0].callsign).toBe("Builder · Max");
});

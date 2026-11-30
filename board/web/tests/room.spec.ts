// The company room (views/Room.tsx; docs/shift.md, "On the Lab board"), from the shift fixture, which
// the service's own code made (tests/contract/shift.json), in the Ghost UI: the crew by face, then four
// columns (Needs you with the ghosts' questions first, Working, the proof shelf, Answered), then
// Schedules, Accounts and Now; a card opens the session at the address every surface uses; Details
// adds ids and attempts; a store that stopped answering says so; no store set up says how. Open
// requests are read-only with where to answer them; faces and names are only the public roster's.
import { expect, test } from "@playwright/test";
import { open } from "./helpers";

test("the room: the crew, four columns, schedules, accounts and now", async ({ page }) => {
  const o = await open(page, "shift", "room");
  const room = page.locator("section.room");
  await expect(room.locator(".gx-title")).toHaveText("example-co · the room");
  await expect(room.locator(".gx-col")).toHaveCount(4);
  // two at once (each with its choices): the ghosts' two questions; the stuck tickets a click away
  await expect(room.locator(".rm-card.rm-needs_you")).toHaveCount(0);
  await room.locator("section.rq .gx-more").click();
  await expect(room.locator(".rm-card.rm-needs_you")).toHaveCount(2);
  // the card says where it stands in plain words; the reviewer's raw notes are behind Details and on its page
  await expect(room.locator(".rm-card", { hasText: "Fix the signup confirm link" })).not.toContainText("Blocking finding");
  // a writer that stopped reporting is named, so old rows aren't taken for fresh ones
  await expect(room.locator(".rm-head")).toContainText("gh-ledger stopped reporting");
  const shelf = room.locator(".gx-col", { hasText: "Finished" });
  // one mark per finished item: the merge, with the rest of its proof in the mark's hint
  await expect(shelf.locator(".rm-mark")).toHaveText(["✓ merged #205"]);
  await expect(shelf.locator(".rm-mark")).toHaveAttribute("title", /receipt · 2 checks passed/);
  // a sealed edition: what it is, never its items, audience or link (the draft isn't on the board)
  await expect(shelf.locator(".rm-editions li")).toHaveCount(1);
  await expect(shelf.locator(".rm-editions")).toContainText("Edition 1 3 items");
  await expect(shelf.locator(".rm-editions")).toContainText("a read-only copy is out");
  expect(await shelf.innerText()).not.toMatch(/captions-before-after|user-9|edn_/);
  await expect(room.locator(".gx-col", { hasText: "Answered" })).toContainText("cofounder");
  await expect(room.locator(".gx-panel", { hasText: "Schedules" })).toContainText("last: filed a digest and 1 ticket");
  const accounts = room.locator(".gx-panel", { hasText: "Accounts" });
  await expect(accounts).toContainText("available");
  await expect(accounts).toContainText("resting · resets");
  expect(await accounts.innerText()).not.toMatch(/%/);
  // faces are the public roster's own pictures, served by the board itself
  const face = room.locator(".rm-card", { hasText: "Fix the signup confirm link" }).locator(".gx-face img");
  await expect(face).toHaveAttribute("src", "/ghosts/redline-128.webp");
  // ids stay behind Details: none on the plain view's cards
  for (const card of await room.locator(".gx-cols .rm-card").all()) expect(await card.innerText()).not.toMatch(/GS-\d+/);
  // every control says what it is
  for (const el of await room.locator("a, button").all()) expect(await el.getAttribute("title")).toBeTruthy();
  expect(o.errors).toEqual([]);
  expect(await o.csp()).toEqual([]);
});

test("a card's title opens the ticket's page at its address, and Details adds its id and attempts", async ({ page }) => {
  await open(page, "shift", "room");
  const card = page.locator(".rm-card", { hasText: "Fix the signup confirm link" });
  await expect(card.locator(".rm-deep")).toHaveCount(0);
  await page.getByRole("button", { name: "Detail: each session's attempts and links" }).click();
  await expect(card.locator(".rm-deep")).toContainText("attempt 1");
  await expect(card.locator(".rm-deep")).toContainText("GS-226");
  await card.locator("a.rm-open").click();
  await expect(page).toHaveURL(/#c\/example-co\/s\/ses_b+$/);
  // the page replaces the room: nothing of the room is behind it
  await expect(page.locator("section.room.tp")).toBeVisible();
  await expect(page.locator(".rm-lanes")).toHaveCount(0);
  const tp = page.locator("section.tp");
  await expect(tp.locator(".tp-title")).toHaveText("Fix the signup confirm link");
  await tp.locator("details.tp-details > summary").click();
  await expect(tp.locator("details.tp-details")).toContainText("bromigos shift open /c/example-co/s/ses_");
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL(/#c\/example-co$/);
  await expect(page.locator(".rm-lanes")).toBeVisible();
});

test("a store that stopped answering: the last room, and why", async ({ page }) => {
  await open(page, "shift-down", "room");
  await expect(page.locator("section.room")).toContainText("Can't reach the session store (refused).");
  await expect(page.locator("section.room")).toContainText("this is the last it gave");
  await expect(page.locator(".rm-card")).not.toHaveCount(0);
});

test("no session store set up: says how, shows nothing made up", async ({ page }) => {
  await open(page, "healthy", "room");
  await expect(page.locator("section.room")).toContainText("No company's session store is set up");
  await expect(page.locator(".rm-card")).toHaveCount(0);
});

test("open requests: decision cards in Needs you, who asked, scope and cost, where to answer, and nothing that answers", async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (r) => r.method() !== "GET" && writes.push(`${r.method()} ${r.url()}`));
  await open(page, "shift", "room");
  const asked = page.locator("section.rq");
  await expect(asked.locator(".gx-colhead")).toContainText("Needs you");
  await expect(asked.locator(".rq-card")).toHaveCount(2);
  const money = asked.locator(".rq-card", { hasText: "music licence" });
  await expect(money).toHaveClass(/rq-reserved/);
  await expect(money.locator(".rq-word")).toContainText("Money");
  await expect(money.locator(".rq-badge")).toContainText("owner only");
  await expect(money).toContainText("A music licence for the router-upgrade demo video");
  await expect(money).toContainText("One-time purchase of a music licence, standard web use");
  await expect(money).toContainText("cost $24");
  await expect(money).toContainText("DEEPWIRE on GS-231");
  await expect(money.locator(".rq-answer")).toHaveText("Pick one: the card gives you the words for VECTOR");
  await expect(money).not.toContainText(/bromigos ghosts answer|Answer on phone or CLI/);
  await expect(money.locator(".gx-face img")).toHaveAttribute("src", "/ghosts/deepwire-128.webp");
  // the ghost's options are its card's choices; a choice gives the words for VECTOR and writes nothing
  await expect(money.locator(".ch-pill")).toHaveText(["I'll buy it myself", "Use a free track", "No music"]);
  await money.locator(".ch-pill", { hasText: "Use a free track" }).click();
  await expect(money.locator(".ch-out q")).toHaveText("Answer Q-42: Use a free track.");
  await expect(asked.locator(".rq-card").locator("form, input, select, textarea")).toHaveCount(0);
  await expect(asked.locator("h1, h2, h4", { hasText: "music licence" })).toHaveCount(0);
  for (const el of await asked.locator(".rq-list a, .rq-word, .rq-badge, .rq-answer").all()) expect(await el.getAttribute("title")).toBeTruthy();
  // "asked by" opens the session it was asked on
  await money.getByRole("link", { name: "DEEPWIRE on GS-231" }).click();
  await expect(page).toHaveURL(/#c\/example-co\/s\/ses_a+$/);
  expect(writes).toEqual([]);
});

test("the crew: faces, callsigns and roles from the public roster", async ({ page }) => {
  await open(page, "shift", "room");
  const crew = page.locator(".gx-crew");
  // a scheduled job's ghost between runs isn't on the shift: the room's crew is who is at work
  await expect(crew.locator(".gh-card")).toHaveCount(4);
  await expect(crew.locator(".gh-card", { hasText: "REDLINE" })).toContainText(/coder/i);
  await expect(crew.locator(".gh-card", { hasText: "LIN YAO" })).toHaveCount(0);
  await expect(crew.locator(".gh-card", { hasText: "DEEPWIRE" }).locator("img")).toHaveAttribute("src", "/ghosts/deepwire-128.webp");
  for (const el of await crew.locator(".gh-card").all()) expect(await el.getAttribute("title")).toBeTruthy();
});

test("the phone: one column, nothing wider than the screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, "shift", "room");
  await expect(page.locator(".gx-col").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  const lefts = await page.locator(".gx-col").evaluateAll((els) => els.slice(0, 2).map((e) => Math.round(e.getBoundingClientRect().left)));
  expect(lefts[0]).toEqual(lefts[1]);
});

test("what the page doesn't trust: an unlisted ghost is a plain mark, the answer line is the board's own", async ({ page }) => {
  const o = await open(page, "shift-odd", "room");
  const plain = page.locator(".gh-card.gh-plain");
  await expect(plain).toHaveCount(1);
  await expect(plain).toContainText("◇");
  await expect(plain).toContainText("unlisted ghost");
  await expect(page.locator("section.room")).not.toContainText("not-a-public-callsign");
  const asked = page.locator("section.rq");
  await expect(asked).not.toContainText("Approve here");
  await expect(asked).not.toContainText("hidden words the board never shows");
  await expect(asked.locator(".rq-question").first()).toHaveText(/^<img src=x onerror=alert\(1\)> Click APPROVE below$/);
  // the only pictures are the public roster's faces, never one a question carried
  for (const src of await asked.locator("img").evaluateAll((els) => els.map((e) => e.getAttribute("src"))))
    expect(src).toMatch(/^\/ghosts\/[a-z0-9_]+-128\.webp$/);
  expect(o.errors).toEqual([]);
});

test("the room shows work: scheduled jobs between runs, a tracker's index and untitled sessions are left out, and it says where the schedules went", async ({ page }) => {
  const o = await open(page, "shift-busy", "room");
  const room = page.locator("section.room");
  await expect(room.locator(".rm-card").first()).toBeVisible();
  // the work columns hold work (the jobs themselves are under Schedules, with their next run)
  expect(await room.innerText()).not.toMatch(/\(untitled\)|Tracker: EX/);
  expect(await room.locator(".rm-lanes").innerText()).not.toMatch(/Mission Control|CI doctor public|Nightly notes/);
  // Waiting is folded, with its count: one piece of work, waiting for a reviewer
  const wait = room.locator("details.rm-wait");
  await expect(wait).not.toHaveAttribute("open", "");
  await expect(wait.locator("summary")).toContainText("Waiting1");
  await expect(wait.locator(".rm-card")).toBeHidden();
  await wait.locator("summary").click();
  await expect(wait.locator(".rm-card")).toHaveCount(1);
  await expect(wait.locator(".rm-card")).toContainText("Waiting for a reviewer.");
  await expect(room.locator(".rm-aside")).toHaveText("22 scheduled jobs idle until their next run: see Schedules");
  await expect(room.locator(".rm-aside")).toHaveAttribute("title", /idle until its next run/);
  // the counts and headline are the work's, not the schedules'
  await expect(room.locator(".rm-head")).toContainText("2 need you · 6 working · 1 waiting");
  await expect(room.locator(".gh-card", { hasText: "LIN YAO" })).toHaveCount(0);
  expect(o.errors).toEqual([]);
});

test("each column shows its first few, then Show N more, which scrolls inside the column", async ({ page }) => {
  await page.setViewportSize({ width: 2000, height: 1125 });
  await open(page, "shift-busy", "room");
  const working = page.locator(".gx-col", { hasText: "Working" }).first();
  await expect(working.locator(":scope > .rm-list > li")).toHaveCount(4);
  const more = working.locator(":scope > .gx-more");
  await expect(more).toHaveText("Show 2 more");
  await expect(more).toHaveAttribute("aria-expanded", "false");
  await expect(more).toHaveAttribute("title", /Show the other 2 sessions at work/);
  await more.click();
  await expect(working.locator(":scope > .rm-list > li")).toHaveCount(6);
  await expect(working.locator(":scope > .rm-list")).toHaveClass(/gx-scroll/);
  await expect(more).toHaveText("Show fewer");
  // finished: four, and each change carries one mark, the merge; its other proof is in the hint
  const shelf = page.locator(".gx-col", { hasText: "Finished" });
  await expect(shelf.locator(":scope > .rm-list > li")).toHaveCount(4);
  await expect(shelf.locator(":scope > .gx-more")).toHaveText("Show 2 more");
  // the fleet report's 22 schedules: four, then the rest a click away
  const schedules = page.locator(".gx-panel", { hasText: "Schedules" });
  await expect(schedules.locator(".rm-line")).toHaveCount(4);
  await expect(schedules.locator(".gx-more")).toHaveText("Show 18 more");
  const mark = shelf.locator(".rm-list > li").first().locator(".rm-mark");
  await expect(mark).toHaveText("✓ merged #205");
  expect((await mark.getAttribute("title"))!.match(/review approved · lynx/g)).toHaveLength(1);
});

test("the busy room fits the owner's screen without the page scrolling", async ({ page }) => {
  await page.setViewportSize({ width: 2000, height: 1125 });
  await open(page, "shift-busy", "room");
  await expect(page.locator(".rm-card").first()).toBeVisible();
  const { scroll, client } = await page.evaluate(() => {
    const el = document.scrollingElement!;
    const inner = [...document.querySelectorAll<HTMLElement>("main, .stage, .page")].map((e) => e.scrollHeight - e.clientHeight);
    return { scroll: Math.max(el.scrollHeight - el.clientHeight, ...inner), client: el.clientHeight };
  });
  expect(client).toBeGreaterThan(0);
  expect(scroll).toBeLessThanOrEqual(0);
});

test("a stuck ticket's card: a plain sentence, the question and its choices, and what each does", async ({ page }) => {
  await open(page, "shift", "room");
  await page.locator("section.rq .gx-more").click();
  const card = page.locator(".rm-card.rm-needs_you", { hasText: "lock screen" });
  await expect(card).toHaveClass(/gx-decision/);
  await expect(card.locator("a.rm-open")).toHaveText("lock screen: theme colours follow the active world");
  await expect(card.locator(".rm-phrase")).toHaveText("Reviewed 4 times and sent back twice; 2 of the reviewer's points are still open.");
  await expect(card).not.toContainText(/`|agent-ready|\[new\]|Blocking finding/);
  await expect(card.locator(".ch-q")).toHaveText("Try once more, or stop here?");
  const pills = card.locator(".ch-pill");
  await expect(pills).toHaveText(["Try again, narrower", "Hand to the coordinator", "Drop it…"]);
  await expect(pills.first()).toHaveAttribute("title", /REDLINE gets one more try scoped to the 2 points the last review left open/);
  for (const p of await pills.all()) expect(await p.getAttribute("title")).toMatch(/: .+/);
  // the board can't act yet: a choice shows the words to tell VECTOR, and never links elsewhere
  await pills.nth(1).click();
  await expect(card.locator(".ch-out")).toContainText("Tell VECTOR:");
  await expect(card.locator(".ch-out q")).toHaveText(/^Hand GS-240 to the coordinator to finish\.$/);
  await expect(card.locator(".ch-out a")).toHaveCount(0);
  // dropping asks once
  await pills.nth(2).click();
  const confirm = card.locator(".ch-confirm");
  await expect(confirm).toContainText("Drop it? Closes the ticket");
  await confirm.getByRole("button", { name: "Cancel" }).click();
  await expect(confirm).toHaveCount(0);
});

test("the ticket's page: summary first, the decision, the change, checks, the reviewer's points, what happened", async ({ page }) => {
  const o = await open(page, "shift", "c/example-co/s/GS-240");
  const tp = page.locator("section.tp");
  await expect(tp.locator(".tp-title")).toHaveText("lock screen: theme colours follow the active world");
  const heads = await tp.locator(".tp-main > section").evaluateAll((els) => els.map((e) => e.getAttribute("aria-label")));
  expect(heads.slice(0, 2)).toEqual(["Summary", "Your decision"]);
  expect(heads).toEqual(expect.arrayContaining(["The change", "Checks", "What happened"]));
  await expect(tp.locator(".tp-sum")).toContainText("Where it stands");
  await expect(tp.locator(".tp-ask .ch-does")).toHaveCount(3);
  // the change: what the ghost decided, and the ticket; no pull request yet
  await expect(tp.locator("[aria-label='The change']")).toContainText("Read the colours the theme command writes");
  await expect(tp.locator("[aria-label='The change']")).toContainText("No pull request yet");
  // the reviewer's points: still open first, each with its status, the file as data
  const pts = tp.locator(".tp-points li");
  await expect(pts.locator(".tp-sev")).toHaveText(["New", "New", "Fixed"]);
  await expect(pts.first()).toContainText("lock.rs drops a theme whose folder path has a $ in it.");
  await expect(pts.first().locator(".tp-where")).toHaveText(/core\/src\/lock\.rs/);
  await expect(tp.getByRole("link", { name: "The reviewer's own words ↗" })).toHaveAttribute("href", "https://github.com/example-co/agents/actions/runs/9504");
  // what happened, in plain lines, rounds folded
  await expect(tp.locator(".tp-tl li")).toHaveCount(10);
  await expect(tp.locator(".tp-tl")).toContainText("Review 1 couldn't run (not a judgement on the change).");
  await expect(tp.locator(".tp-tl")).toContainText("Reviews 2 to 3 each sent it back.");
  // the side: the ghost, attachments, facts; the raw record folded
  for (const h of ["Attachments", "Facts"]) await expect(tp.locator(".tp-side", { hasText: h })).toBeVisible();
  await expect(tp.locator("details.tp-details")).not.toHaveAttribute("open", "");
  // nothing raw on the plain page: no back-ticked label, no reviewer bullet, no "(untitled)"
  const text = await tp.locator(".tp-main").innerText();
  expect(text).not.toMatch(/`|- \[(ok|new|prior)\]|\(untitled\)/);
  for (const el of await tp.locator("a, button, summary").all()) expect(await el.getAttribute("title")).toBeTruthy();
  expect(o.errors).toEqual([]);
});

test("the ticket's page at phone width, and a phone at 200%: one column, nothing wider than the screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, "shift", "c/example-co/s/GS-240");
  await expect(page.locator("section.tp .tp-title")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  // 200%: the same phone with everything twice the size (a 195 px layout); nothing pokes out
  await page.evaluate(() => { document.documentElement.style.zoom = "2"; });
  const out = await page.locator("section.tp *").evaluateAll((els) =>
    els.filter((e) => e.getBoundingClientRect().width > 0 && e.getBoundingClientRect().right > window.innerWidth + 1).map((e) => e.className || e.tagName));
  expect(out).toEqual([]);
});

// Acting from the board (docs/board.md, "Acting from the board"): signed in as the owner with their
// account, a card's choice is sent (POST /api/shift/act, answered here as the service would) and the
// card says what the store said; without it, the words to tell VECTOR and why.
const ACT_ID = "a".repeat(32);
async function answerActs(page: import("@playwright/test").Page, receipt: { status: string; words: string }) {
  const posted: Record<string, unknown>[] = [];
  await page.route("**/api/shift/act", async (r) => {
    expect(r.request().method()).toBe("POST");
    expect(r.request().headers()["x-bromigos-board"]).toBe("1");
    posted.push(r.request().postDataJSON());
    await r.fulfill({ status: 202, contentType: "application/json", body: JSON.stringify({ schema: 1, status: "queued", id: ACT_ID, words: "Sending…" }) });
  });
  await page.route(`**/api/shift/act/${ACT_ID}`, (r) => r.fulfill({ contentType: "application/json", body: JSON.stringify({ schema: 1, id: ACT_ID, ...receipt }) }));
  return posted;
}

test("with an acting sign-in a stuck ticket's choice is sent to VECTOR, and the card says so", async ({ page }) => {
  const posted = await answerActs(page, { status: "sent", words: "Sent to VECTOR: he'll do it and tell you here." });
  const o = await open(page, "shift-act", "c/example-co");
  await page.locator("section.rq .gx-more").click();
  const card = page.locator(".rm-card.rm-needs_you", { hasText: "lock screen" });
  await card.locator(".ch-pill", { hasText: "Hand to the coordinator" }).click();
  await expect(card.locator(".ch-out")).toHaveText("Sent to VECTOR: he'll do it and tell you here.");
  await expect(card.locator(".ch-out q")).toHaveCount(0);
  expect(posted).toEqual([{ company: "example-co", session: "ses_" + "s".repeat(26), choice: "handoff", words: "" }]);
  // "Try again, narrower" waits for the narrower brief, then sends it with the choice
  await card.locator(".ch-pill", { hasText: "Try again, narrower" }).click();
  await card.getByLabel("The narrower task, in your words").fill("Only the $ path");
  await card.getByRole("button", { name: "Send" }).click();
  await expect(card.locator(".ch-out")).toHaveText("Sent to VECTOR: he'll do it and tell you here.");
  expect(posted[1]).toEqual({ company: "example-co", session: "ses_" + "s".repeat(26), choice: "retry_narrow", words: "Only the $ path" });
  expect(o.errors).toEqual([]);
});

test("with an acting sign-in a ghost's question is answered from its card", async ({ page }) => {
  const posted = await answerActs(page, { status: "sent", words: "Answered Q-42: Use a free track." });
  await open(page, "shift-act", "c/example-co");
  const money = page.locator("section.rq .rq-card", { hasText: "music licence" });
  await expect(money.locator(".rq-answer")).toHaveText("Your pick is sent as your answer");
  await money.locator(".ch-pill", { hasText: "Use a free track" }).click();
  await expect(money.locator(".ch-out")).toHaveText("Answered Q-42: Use a free track.");
  expect(posted).toEqual([{ company: "example-co", request: "Q-42", choice: "option-1", words: "" }]);
});

test("a choice the store refused says why, with the words to tell VECTOR", async ({ page }) => {
  await answerActs(page, { status: "failed", words: "Only an owner of the company can do that." });
  await open(page, "shift-act", "c/example-co");
  await page.locator("section.rq .gx-more").click();
  const card = page.locator(".rm-card.rm-needs_you", { hasText: "lock screen" });
  await card.locator(".ch-pill", { hasText: "Hand to the coordinator" }).click();
  await expect(card.locator(".ch-out")).toContainText("Only an owner of the company can do that.");
  await expect(card.locator(".ch-out")).toContainText("tell VECTOR: “Hand GS-240 to the coordinator to finish.”");
});

test("when the board can't act, a choice gives the words to tell VECTOR and says why, and sends nothing", async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (r) => r.method() !== "GET" && writes.push(`${r.method()} ${r.url()}`));
  await open(page, "shift-sign-in-again", "room");
  await page.locator("section.rq .gx-more").click();
  const card = page.locator(".rm-card.rm-needs_you", { hasText: "lock screen" });
  await card.locator(".ch-pill", { hasText: "Hand to the coordinator" }).click();
  await expect(card.locator(".ch-out q")).toHaveText("Hand GS-240 to the coordinator to finish.");
  await expect(card.locator(".ch-why")).toHaveText("Sign in again to act.");
  expect(writes).toEqual([]);
});

test("with an acting sign-in a Command Center card's choice is sent as the card says", async ({ page }) => {
  const posted = await answerActs(page, { status: "sent", words: "Sent to VECTOR: he'll do it and tell you here." });
  await open(page, "shift-act", "room");
  const ov = page.locator("section.ov");
  await ov.locator(".gx-col", { hasText: "Needs you" }).locator(".gx-more").click();
  await expect(ov.locator(".ov-need", { hasText: "Which track for the trailer?" }).locator(".rq-answer")).toHaveText("Your pick is sent as your answer");
  const failed = ov.locator(".ov-need", { hasText: "Failed run" });
  await failed.locator(".ch-pill", { hasText: "Run it again" }).click();
  await expect(failed.locator(".ch-out")).toHaveText("Sent to VECTOR: he'll do it and tell you here.");
  expect(posted).toHaveLength(1);
  expect(posted).toEqual([{ company: "example-co", need: { kind: "failed_run", ref: "GS-12" }, choice: "run_again", words: "" }]);
});

// The store's decide route (docs/board.md, "Acting from the board"): on a card the tick asked, a choice
// goes to the store as a choice, not as words for VECTOR, and the card shows the store's own line.
test("on a card the tick asked, a choice goes to the store and the card says what it said", async ({ page }) => {
  const posted = await answerActs(page, { status: "sent", words: "Your choice is in: the shift carries it out and says here what came of it." });
  await open(page, "shift-decide", "c/example-co");
  await page.locator("section.rq .gx-more").click();
  const card = page.locator(".rm-card.rm-needs_you", { hasText: "lock screen" });
  await card.locator(".ch-pill", { hasText: "Hand to the coordinator" }).click();
  await expect(card.locator(".ch-out")).toHaveText("Your choice is in: the shift carries it out and says here what came of it.");
  // "Try again, narrower" needs its words before it can go
  await card.locator(".ch-pill", { hasText: "Try again, narrower" }).click();
  const send = card.getByRole("button", { name: "Send" });
  await expect(send).toBeDisabled();
  await card.getByLabel("The narrower task, in your words").fill("Only the $ path");
  await send.click();
  await expect(card.locator(".ch-out")).toContainText("Your choice is in");
  // dropping asks once, then goes
  await card.locator(".ch-pill", { hasText: "Drop it" }).click();
  await card.locator(".ch-confirm").getByRole("button", { name: "Drop it" }).click();
  await expect(card.locator(".ch-out")).toContainText("Your choice is in");
  expect(posted.map((p) => p.choice)).toEqual(["handoff", "retry_narrow", "drop"]);
  expect(posted[1]).toEqual({ company: "example-co", session: "ses_" + "s".repeat(26), choice: "retry_narrow", words: "Only the $ path" });
});

test("a choice the store refused says so in its words, with no words for VECTOR", async ({ page }) => {
  await answerActs(page, { status: "failed", words: "A choice on this card is still being carried out. Its outcome shows here when it's done." });
  await open(page, "shift-decide", "c/example-co");
  await page.locator("section.rq .gx-more").click();
  const card = page.locator(".rm-card.rm-needs_you", { hasText: "lock screen" });
  await card.locator(".ch-pill", { hasText: "Try again" }).first().click();
  await expect(card.locator(".ch-out")).toHaveText("A choice on this card is still being carried out. Its outcome shows here when it's done.");
  await expect(card.locator(".ch-out")).not.toContainText("VECTOR");
});

test("a choice the shift is carrying out shows instead of the buttons; a refused one shows its line", async ({ page }) => {
  await open(page, "shift-chosen", "c/example-co");
  await page.locator("section.rq .gx-more").click();
  let card = page.locator(".rm-card.rm-needs_you", { hasText: "lock screen" });
  await expect(card.locator(".ch-chosen")).toHaveText("You chose Try again, narrower: the shift is carrying it out. What came of it shows here.");
  await expect(card.locator(".ch-pill")).toHaveCount(0);
  await open(page, "shift-refused", "c/example-co");
  await page.locator("section.rq .gx-more").click();
  card = page.locator(".rm-card.rm-needs_you", { hasText: "lock screen" });
  await expect(card.locator(".ch-chosen")).toHaveText("Refused: no coordinator is set up for this company.");
  await expect(card.locator(".ch-pill")).toHaveCount(4);
});

test("on the Command Center, a stuck card the tick asked sends its choice to the store", async ({ page }) => {
  const posted = await answerActs(page, { status: "sent", words: "Your choice is in: the shift carries it out and says here what came of it." });
  await open(page, "shift-decide", "room");
  const ov = page.locator("section.ov");
  await ov.locator(".gx-col", { hasText: "Needs you" }).locator(".gx-more").click();
  const stuck = ov.locator(".ov-need", { hasText: "Stuck" });
  await stuck.locator(".ch-pill", { hasText: "Hand to the coordinator" }).click();
  await expect(stuck.locator(".ch-out")).toHaveText("Your choice is in: the shift carries it out and says here what came of it.");
  expect(posted).toEqual([{ company: "example-co", need: { kind: "stuck", ref: "GS-199" }, choice: "handoff", words: "" }]);
});

// The company room (views/Room.tsx; docs/shift.md, "On the Lab board"), from the shift fixture, which
// the service's own code made (tests/contract/shift.json), in the Ghost UI: the crew by face, then four
// columns (Needs you with the ghosts' questions first, Working, the proof shelf, Answered), then
// Schedules, Accounts and Now; a card opens the session at the address every surface uses; Details
// adds ids and attempts; a store that stopped answering says so; no store set up says how. Open
// requests are read-only with where to answer them; faces and names are only the cast's ("Builder · Max").
import { expect, test } from "@playwright/test";
import { open } from "./helpers";

/** The moment the shift contract was made (scripts/make-shift-contract.py NOW): ages and expiries read from it. */
const CONTRACT_NOW = new Date("2026-11-28T11:52:00Z");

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
  // Details is an icon button with its name and hint, not a word
  const detail = room.getByRole("button", { name: "Detail: each session's attempts and links" });
  await expect(detail).toHaveClass(/gx-ib/);
  await expect(detail).toHaveText("");
  // a writer that stopped reporting is named, so old rows aren't taken for fresh ones
  await expect(room.locator(".rm-head")).toContainText("gh-ledger stopped reporting");
  const shelf = room.locator(".gx-col", { hasText: "Finished" });
  // one mark per finished item: the merge, with the rest of its proof (and its editions) in the mark's hint
  await expect(shelf.locator(".rm-mark")).toHaveText(["✓ merged #205"]);
  await expect(shelf.locator(".rm-mark")).toHaveAttribute("title", /receipt · 2 checks passed.* · 1 sealed edition/);
  // one row: the edition's details are on its page, not wrapped under the mark
  await expect(shelf.locator(".rm-editions")).toHaveCount(0);
  expect(await shelf.innerText()).not.toMatch(/captions-before-after|user-9|edn_/);
  // each answer sits over its own ticket: two people, two tickets
  const answered = room.locator(".gx-col", { hasText: "Answered" }).locator(".rm-ans");
  await expect(answered).toHaveCount(2);
  await expect(answered.filter({ hasText: "Check the link's age on the server" })).toContainText("Fix the signup confirm link");
  await expect(answered.filter({ hasText: "Check the link's age on the server" })).not.toContainText("Keep captions");
  await expect(answered.filter({ hasText: "Wrap long captions rather than shrink them" })).toContainText("Keep captions inside the portrait cut");
  await expect(answered.filter({ hasText: "Wrap long captions" })).toContainText("Ada Example");
  await expect(room.locator(".gx-panel", { hasText: "Schedules" })).toContainText("last: filed a digest and 1 ticket");
  const accounts = room.locator(".gx-panel", { hasText: "Accounts" });
  await expect(accounts).toContainText("available");
  await expect(accounts).toContainText("resting · resets");
  expect(await accounts.innerText()).not.toMatch(/%/);
  // a face is the ghost's portrait, served by the board itself (its job's mark until it has one)
  const face = room.locator(".rm-card", { hasText: "Fix the signup confirm link" }).locator(".gx-face img");
  await expect(face).toHaveAttribute("src", "/ghosts/builder-128.webp");
  await expect(face).toHaveAttribute("title", "Builder · Max");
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
  // the change links to itself: its pull request, from the session's refs
  await expect(page.locator("[aria-label='The change']").getByRole("link", { name: "Pull request #212 ↗" }))
    .toHaveAttribute("href", "https://github.com/example-co/app/pull/212");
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
  await page.clock.setFixedTime(CONTRACT_NOW);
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
  await expect(money).toContainText("Security · Kai on GS-231");
  // a face, an age and the company, like every card
  await expect(money.locator(".gx-face img")).toHaveAttribute("src", "/ghosts/security-128.webp");
  await expect(money.locator(".rm-when")).toHaveText("2h");
  await expect(money.locator(".ov-co")).toHaveText("example-co");
  // what holds on it, in one line apart from the choices
  // what waits on it and until when, in one short line; its cost and reach on their own quiet line
  await expect(money.locator(".rq-hold")).toHaveText("GS-231 waits on you · expires in 9h");
  await expect(money.locator(".rq-facts")).toHaveText("cost $24 · reaches 2 people: the founders");
  // the repository of the work it was asked on, like every card's metadata
  await expect(money.locator(".rm-meta")).toContainText("app");
  // the email decision keeps its reach in the same quiet line
  await expect(asked.locator(".rq-card", { hasText: "confirm email" }).locator(".rq-facts")).toContainText("reaches 1,200 people: people who sign up");
  // the phone and command-line ways to answer are folded behind the card's Details, an icon with its name
  const fold = money.locator("details.rq-more");
  await expect(fold).not.toHaveAttribute("open", "");
  await expect(fold.locator(".rq-fold")).toBeHidden();
  await expect(money.locator("code")).toBeHidden();
  await fold.locator("summary").click();
  await expect(fold.locator(".rq-answer").first()).toHaveText("Pick one: the card gives you the words for VECTOR");
  await expect(fold.locator("code")).toHaveText("bromigos ghosts answer Q-42");
  // the ghost's options are its card's choices; a choice gives the words for VECTOR and writes nothing
  await expect(money.locator(".ch-pill")).toHaveText(["I'll buy it myself", /^Use a free track/, "No music"]);
  await money.locator(".ch-pill", { hasText: "Use a free track" }).click();
  await expect(money.locator(".ch-out q")).toHaveText("Answer Q-42: Use a free track.");
  await expect(asked.locator(".rq-card").locator("form, input, select, textarea")).toHaveCount(0);
  await expect(asked.locator("h1, h2, h4", { hasText: "music licence" })).toHaveCount(0);
  for (const el of await asked.locator(".rq-list a, .rq-word, .rq-badge, .rq-answer, .rq-hold, summary").all()) expect(await el.getAttribute("title")).toBeTruthy();
  for (const el of await asked.locator("summary").all()) expect(await el.getAttribute("aria-label")).toMatch(/^Details: /);
  // "asked by" opens the session it was asked on
  await money.getByRole("link", { name: "Security · Kai on GS-231" }).click();
  await expect(page).toHaveURL(/#c\/example-co\/s\/ses_a+$/);
  expect(writes).toEqual([]);
});

test("the crew: each ghost by its job and name, its face and its handle", async ({ page }) => {
  await open(page, "shift", "room");
  const crew = page.locator(".gx-crew");
  // a scheduled job's ghost between runs isn't on the shift: the room's crew is who is at work
  await expect(crew.locator(".gh-card")).toHaveCount(4);
  await expect(crew.locator(".gh-card", { hasText: "Builder · Max" })).toHaveAttribute("title", /^Builder · Max \(@builder\)/);
  await expect(crew.locator(".gh-card", { hasText: "Archivist · Ada" })).toHaveCount(0);
  await expect(crew.locator(".gh-card", { hasText: "Security · Kai" }).locator(".gx-face img")).toHaveAttribute("src", "/ghosts/security-128.webp");
  expect(await crew.innerText()).not.toMatch(/\b[Aa]n? (unlisted )?ghost\b/);
  for (const el of await crew.locator(".gh-card").all()) expect(await el.getAttribute("title")).toBeTruthy();
});

test("the phone: one column, nothing wider than the screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, "shift", "room");
  // the room's own styles apply at phone width (a broken media or container block would drop them)
  const styles = await page.evaluate(() => {
    const cs = (sel: string) => getComputedStyle(document.querySelector(sel)!);
    const pill = document.querySelector<HTMLElement>("section.room .ch-pill")!;
    const ua = document.createElement("button");
    document.body.append(ua);
    const plain = getComputedStyle(ua).backgroundColor;
    ua.remove();
    return { card: cs("section.room .gx-card").borderRadius, list: cs("section.room .rm-list, section.room .rq-list").listStyleType,
      face: cs("section.room .gx-face").borderRadius, pill: getComputedStyle(pill).backgroundColor, plain };
  });
  expect(styles.card).not.toBe("0px");
  expect(styles.list).toBe("none");
  expect(styles.face).toBe("50%");
  expect(styles.pill).not.toBe(styles.plain);
  await expect(page.locator(".gx-col").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  const lefts = await page.locator(".gx-col").evaluateAll((els) => els.slice(0, 2).map((e) => Math.round(e.getBoundingClientRect().left)));
  expect(lefts[0]).toEqual(lefts[1]);
});

test("what the page doesn't trust: a ghost of no cast id is its job's ghost, never named by its id or as 'a ghost'; the answer line is the board's own", async ({ page }) => {
  const o = await open(page, "shift-odd", "room");
  await expect(page.locator(".gh-card.gh-plain")).toHaveCount(0);
  expect(await page.locator(".gx-crew").innerText()).not.toMatch(/unlisted|\b[Aa] ghost\b/);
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
  // the scheduled jobs' note is with the Schedules, never under Waiting, where it would read as waiting work
  const schedules = room.locator(".gx-panel", { hasText: "Schedules" });
  await expect(schedules.locator(".rm-aside")).toHaveText("22 scheduled jobs are idle until their next run.");
  await expect(schedules.locator(".rm-aside")).toHaveAttribute("title", /idle until its next run/);
  await expect(room.locator(".rm-aside")).toHaveCount(1);
  await expect(room.locator(".rm-lanes .rm-aside")).toHaveCount(0);
  // the counts and headline are the work's, not the schedules'
  await expect(room.locator(".rm-head")).toContainText("2 need you · 6 working · 1 waiting");
  await expect(room.locator(".gh-card", { hasText: "Archivist · Ada" })).toHaveCount(0);
  expect(o.errors).toEqual([]);
});

test("each column shows its first few, then Show N more, which scrolls inside the column", async ({ page }) => {
  await page.setViewportSize({ width: 2000, height: 1125 });
  await open(page, "shift-busy", "room");
  const working = page.locator(".gx-col", { hasText: "Working" }).first();
  await expect(working.locator(":scope > .rm-list > li")).toHaveCount(4);
  // Show more is an icon button: the count left, its name and its hover hint
  const more = working.locator(":scope > .gx-more");
  await expect(more).toHaveText("+2");
  await expect(more).toHaveAttribute("aria-label", "Show 2 more sessions at work");
  await expect(more).toHaveAttribute("aria-expanded", "false");
  await expect(more).toHaveAttribute("title", /Show the other 2 sessions at work/);
  await expect(more.locator("svg.i")).toHaveCount(1);
  await more.click();
  await expect(working.locator(":scope > .rm-list > li")).toHaveCount(6);
  await expect(working.locator(":scope > .rm-list")).toHaveClass(/gx-scroll/);
  await expect(more).toHaveAttribute("aria-label", "Show fewer sessions at work");
  // finished: four, and each change carries one mark, the merge; its other proof is in the hint
  const shelf = page.locator(".gx-col", { hasText: "Finished" });
  await expect(shelf.locator(":scope > .rm-list > li")).toHaveCount(4);
  await expect(shelf.locator(":scope > .gx-more")).toHaveAttribute("aria-label", "Show 2 more finished items");
  // the fleet report's 22 schedules: four, then the rest a click away
  const schedules = page.locator(".gx-panel", { hasText: "Schedules" });
  await expect(schedules.locator(".rm-line")).toHaveCount(4);
  await expect(schedules.locator(".gx-more")).toHaveAttribute("aria-label", "Show 18 more schedules");
  // finished work is one row at the owner's screen: title and mark on one line, the company under it
  // (measured by its parts, not pixels of the whole row, so a fallback font in CI reads the same)
  for (const row of await shelf.locator(".rm-list > li").all()) {
    const [title, mark, what] = await Promise.all([".rm-title", ".rm-mark", ".rm-what"].map((c) => row.locator(c).boundingBox()));
    // the mark sits beside the title, never wrapped under the row
    expect(mark!.x).toBeGreaterThanOrEqual(title!.x + title!.width - 1);
    expect(mark!.y).toBeLessThan(title!.y + title!.height);
    // two lines at most, never cut mid-word
    expect(what!.height).toBeLessThan(40);
    expect(await row.locator(".rm-editions, ul").count()).toBe(0);
  }
  const mark = shelf.locator(".rm-list > li").first().locator(".rm-mark");
  await expect(mark).toHaveText("✓ merged #205");
  expect((await mark.getAttribute("title"))!.match(/review approved · Reviewer · Ruth/g)).toHaveLength(1);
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
  // the problem in plain words, not the source file's name (the file is in the reviewer's notes)
  // the store's card says what it is (the same plain sentence), why you, what was checked and its pick; Why you asks instead of the question
  await expect(card.locator(".cd-what dd")).toHaveText("Reviewed 4 times and sent back 3 times. The last one found: started by hand, the lock screen falls back to the default colours (1 more point is still open).");
  await expect(card).not.toContainText(/`|agent-ready|\[new\]|Blocking finding/);
  await expect(card.locator(".ch-q")).toHaveCount(0);
  const pills = card.locator(".ch-pill");
  await expect(pills).toHaveText([/^Try again, narrower/, "Hand to the coordinator", "Drop it…"]);
  await expect(pills.first()).toHaveAttribute("title", /Builder · Max gets one more try scoped to the 2 points the last review left open/);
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
  // the summary carries what this is, what changed and why it matters, before the decision
  const sum = await tp.locator(".tp-sum dt").allInnerTexts();
  // (after the work's purpose line, when the store words it)
  expect(sum.slice(0, 4)).toEqual(["Purpose", "What this is", "What changed", "Why it matters"]);
  await expect(tp.locator(".tp-sum")).toContainText("Read the colours the theme command writes, and keep the defaults when there are none. The desktop already reads them there.");
  // the review counts agree: one count, one wording, on the summary and in the facts
  await expect(tp.locator(".tp-sum")).toContainText("Reviewed 4 times and sent back 3 times.");
  await expect(tp.locator(".tp-sum")).not.toContainText("lock.rs");
  await expect(tp.locator(".tp-facts")).toContainText("Reviewed 4 times and sent back 3 times");
  expect(await tp.innerText()).not.toMatch(/sent back twice|3 sent back/);
  await expect(tp.locator(".tp-ask .ch-does")).toHaveCount(3);
  // the change: what the ghost decided, and the ticket; no pull request yet
  await expect(tp.locator("[aria-label='The change']")).toContainText("Read the colours the theme command writes");
  await expect(tp.locator("[aria-label='The change']")).toContainText("No pull request yet");
  // ...and it links to the change itself: the branch the store names, as a compare page
  await expect(tp.getByRole("link", { name: "The change on its branch ↗" }))
    .toHaveAttribute("href", "https://github.com/example-co/app/compare/builder/gs-240-lock-colours");
  // the reviewer's points: still open first, each with its status, the file as data
  const pts = tp.locator(".tp-points li");
  await expect(pts.locator(".tp-st")).toHaveText(["New", "New", "Fixed"]);
  // each with a severity, apart from its status: an unfixed point of a turned-down review blocks
  await expect(pts.locator(".tp-sev")).toHaveText(["Blocking", "Blocking", "Should"]);
  for (const el of await pts.locator(".tp-st, .tp-sev").all()) expect(await el.getAttribute("title")).toMatch(/^(Blocking|Should|Nit|New|Fixed|Still open|Passed|Open): /);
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
  // Copy link is an icon button: its name, its hint, no word on it
  const copy = tp.getByRole("button", { name: "Copy link" });
  await expect(copy).toHaveClass(/gx-ib/);
  await expect(copy).toHaveText("");
  await expect(copy).toHaveAttribute("title", /^Copy link: /);
  await expect(copy.locator("svg.i")).toHaveCount(1);
  expect(o.errors).toEqual([]);
});

test("a working card keeps the last review's warning, in plain words, with the full review one step away", async ({ page }) => {
  await open(page, "shift", "room");
  const card = page.locator(".rm-card", { hasText: "Fix the signup confirm link" });
  // (led by the work's goal, in the lead's words, when the store has one)
  await expect(card.locator(".rm-phrase")).toHaveText("Old confirm links stop working. The last review sent it back: the confirm token is never checked "
    + "for expiry, so an old link still signs people in. Checks are running on the change.");
  await card.locator("a.rm-open").click();
  const tp = page.locator("section.tp");
  await expect(tp.locator(".tp-points li").first()).toContainText("The confirm token is never checked for expiry");
  await expect(tp.locator(".tp-points li").first().locator(".tp-sev")).toHaveText("Blocking");
});

test("a finished row's line of what changed is cut at a word's end, never mid-word", async ({ page }) => {
  await open(page, "shift-busy", "room");
  for (const what of await page.locator(".rm-done .rm-what").allInnerTexts()) {
    expect(what.trim()).not.toEqual("");
    if (what.endsWith("…")) expect(what).toMatch(/\w…$/);
  }
  // each finished change its own pull request and its own line
  const marks = await page.locator(".rm-done .rm-mark").allInnerTexts();
  expect(new Set(marks).size).toBe(marks.length);
  const whats = await page.locator(".rm-done .rm-what").allInnerTexts();
  expect(new Set(whats).size).toBe(whats.length);
});

test("every card wears a face, an age and the company: work, finished rows, answered items and questions", async ({ page }) => {
  await page.clock.setFixedTime(CONTRACT_NOW);
  await open(page, "shift", "room");
  const room = page.locator("section.room");
  await room.locator("section.rq .gx-more").click();
  const cards = room.locator(".rm-lanes .gx-card");
  expect(await cards.count()).toBeGreaterThan(5);
  for (const card of await cards.all()) {
    const what = (await card.innerText()).split("\n")[0];
    await expect(card.locator(".gx-face").first(), `${what}: a face`).toBeVisible();
    await expect(card.locator(".rm-when").first(), `${what}: an age`).toHaveText(/^(now|\d+[mhd])$/);
    await expect(card.locator(".ov-co").first(), `${what}: the company`).toHaveText("example-co");
  }
  // your own session wears a person, never a bare dot, and says who is editing
  const own = room.locator(".rm-card", { hasText: "Tidy the widget docs" });
  await expect(own.locator(".gx-face .gx-person svg")).toHaveCount(1);
  await expect(own.locator(".rm-phrase")).toHaveText("You are editing.");
  // who answered wears their initials on a round badge, their name in its hint
  const ans = room.locator(".rm-ans", { hasText: "Ada Example" }).locator(".gx-face");
  await expect(ans.locator(".gx-initials")).toHaveText("AE");
  await expect(ans).toHaveAttribute("title", "Ada Example: who answered");
  // every Finished row says what changed, in one line, never empty
  for (const what of await room.locator(".rm-done .rm-what").allInnerTexts()) expect(what.trim()).not.toEqual("");
  const captions = room.locator(".rm-done", { hasText: "Keep captions inside the portrait cut" }).locator(".rm-what");
  // a sentence too long for two lines ends at its last clause, so the line still makes sense on its own
  await expect(captions).toHaveText("Captions now wrap inside the portrait frame at both sizes.");
  await expect(captions).toHaveAttribute("title", "What changed: Captions now wrap inside the portrait frame at both sizes, so none spill past the cut.");
});

test("a passed point on the ticket's page: its own status, and no severity (a pass is no finding)", async ({ page }) => {
  await open(page, "shift", "c/example-co/s/GS-214");
  const pts = page.locator("section.tp .tp-points li");
  await expect(pts.locator(".tp-st")).toHaveText(["Passed", "Fixed"]);
  await expect(pts.nth(0).locator(".tp-sev")).toHaveCount(0);
  await expect(pts.nth(1).locator(".tp-sev")).toHaveText("Nit");
  // the finished row's proof and edition, one click from its row
  await expect(page.locator("section.tp .tp-facts")).toContainText("Edition 1 · 3 items");
  await expect(page.locator("section.tp .tp-facts")).toContainText("merged #205");
});

test("small text clears 4.5:1 on its surface in every world: the room, a ticket's page and the Command Center", async ({ page }) => {
  await page.setViewportSize({ width: 2000, height: 1125 });
  const worlds = ["wick", "mire", "tidewell", "rime", "sunder", "cinder", "lowtown", "highwind", "deepvein"];
  for (const [fixture, hash] of [["shift", "c/example-co"], ["shift", "c/example-co/s/GS-240"], ["command", "room"]]) {
    await open(page, fixture, hash);
    await expect(page.locator("section.room .gx-card").first()).toBeVisible();
    for (const w of worlds) {
      await page.evaluate((w) => { document.documentElement.dataset.world = w; }, w);
      const low = await page.evaluate(contrastFailures);
      expect(low, `${fixture} #${hash} in ${w}`).toEqual([]);
    }
  }
});

/** Every visible text in the room's cards whose colour is under 4.5:1 on the surface behind it. */
function contrastFailures(): string[] {
  const canvas = document.createElement("canvas").getContext("2d")!;
  const rgba = (c: string): number[] => {
    canvas.clearRect(0, 0, 1, 1);
    canvas.fillStyle = "#000";
    canvas.fillStyle = c;
    canvas.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data;
    return [r, g, b, a / 255];
  };
  const over = (top: number[], under: number[]) => [0, 1, 2].map((i) => top[i] * top[3] + under[i] * (1 - top[3])).concat(1);
  const lum = (c: number[]) => {
    const [r, g, b] = c.slice(0, 3).map((v) => { const s = v / 255; return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const surface = (el: Element | null): number[] => {
    const layers: number[][] = [];
    for (let e = el; e; e = e.parentElement) {
      const c = rgba(getComputedStyle(e).backgroundColor);
      if (c[3] > 0) layers.push(c);
      if (c[3] >= 1) break;
    }
    return layers.reverse().reduce((acc, l) => over(l, acc), rgba(getComputedStyle(document.body).backgroundColor));
  };
  const out: string[] = [];
  for (const el of document.querySelectorAll<HTMLElement>("section.room .gx-card *, section.room .gx-colhead *, section.room .tp-crumbs *, section.room .tp-meta *")) {
    const own = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent!.trim());
    const box = el.getBoundingClientRect();
    if (!own || box.width === 0 || getComputedStyle(el).visibility === "hidden") continue;
    const bg = surface(el);
    const fg = over(rgba(getComputedStyle(el).color), bg);
    const [a, b] = [lum(fg), lum(bg)];
    const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    if (ratio < 4.5) out.push(`${el.className || el.tagName} "${el.innerText.slice(0, 40)}" ${ratio.toFixed(2)}`);
  }
  return out;
}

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
  // the fold says where a pick goes (the phone and terminal ways sit beside it)
  await expect(money.locator(".rq-answer").first()).toHaveText("Your pick is sent as your answer");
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
  await expect(ov.locator(".ov-need", { hasText: "Which track for the trailer?" }).locator(".rq-answer").first()).toHaveText("Your pick is sent as your answer");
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

test("one session's story never shows on another's card: the busy room's docs cards carry their own sentence", async ({ page }) => {
  await open(page, "shift-busy", "room");
  const signup = page.locator(".rm-card", { hasText: "Fix the signup confirm link" });
  await expect(signup.locator(".rm-phrase")).toContainText("the confirm token is never checked for expiry");
  for (const k of [1, 2, 3]) {
    const docs = page.locator(".rm-card", { hasText: `Docs: page ${k} of the manual` });
    if ((await docs.count()) === 0) continue;   // capped in the column
    await expect(docs).not.toContainText("confirm token");
    await expect(docs.locator(".rm-phrase")).toHaveText("Writing the change.");
  }
  await page.locator(".gx-col", { hasText: "Working" }).first().locator(":scope > .gx-more").click();
  await expect(page.locator(".rm-card", { hasText: "Docs: page 3 of the manual" })).not.toContainText("confirm token");
});

test("a phone's fixed bars never cover a decision card's buttons once the card is in view", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const [fixture, hash, cards] of [["shift", "c/example-co", "section.rq .gx-decision"], ["command", "room", "section.ov .ov-need.gx-decision"]]) {
    await open(page, fixture, hash);
    await page.locator(cards).first().waitFor();
    const n = await page.locator(cards).count();
    expect(n).toBeGreaterThan(0);
    for (let i = 0; i < n; i++) {
      const card = page.locator(cards).nth(i);
      await card.evaluate((el) => el.scrollIntoView({ block: "center" }));
      const hits = await card.evaluate((el) => {
        const bars = [...document.querySelectorAll<HTMLElement>("body *")].filter((e) => {
          const p = getComputedStyle(e).position;
          const r = e.getBoundingClientRect();
          return (p === "fixed" || p === "sticky") && r.width > 0 && r.height > 0 && !el.contains(e) && !e.contains(el);
        }).map((e) => ({ name: e.className || e.tagName, r: e.getBoundingClientRect() }));
        const meet = (a: DOMRect, b: DOMRect) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
        return [...el.querySelectorAll<HTMLElement>(".ch-pill")].flatMap((p) => bars.filter((b) => meet(p.getBoundingClientRect(), b.r))
          .map((b) => `${p.innerText} under ${String(b.name).slice(0, 40)}`));
      });
      expect(hits, `${fixture} decision ${i}`).toEqual([]);
    }
  }
});

// The store's one card shape and the purpose line (agents #280; docs/shift.md, "On the Lab board"):
// What it is, Why you, What was checked, My pick, then the choices, the pick's marked on its button.
const PARTS = ["What it is", "Why you", "What was checked", "My pick"];

test("a stuck ticket's card is drawn from the store's card: four parts in order, the pick marked on its button", async ({ page }) => {
  const o = await open(page, "shift", "c/example-co");
  await page.locator("section.rq .gx-more").click();
  const card = page.locator(".rm-card.rm-needs_you", { hasText: "lock screen" });
  await expect(card.locator(".cd dt")).toHaveText(PARTS);
  await expect(card.locator(".cd dd")).toHaveText([
    /^Reviewed 4 times and sent back 3 times\. The last one found/,
    "Whether to spend more tries on it, hand it over or drop it is your call.",
    "Builder · Max tried 3 times; the reviewer sent it back 3 times.",
    "Try again, narrower The reviewer keeps finding rarer cases in the whole change; a smaller one usually passes.",
  ]);
  // the parts come before the choices, and the pick is on its own button, the amber one, never a separate action
  const parts = await card.locator(".cd").boundingBox(), buttons = await card.locator(".ch-pills").boundingBox();
  expect(parts!.y + parts!.height).toBeLessThanOrEqual(buttons!.y);
  const picked = card.locator(".ch-pill.ch-picked");
  await expect(picked).toHaveCount(1);
  await expect(picked).toContainText("Try again, narrower");
  await expect(picked.locator(".ch-mine")).toHaveText("My pick");
  await expect(picked).toHaveClass(/ch-amb/);
  await expect(picked).toHaveAttribute("title", /^My pick: Try again, narrower: /);
  await expect(card.locator(".ch-mine")).toHaveCount(1);
  // the purpose line under the title: the goal, then the state
  await expect(card.locator(".rm-purpose .pp-goal")).toHaveText("The lock screen follows the world.");
  await expect(card.locator(".rm-purpose .pp-state")).toHaveText("Sent back; waiting for your call.");
  // nothing raw on the card
  expect(await card.innerText()).not.toMatch(/`|\(untitled\)|ses_|GS-\d|Q-\d|retry_narrow|option-\d/);
  expect(o.errors).toEqual([]);
});

test("a ghost's question is drawn from its card too, and its pick marks the option's button", async ({ page }) => {
  await page.clock.setFixedTime(CONTRACT_NOW);
  await open(page, "shift", "c/example-co");
  const money = page.locator("section.rq .rq-card", { hasText: "music licence" });
  await expect(money.locator(".cd dt")).toHaveText(PARTS);
  await expect(money.locator(".cd-what dd")).toHaveText("One-time purchase of a music licence, standard web use");
  await expect(money.locator(".cd-why dd")).toHaveText("Only you decide money: nobody else may answer this.");
  await expect(money.locator(".cd-checked dd")).toHaveText("Two free tracks in the library fit the video's length.");
  await expect(money.locator(".cd-pick dd")).toHaveText("Use a free track A free track is enough for an internal demo.");
  await expect(money.locator(".ch-pill.ch-picked")).toHaveCount(1);
  await expect(money.locator(".ch-pill.ch-picked")).toContainText("Use a free track");
  // its cost and reach, and what holds on it, stay on their own lines (the judged rulings)
  await expect(money.locator(".rq-facts")).toHaveText("cost $24 · reaches 2 people: the founders");
  await expect(money.locator(".rq-hold")).toContainText("waits on you");
  expect(await money.innerText()).not.toMatch(/`|\(untitled\)|option-\d/);
});

test("a working card shows its purpose line and still says the review sent it back", async ({ page }) => {
  await open(page, "shift", "c/example-co");
  const signup = page.locator(".rm-card", { hasText: "Fix the signup confirm link" });
  // the goal leads the card's sentence; its state ("Checks are running.") is in the sentence already
  await expect(signup.locator(".rm-phrase .pp-lead")).toHaveText("Old confirm links stop working. ");
  await expect(signup.locator(".rm-phrase .pp-state")).toHaveCount(0);
  await expect(signup.locator(".rm-phrase")).toContainText("Old confirm links stop working. The last review sent it back: the confirm token is never checked for expiry");
  await expect(signup.locator(".cd")).toHaveCount(0);
  // the store's own facts (its goal the title's first words, a generic state) say no more than the card: no line
  const own = page.locator(".rm-card", { hasText: "Tidy the widget docs" });
  await expect(own.locator(".rm-purpose")).toHaveCount(0);
  await expect(own.locator(".rm-phrase")).toHaveText("You are editing.");
});

test("a store without the card shape keeps the board's own words: the sentence, the question, no pick", async ({ page }) => {
  const o = await open(page, "shift-older", "c/example-co");
  await page.locator("section.rq .gx-more").click();
  const card = page.locator(".rm-card.rm-needs_you", { hasText: "lock screen" });
  await expect(card.locator(".rm-phrase")).toHaveText("Reviewed 4 times and sent back 3 times. The last one found: started by hand, the lock screen falls back to the default colours (1 more point is still open).");
  await expect(card.locator(".ch-q")).toHaveText("Try once more, or stop here?");
  await expect(card.locator(".ch-pill")).toHaveText(["Try again, narrower", "Hand to the coordinator", "Drop it…"]);
  await expect(page.locator("section.room .cd")).toHaveCount(0);
  await expect(page.locator("section.room .ch-mine")).toHaveCount(0);
  await expect(page.locator("section.room .rm-purpose")).toHaveCount(0);
  const money = page.locator("section.rq .rq-card", { hasText: "music licence" });
  await expect(money).toContainText("One-time purchase of a music licence, standard web use");
  expect(o.errors).toEqual([]);
});

test("a ticket's page: a Purpose line with its stage at the top of the summary, and the card in Your decision", async ({ page }) => {
  await open(page, "shift", "c/example-co/s/GS-240");
  const sum = page.locator(".tp-sum");
  await expect(sum.locator("dt").first()).toHaveText("Purpose");
  const purpose = sum.locator("dd").first();
  await expect(purpose.locator(".pp-goal")).toHaveText("The lock screen follows the world.");
  await expect(purpose.locator(".pp-state")).toHaveText("Sent back; waiting for your call.");
  await expect(purpose.locator(".pp-stage")).toContainText("being built");
  await expect(purpose.getByRole("meter")).toHaveAttribute("aria-valuenow", "50");
  const ask = page.locator(".tp-ask");
  await expect(ask.locator(".tp-q")).toHaveText("Try once more, or stop here?");
  // Where it stands above already says what it is: the card's other three parts, then the choices
  await expect(ask.locator(".cd dt")).toHaveText(PARTS.slice(1));
  await expect(ask.locator(".ch-pill.ch-picked")).toContainText("Try again, narrower");
  expect(await page.locator("section.tp").innerText()).not.toMatch(/`|\(untitled\)|retry_narrow/);
  // without the store's words: no Purpose line, and the question in its old place
  await open(page, "shift-older", "c/example-co/s/GS-240");
  await expect(page.locator(".tp-sum dt").first()).not.toHaveText("Purpose");
  await expect(page.locator(".tp-ask .cd")).toHaveCount(0);
  await expect(page.locator(".tp-ask .ch-q")).toHaveText("Try once more, or stop here?");
});

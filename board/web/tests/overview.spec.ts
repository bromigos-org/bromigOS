// Every company at once (views/Overview.tsx; docs/shift.md, "The Command Center on the Lab board"),
// from the command fixtures, which the service's own code made (tests/contract/overview.json): the
// Shift place opens on All companies with the Command Center (Needs you, Going on now, Coming up,
// Done), the week calendar and the crew; every item wears its company's chip; the company chips
// narrow and never gate; it is read-only; a store older than these routes leaves each company's room.
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { open } from "./helpers";

test("the Command Center: every company, four columns, the crew by face", async ({ page }) => {
  const o = await open(page, "command", "room");
  await expect(page.locator(".ov-never")).toHaveCount(0);
  const ov = page.locator("section.ov");
  await expect(ov.locator(".gx-title")).toHaveText("All companies");
  await expect(ov.locator(".ov-cols > .gx-col")).toHaveCount(4);
  for (const h of ["Needs you", "Going on now", "Coming up", "Done"]) await expect(ov.locator(".gx-colhead", { hasText: h })).toBeVisible();
  // both companies, each item with its chip
  const needs = ov.locator(".ov-need");
  // two at once, so the page fits one screen; the rest a click away
  await expect(needs).toHaveCount(2);
  await ov.locator(".gx-col", { hasText: "Needs you" }).locator(".gx-more").click();
  await expect(needs).toHaveCount(6);
  await expect(needs.first()).toContainText("Decision");
  await expect(needs.first()).toContainText("Example Co");
  await expect(ov.locator(".ov-need", { hasText: "Example Labs" }).first()).toBeVisible();
  // the most urgent first: the decision that expires within a day, then the drafts and failures, a proposal last
  await expect(needs.first()).toHaveClass(/ov-u3/);
  await expect(needs.last()).toHaveClass(/ov-u0/);
  // a proposal waiting in the company's tracker intake
  await expect(ov.locator(".ov-need", { hasText: "Proposal in intake" })).toContainText("Proposal: cache the tracker index");
  // the job VECTOR drafted: when, what it reads, what it may write and its model, before the yes
  const draft = ov.locator(".ov-need", { hasText: "New job" });
  await expect(draft.locator(".ov-draft")).toContainText("mon 09:00");
  await expect(draft.locator(".ov-draft")).toContainText("reads the tracker · digest only · plan tokens");
  // read-only: where to answer, never a control that answers
  // the card never sends the owner away: its options are its choices, and it says the words go to VECTOR
  // the quiet line under the question says what waits on the answer
  await expect(needs.first().locator(".ov-waits")).toHaveText(/^The trailer's music waits on you( · expires (now|in \d+[mhd]))?$/);
  // the phone and command-line ways to answer are folded behind the card's Details (an icon with its name)
  const fold = needs.first().locator("details.rq-more");
  await expect(fold.locator(".rq-fold")).toBeHidden();
  await expect(fold.locator("summary")).toHaveAttribute("aria-label", /^Details: other ways to answer Q-\d+$/);
  await fold.locator("summary").click();
  await expect(fold.locator(".rq-answer").first()).toHaveText("Pick one: the card gives you the words for VECTOR");
  await expect(fold).toContainText("bromigos ghosts answer");
  await fold.locator("summary").click();
  await expect(ov.locator("form, input, textarea, button", { hasText: /approve|answer|yes|send|feedback/i })).toHaveCount(0);
  await expect(ov.locator(".ov-now")).toHaveCount(3);
  await expect(ov.locator(".ov-done")).toHaveCount(5);
  // the most important first: merged changes, then the doctor's finding, then the digests
  await expect(ov.locator(".ov-done").first()).toContainText("Merged");
  await expect(ov.locator(".ov-done").nth(2)).toContainText("Finding");
  // the crew strip: each ghost's portrait, served by the board itself, or its job's mark until it has one
  await expect(ov.locator(".gx-crew .gh-card").first().locator(".gx-face img, .gx-face .gx-job")).toHaveCount(1);
  await expect(ov.locator(".gx-crew .gh-name").first()).toHaveText(/^[A-Z][A-Za-z ]+ · [A-Z][A-Za-z]+$/);
  expect(await ov.innerText()).not.toMatch(/\b[Aa]n? (unlisted )?ghost\b(?!')/);
  // each company's room is one tap away
  await expect(ov.locator("a.ov-roomlink[href='#c/example-co']")).toBeVisible();
  for (const el of await ov.locator("a, button").all()) expect(await el.getAttribute("title")).toBeTruthy();
  expect(o.errors).toEqual([]);
  expect(await o.csp()).toEqual([]);
  const axe = await new AxeBuilder({ page }).analyze();
  expect(axe.violations.map((v) => v.id)).toEqual([]);
});

test("the Projects strip: one chip per active project, attention first, a hint on each, the tracker's view on click", async ({ page }) => {
  const o = await open(page, "command", "room");
  const strip = page.locator("section.ov .ov-projects");
  await expect(strip.locator(".ov-proj-head")).toContainText("Projects");
  await expect(strip.locator(".ov-proj-head")).toContainText("2 need attention");
  const chips = strip.locator(".ov-proj");
  // active projects only (a maintained one isn't a chip), those needing attention first, then by name
  await expect(chips).toHaveCount(3);
  await expect(chips.locator(".ov-proj-name")).toHaveText(["docs-site", "web-app", "cli-tool"]);
  const web = chips.filter({ hasText: "web-app" });
  await expect(web).toHaveClass(/ov-proj-attention/);
  await expect(web.locator(".ov-proj-n")).toHaveText(["2", "41d", "1"]);
  await expect(web).toHaveAttribute("title", /2 open bugs, 1 untriaged · last release 41 days ago, 3 commits waiting · 1 docs gap proposed/);
  await expect(web).toHaveAttribute("title", /Click to open the company's projects view/);
  await expect(web).toHaveAttribute("href", "https://tracker.example.com/example-co/projects/views/projects");
  await expect(web).toHaveAttribute("target", "_blank");
  await expect(chips.filter({ hasText: "docs-site" }).locator(".ov-proj-ci")).toHaveClass(/ov-ci-red/);
  await expect(chips.filter({ hasText: "docs-site" }).locator(".ov-proj-n").nth(1)).toHaveText("–");
  for (const el of await strip.locator("[title]").all()) expect(await el.getAttribute("title")).toBeTruthy();
  expect(o.errors).toEqual([]);
  const axe = await new AxeBuilder({ page }).include(".ov-projects").analyze();
  expect(axe.violations.map((v) => v.id)).toEqual([]);
});

test("the company chips narrow the view and never gate it", async ({ page }) => {
  await open(page, "command", "room");
  const ov = page.locator("section.ov");
  await ov.getByRole("button", { name: /^Example Labs/ }).click();
  await expect(ov.locator(".gx-title")).toHaveText("Example Labs");
  for (const card of await ov.locator(".ov-need, .ov-now, .ov-done").all()) await expect(card).toContainText("Example Labs");
  await ov.getByRole("button", { name: "All" }).click();
  await expect(ov.locator(".gx-title")).toHaveText("All companies");
  await expect(ov.locator(".ov-need")).toHaveCount(2);
  await expect(ov.locator(".gx-col", { hasText: "Needs you" }).locator(".gx-more")).toHaveAttribute("aria-label", "Show 4 more things that need you");
});

test("the week: seven days, every company's runs and deadlines, today's now line", async ({ page }) => {
  await open(page, "command", "room/calendar");
  const ov = page.locator("section.ov");
  await expect(ov.locator(".ov-wday")).toHaveCount(7);
  await expect(ov.locator(".ov-wday.today")).toHaveCount(1);
  await expect(ov.locator(".ov-wday.today .ov-nowline")).toBeVisible();
  // runs that happened, runs to come and a deadline, each with its company's dot
  await expect(ov.locator(".ov-cal.ov-k-ran").first()).toBeVisible();
  await expect(ov.locator(".ov-cal.ov-k-run").first()).toBeVisible();
  await expect(ov.locator(".ov-cal.ov-k-deadline").first()).toContainText("Q-41 expires");
  await expect(ov.locator(".ov-cal .ov-co-dot").first()).toBeVisible();
  // the company's tracker: a ticket's due date and a cycle's end, all day, with its progress
  await expect(ov.locator(".ov-cal.ov-k-due").first()).toContainText("EX-12 due: Ship the settings page");
  await expect(ov.locator(".ov-cal.ov-k-due").first()).toContainText("all day");
  await expect(ov.locator(".ov-cal.ov-k-cycle_end").first()).toContainText("5 of 12 done (42%)");
  // anyone else's due dates on a day are one line, with the first references
  await expect(ov.locator(".ov-cal.ov-k-due", { hasText: "23 tickets due" }).first()).toContainText("EX-20, EX-21, EX-22, EX-23, EX-24, …");
  // the signed-in person's own ticket: apart from the fold, said in words, and red while due
  const mine = ov.locator(".ov-cal.ov-yours").first();
  await expect(mine).toContainText("Yours: EX-13 due: Sign the hosting contract");
  const red = await mine.locator(".ov-state").evaluate((e) => getComputedStyle(e).color);
  const plain = await ov.locator(".ov-cal.ov-k-due:not(.ov-yours) .ov-st-due").first().evaluate((e) => getComputedStyle(e).color);
  expect(red).not.toEqual(plain);
  // an hourly job is one line a day, not 24
  await expect(ov.locator(".ov-wday.today .ov-cal", { hasText: "Shift doctor" })).toHaveCount(1);
  // what a run did says so in words, not colour alone
  await expect(ov.locator(".ov-cal.ov-k-ran", { hasText: "Mission Control" }).first()).toContainText("filed");
  // every job, metadata only
  const jobs = ov.locator(".ov-jobs");
  await expect(jobs.locator("tbody tr")).toHaveCount(15);
  await expect(jobs).toContainText("weekdays 07:00");
  await expect(jobs).toContainText("plan tokens");
  const axe = await new AxeBuilder({ page }).analyze();
  expect(axe.violations.map((v) => v.id)).toEqual([]);
});

test("the crew: by company, role, owned jobs, the week's work, success and cost tier", async ({ page }) => {
  await open(page, "command", "room/crew");
  const ov = page.locator("section.ov");
  await expect(ov.locator(".ov-crewgroup")).toHaveCount(2);
  const doc = ov.locator(".ov-crew", { hasText: "CI Doctor · Cole" }).first();
  await expect(doc).toContainText("CI doctor");
  await expect(doc).toContainText("owns CI doctor, CI doctor (public), Shift doctor");
  await expect(doc).toContainText("99%");
  await expect(doc).toContainText("plan tokens");
  // each ghost's plate in the company's tracker
  await expect(ov.locator(".ov-crew", { hasText: "Tester · Tess" }).first().locator(".ov-plate")).toContainText("on its plate: 2 tickets, 1 started, 1 due soon · EX-12, EX-14");
  // the tickets on the shared "any ghost" account: a card of their own
  await expect(ov.locator(".ov-anyghost")).toContainText("Any ghost");
  await expect(ov.locator(".ov-anyghost")).toContainText("15 tickets, 2 started, 3 due soon · EX-30");
});

test("connections: every company's rows, connected or not, and what each takes", async ({ page }) => {
  const o = await open(page, "command", "room/connections");
  const ov = page.locator("section.ov");
  await expect(ov.locator(".cn-company")).toHaveCount(2);
  const co = ov.locator(".cn-company[aria-label=\"Example Co's connections\"]");
  await expect(co.locator(".cn-card", { hasText: "Google Workspace" })).toContainText("As agents@example.com");
  await expect(co.locator(".cn-card", { hasText: "Claude account 1" })).toContainText("Back in");
  // the rest of a company's accounts are behind its expander, which says what it opens
  await co.getByRole("button", { name: /^Show \d+ more accounts$/ }).click();
  await expect(co.locator(".cn-card", { hasText: "Budget: studio" })).toContainText("140 of 500 credits this week");
  const labs = ov.locator(".cn-company[aria-label=\"Example Labs's connections\"]");
  await expect(labs.locator(".cn-needs_signin")).toContainText("Needs signing in again");
  await expect(labs.locator(".cn-card", { hasText: "Claude account 1" })).toContainText("Borrowed from Example Co");
  const github = labs.locator(".cn-card", { hasText: "GitHub" });
  await github.getByRole("button", { name: "What it takes" }).click();
  await expect(github).toContainText("Install the business's GitHub App");
  await expect(labs.locator(".cn-co")).toContainText(/[0-9]+ needs? you/);
  // every card explains itself on hover
  for (const card of await ov.locator(".cn-card").all()) expect(await card.getAttribute("title")).toBeTruthy();
  const axe = await new AxeBuilder({ page }).analyze();
  expect(axe.violations.map((v) => v.id)).toEqual([]);
  expect(o.errors).toEqual([]);
});

test("a Google card that needs the owner signs in again from the card, the customer-data question first", async ({ page }) => {
  await open(page, "accounts-act", "room/connections");
  const consent = "https://accounts.google.com/o/oauth2/v2/auth?client_id=web&state=abc";
  let asked: unknown = null;
  await page.route("**/api/shift/connect", async (r) => {
    asked = r.request().postDataJSON();
    await r.fulfill({ status: 202, contentType: "application/json", body: JSON.stringify({ schema: 1, status: "queued", id: "a".repeat(32), words: "…" }) });
  });
  await page.route(`**/api/shift/act/${"a".repeat(32)}`, (r) => r.fulfill({ contentType: "application/json",
    body: JSON.stringify({ schema: 1, id: "a".repeat(32), status: "sent", words: "Google's sign-in is ready.", auth_url: consent }) }));
  const card = page.locator(".cn-company[aria-label=\"Example Labs's connections\"] .cn-card", { hasText: "Google Workspace" });
  await card.getByRole("button", { name: "Sign in again" }).click();
  await expect(card).toContainText("Which folders, drives or calendars hold customers' material? They will not be read.");
  await card.getByRole("button", { name: "None of them" }).click();
  await expect(card.getByRole("link", { name: "Open Google's sign-in" })).toHaveAttribute("href", consent);
  expect(asked).toEqual({ company: "example-labs", connection: "google", customer_data: { none: true } });
  for (const el of await card.locator("a, button").all()) expect(await el.getAttribute("title")).toBeTruthy();
});

test("one rule: every card that needs you is counted, first and outlined", async ({ page }) => {
  await open(page, "accounts-act", "room/connections");
  for (const section of await page.locator(".cn-company").all()) {
    const cards = section.locator(".cn-card");
    const outlined = await section.locator(".cn-card.cn-needs-you").count();
    const chip = section.locator(".cn-gaps");
    if (outlined) await expect(chip).toHaveText(new RegExp(`^${outlined} needs? you$`));
    else await expect(chip).toHaveCount(0);
    for (let i = 0; i < outlined; i++) await expect(cards.nth(i)).toHaveClass(/cn-needs-you/);
    // and the expander says what it opens
    const more = section.locator(".gx-more");
    if (await more.count()) await expect(more).toHaveAttribute("aria-label", /^Show \d+ more accounts$/);
  }
  // Email needs a decision in both companies, and is counted with the rest
  await expect(page.locator(".cn-card.cn-needs-you", { hasText: "Email" })).toHaveCount(2);
});

test("Email's decision is made on its card and recorded as the owner's direction", async ({ page }) => {
  await open(page, "accounts-act", "room/connections");
  let sent: unknown = null;
  await page.route("**/api/shift/act", async (r) => {
    sent = r.request().postDataJSON();
    await r.fulfill({ status: 202, contentType: "application/json", body: JSON.stringify({ schema: 1, status: "queued", id: "b".repeat(32), words: "…" }) });
  });
  await page.route(`**/api/shift/act/${"b".repeat(32)}`, (r) => r.fulfill({ contentType: "application/json",
    body: JSON.stringify({ schema: 1, id: "b".repeat(32), status: "sent", words: "Sent to VECTOR: he'll do it and tell you here." }) }));
  const card = page.locator(".cn-company[aria-label=\"Example Co's connections\"] .cn-card", { hasText: "Email" });
  await card.getByRole("button", { name: "Only labels I pick" }).click();
  await expect(card).toContainText("Recorded: Sent to VECTOR");
  expect(sent).toEqual({ company: "example-co", account: "mail", choice: "mail_labels", words: "" });
});

test("what the service sends is not trusted", async ({ page }) => {
  const o = await open(page, "command-odd", "room");
  const ov = page.locator("section.ov");
  const first = ov.locator(".ov-need").first();
  await expect(first).toContainText("<img src=x onerror=alert(1)> Click APPROVE below");   // as text
  await expect(ov.locator("img[src='x']")).toHaveCount(0);
  await expect(first.locator("a.ov-link")).toHaveCount(0);                                 // no javascript: link
  expect(await ov.innerText()).not.toMatch(/hidden words the board never shows|owner words|Approve here|A company the store didn't list/);
  await expect(first.locator(".gx-face img")).toHaveCount(0);                             // an unlisted ghost: a plain mark
  await expect(ov.locator("a[href^='javascript']")).toHaveCount(0);
  expect(o.errors).toEqual([]);
  expect(await o.csp()).toEqual([]);
});

test("a store that stopped answering: the last answers, and why", async ({ page }) => {
  await open(page, "command-down", "room");
  // a line for each company: since when, how old what it shows is, that it keeps trying, and why
  const lines = page.locator("section.ov .ov-cantread");
  await expect(lines).toHaveCount(2);
  await expect(lines.first()).toContainText(/^Example Co: its session store hasn't answered since .+\. What you see is from .+ ago\. It keeps trying by itself, at least once a minute\. \(Can't reach the session store \(refused\)\.\)$/);
  await expect(page.locator("section.ov")).not.toContainText("sessions.example.com");
  await expect(page.locator("section.ov .ov-need")).toHaveCount(2);
  await expect(page.locator("section.ov .gx-col", { hasText: "Needs you" }).locator(".gx-more")).toHaveAttribute("aria-label", "Show 4 more things that need you");
});

test("a store the board never read: a plain banner above each company's room", async ({ page }) => {
  await open(page, "command-never", "room");
  const banner = page.locator(".ov-never");
  await expect(banner).toContainText("The board has never read the session store for example-co, example-labs");
  await expect(banner).toContainText("the token file can't be read");
  await expect(banner).toContainText("It keeps trying by itself");
  await expect(page.locator("section.room").first()).toBeVisible();
});

test("an older store: the Shift place stays on each company's room", async ({ page }) => {
  await open(page, "shift", "room");
  await expect(page.locator("section.room .gx-title")).toHaveText("example-co · the room");
  await expect(page.locator("section.ov")).toHaveCount(0);
});

test("a company's room links back to every company", async ({ page }) => {
  await open(page, "command", "c/example-co");
  await expect(page.locator("section.room .gx-title")).toHaveText("example-co · the room");
  await page.locator("section.room a[href='#room']", { hasText: "All companies" }).click();
  await expect(page.locator("section.ov .gx-title")).toHaveText("All companies");
});

test("Done on a busy week: failures and merges first, a job's digests one line a day, five at once and the rest inside the column", async ({ page }) => {
  await page.setViewportSize({ width: 2000, height: 1125 });
  const o = await open(page, "command-busy", "room");
  const done = page.locator("section.ov .gx-col", { hasText: "Done" });
  const cards = done.locator(".ov-done");
  await expect(cards).toHaveCount(5);
  await expect(cards.first()).toContainText("Model watch: the run failed");
  // its two failed runs today are one line
  await expect(cards.first()).toContainText("Failed 2 times today");
  await expect(cards.nth(1)).toContainText("Merged");
  const more = done.locator(".gx-more");
  await expect(more).toHaveAttribute("aria-label", /^Show \d+ more finished items$/);
  await more.click();
  // ten CI doctor runs today are one line
  const ci = cards.filter({ hasText: "CI doctor" });
  await expect(ci).toHaveCount(1);
  await expect(ci).toContainText("10 digests filed today");
  await expect(ci).toHaveAttribute("title", /ran 10 times, a digest each time, today/);
  await expect(cards.last()).toContainText("Digest filed");
  await expect(done.locator(".rm-list")).toHaveClass(/gx-scroll/);
  // the column scrolls inside itself; the page doesn't
  const pageScroll = await page.evaluate(() => document.scrollingElement!.scrollHeight - document.scrollingElement!.clientHeight);
  expect(pageScroll).toBeLessThanOrEqual(0);
  expect(o.errors).toEqual([]);
});

test("every Command Center card that needs you can be acted on from the card: a stuck ticket, a failed job, a proposal", async ({ page }) => {
  await open(page, "command", "room");
  const ov = page.locator("section.ov");
  await ov.locator(".gx-col", { hasText: "Needs you" }).locator(".gx-more").click();
  const failed = ov.locator(".ov-need", { hasText: "Failed run" });
  await expect(failed.locator(".ch-pill")).toHaveText(["Run it again", "Pause the job"]);
  const intake = ov.locator(".ov-need", { hasText: "Proposal in intake" });
  await expect(intake.locator(".ch-pill")).toHaveText(["Accept", "Decline…"]);
  // declining asks once, with a reason box, then gives the words for VECTOR
  await intake.locator(".ch-pill", { hasText: "Decline" }).click();
  await intake.getByLabel(/Why: a reason/).fill("Not this quarter");
  await intake.locator(".ch-confirm").getByRole("button", { name: "Decline" }).click();
  await expect(intake.locator(".ch-out q")).toHaveText("Decline EX-40. Not this quarter");
  const stuck = ov.locator(".ov-need", { hasText: "Stuck" });
  await expect(stuck.locator(".ch-pill")).toHaveText(["Try again, narrower", /^Hand to the coordinator/, "Drop it…"]);
  // the stuck card's why is in plain words, not the ledger's
  await expect(stuck).not.toContainText("Stuck ·");
});

test("the line under a question is one short line at the owner's screen: what waits, and until when", async ({ page }) => {
  await page.setViewportSize({ width: 2000, height: 1125 });
  await page.clock.setFixedTime(new Date("2026-11-30T18:00:00Z"));   // scripts/make-overview-contract.py NOW
  await open(page, "command", "room");
  const line = page.locator("section.ov .ov-need").first().locator(".ov-waits");
  await expect(line).toHaveText("The trailer's music waits on you · expires in 23h");
  // a single line box: its height is one line, and nothing is cut
  const { h, lh, cut } = await line.evaluate((el) => ({ h: el.getBoundingClientRect().height, lh: parseFloat(getComputedStyle(el).lineHeight) || 18,
    cut: el.scrollWidth > el.clientWidth }));
  expect(h).toBeLessThan(lh * 1.5);
  expect(cut).toBe(false);
});

// The store's one card shape and the purpose line (agents #280): every Command Center card that asks
// says why you, what was checked and the ghost's pick, then the choices, the pick's marked on its button.
test("Command Center cards are drawn from the store's card: the parts in order, the pick marked on its choice", async ({ page }) => {
  const o = await open(page, "command", "room");
  const ov = page.locator("section.ov");
  await ov.locator(".gx-col", { hasText: "Needs you" }).locator(".gx-more").click();
  // a ghost's question: its scope already says what waits, so Why you leads
  const track = ov.locator(".ov-need", { hasText: "Which track for the trailer?" });
  await expect(track.locator(".cd dt")).toHaveText(["Why you", "What was checked", "My pick"]);
  await expect(track.locator(".cd-pick dd")).toHaveText("House track It's ready now and costs nothing.");
  await expect(track.locator(".ch-pill.ch-picked")).toContainText("House track");
  await expect(track.locator(".ch-pill.ch-picked .ch-mine")).toHaveText("My pick");
  // a stuck ticket: what it is, why you, what was checked, the pick (here the coordinator), and its purpose line
  const stuck = ov.locator(".ov-need", { hasText: "Stuck" });
  await expect(stuck.locator(".cd dt")).toHaveText(["What it is", "Why you", "What was checked", "My pick"]);
  await expect(stuck.locator(".cd-what dd")).toHaveText("Stopped after its fix rounds: two checks still fail.");
  const picked = stuck.locator(".ch-pill.ch-picked");
  await expect(picked).toContainText("Hand to the coordinator");
  await expect(picked).toHaveClass(/ch-amb/);
  await expect(stuck.locator(".ch-pill.ch-amb")).toHaveCount(1);
  await expect(stuck.locator(".ch-q")).toHaveCount(0);
  // its goal; its state ("Stopped: two checks fail.") is in What it is already
  await expect(stuck.locator(".rm-purpose")).toHaveText("Sprites stay still on resize.");
  // a card the store gave none (a failed job) keeps the board's own words and no pick
  const failed = ov.locator(".ov-need", { hasText: "Failed run" });
  await expect(failed.locator(".cd")).toHaveCount(0);
  await expect(failed.locator(".ch-mine")).toHaveCount(0);
  expect(await ov.locator(".ov-need").allInnerTexts()).not.toContain(expect.stringMatching(/`|\(untitled\)|option-\d|retry_narrow/));
  expect(o.errors).toEqual([]);
});

test("a store without the card shape: the Command Center keeps the board's own words", async ({ page }) => {
  await open(page, "shift-older", "room");
  const ov = page.locator("section.ov");
  await ov.locator(".gx-col", { hasText: "Needs you" }).locator(".gx-more").click();
  const stuck = ov.locator(".ov-need", { hasText: "Stuck" });
  await expect(stuck.locator(".ch-q")).toHaveText("Try once more, or stop here?");
  await expect(stuck.locator(".ch-pill")).toHaveText(["Try again, narrower", "Hand to the coordinator", "Drop it…"]);
  await expect(ov.locator(".cd, .ch-mine, .rm-purpose")).toHaveCount(0);
});

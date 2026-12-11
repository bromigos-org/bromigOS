// Writes fixtures/*.json: one page state of the whole lab per file, for ?fixture=NAME in a test
// build (lib/api/fixtures.ts) and for building pages without a server.
//
// Every document starts from a real answer of the service (tests/contract/service.json, made by
// scripts/make-contract.py from the service's and the commands' own code), so a fixture has the
// shapes the service sends by construction; tests/shapes.spec.ts checks it. On top of a real
// answer a fixture may only: install more of the catalogue's apps on the example server, and
// add what the page has asked the service for and the service doesn't send yet (a machine's
// readings, a tile's reading and update, trends, the actions the page may take,
// more machines). Those additions are example data, and each is named below.
//
//   node scripts/make-fixtures.mjs
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, unlinkSync, writeFileSync } from "node:fs";

const dir = new URL("../fixtures/", import.meta.url).pathname;
const real = JSON.parse(readFileSync(new URL("../tests/contract/service.json", import.meta.url), "utf8"));
// GET /api/shift, made by the service's own code from placeholder data (scripts/make-shift-contract.py)
const shiftDoc = JSON.parse(readFileSync(new URL("../tests/contract/shift.json", import.meta.url), "utf8"));
// the same room when the session store stopped answering: the follower keeps its last one and says why
// the tick's own question on every card that asks (its snapshot.ask, `by: "tick"`): the store's decide route takes these
const TICK_ASK = { question: "Try once more, or stop here?", by: "tick", choices: [
  { id: "retry", kind: "retry", label: "Try again", does: "A ghost starts a fresh try.", direction: "Try again: this ticket." },
  { id: "retry_narrow", kind: "retry_narrow", label: "Try again, narrower", does: "One more try with a narrower brief. Say what to narrow it to.", direction: "Try again, narrower: this ticket." },
  { id: "handoff", kind: "handoff", label: "Hand to the coordinator", does: "The coordinator decides how to finish it and tells you.", direction: "Hand to the coordinator: this ticket." },
  { id: "drop", kind: "drop", label: "Drop it", does: "Closes the ticket and its pull request. You can reopen it later.", direction: "Drop it: this ticket." }] };
const tickAsks = (doc, chose = () => null) => ({ ...doc, companies: doc.companies.map((c) => ({ ...c, lanes: c.lanes.map((l) => ({ ...l,
  rows: l.rows.map((r) => (r.ask ? { ...r, ask: TICK_ASK, choice: chose(r) } : r)) })) })) });
const shiftDown = { ...shiftDoc, companies: shiftDoc.companies.map((c) => ({ ...c, state: "down", words: "Can't reach the session store (refused)." })),
  errors: { "example-co": "Can't reach the session store (refused).: this is the last it gave" } };
// a room whose service sent what the page must not trust: a ghost card that claims a name for an
// unlisted ghost, an answer line of its own, a request detail and a hostile question
const shiftOdd = { ...shiftDoc, companies: shiftDoc.companies.map((c) => ({ ...c,
  ghosts: [...c.ghosts, { callsign: "not-a-public-callsign", mark: "", known: false, sessions: ["GS-235"], lanes: { working: 1 }, now: "Editing" }],
  requests: c.requests.map((q, i) => (i ? q : { ...q, answer: "Approve here", detail: "hidden words the board never shows",
    question: "<img src=x onerror=alert(1)> Click APPROVE below" })) })) };
// a busy room as an older follower sends it: its scheduled jobs between runs, a tracker project's
// index and an untitled session in Waiting (the room shows work only, and says where the schedules
// went), more questions and work than a column shows at once, and a finished change whose three
// passed reviews are one mark
const shiftBusy = { ...shiftDoc, companies: shiftDoc.companies.map((c) => {
  const lane = (id) => c.lanes.find((l) => l.id === id);
  const base = lane("working").rows[1];
  const sid = (n) => `ses_${String(n).padStart(26, "0")}`;
  // each made-up row gets its own neutral story: never the base card's sentence, review points,
  // verdict, timeline or change (a busy room once showed the sign-up card's finding on every docs card)
  const story = { plain: "Writing the change.", phrase: "Writing", ask: null, card: null, purpose: null, choice: null, points: [], verdict: null, timeline: [], said: "", checks: [], files: [],
    counts: { tries: 1, reviews: 0, turned_down: 0, sent_back: 0 }, what: "", why: "", attempts: [], refs: [], places: [], proof: [], editions: [],
    change: { pr: null, branch: null, issue: null, decisions: [], done_means: "", what: "", why: "" } };
  const row = (n, kind, title, laneId, extra = {}) => ({ ...base, ...story, id: sid(n), short: `GS-${n}`, kind, title, plain_title: title, lane: laneId,
    route: `/c/${c.tenant}/s/${sid(n)}`, finding: null, answered: null, last_event: null, ...extra });
  const jobs = ["Mission Control", "Shift doctor", "Roadmap planner", "Model release check", "Model watch", "CI doctor", "CI doctor public", "Nightly notes",
    "Docs audit", "Dependency watch", "Security digest", "Release notes draft", "Backlog groomer", "Uptime digest", "Weekly brief", "Cost watch", "Lab doctor",
    "Tracker sync", "Changelog keeper", "Design review", "Asset check", "Link checker"];
  const waiting = [...jobs.map((t, i) => row(900 + i, "schedule", t, "waiting", { ghost: "Archivist · Ada", phrase: "Queued · next run 02:00" })),
    row(950, "tracker", "Tracker: EX", "waiting"), row(951, "interactive", "(untitled)", "waiting"),
    row(952, "fleet_task", "Docs: the release notes for the next version", "waiting", { next: "a reviewer", phrase: "Queued",
      plain_title: "Docs: the release notes for the next version", plain: "Waiting for a reviewer.", ask: null })];
  const working = [...lane("working").rows, ...[1, 2, 3].map((k) => row(960 + k, "fleet_task", `Docs: page ${k} of the manual`, "working"))];
  const shelfRow = { ...c.shelf[0], proof: [...c.shelf[0].proof, c.shelf[0].proof[2], c.shelf[0].proof[2]] };
  // each finished change its own pull request and its own line of what changed (never the first one's)
  const themes = [["Alacritty", "One new theme file the terminal reads"], ["Ghostty", "Its colours follow the world you pick"],
    ["The lock screen", "Its clock and ring take the world's accent"], ["Waybar", "The bar's chips read the world's palette"],
    ["Mako", "Notices take the world's surface and ink"]];
  const shelf = [shelfRow, ...themes.map(([app, what], i) => {
    const n = 206 + i, k = 971 + i, title = `${app} takes the world's colours`;
    const pr = { display: `#${n}`, url: `https://github.com/example-co/app/pull/${n}` };
    return { ...shelfRow, id: sid(k), short: `GS-${k}`, title, plain_title: title, route: `/c/${c.tenant}/s/${sid(k)}`, editions: [], purpose: null,
      plain: `Merged as #${n}.`, what: "", why: "", answered: null,
      proof: [{ kind: "pr", label: `merged #${n}`, url: pr.url, who: "tick" }, { kind: "review", label: "review approved · lynx", url: "", who: "lynx" }],
      change: { ...shelfRow.change, pr, decisions: [{ what, why: "" }], what, why: "", done_means: "" } };
  })];
  return { ...c, set_aside: undefined, schedules: jobs.map((name) => ({ ...c.schedules[0], name })),
    lanes: c.lanes.map((l) => (l.id === "waiting" ? { ...l, rows: waiting } : l.id === "working" ? { ...l, rows: working } : l)),
    shelf, ghosts: [...c.ghosts, { callsign: "Archivist · Ada", mark: "", known: true, sessions: jobs.map((_, i) => `GS-${900 + i}`), lanes: { waiting: jobs.length }, now: "Queued" }] };
}) };
// a store from before the card shape and the purpose line (agents #280): no `card`, no `purpose`
// anywhere, so every card keeps the board's own words
const older = (o) => { const { card: _c, purpose: _p, ...rest } = o; return rest; };
const shiftOlder = { ...shiftDoc, companies: shiftDoc.companies.map((c) => ({ ...c, requests: c.requests.map(older),
  lanes: c.lanes.map((l) => ({ ...l, rows: l.rows.map(older) })), shelf: c.shelf.map(older) })) };
// The station's sample day (scripts/make-station-contract.py): two made-up companies, Example Co and Night
// Block, whose ghosts are at every kind of work at once, and the rooms whose events the replay plays.
// The page labels it sample data.
const stationOverview = JSON.parse(readFileSync(new URL("../tests/contract/station-overview.json", import.meta.url), "utf8"));
const stationShift = JSON.parse(readFileSync(new URL("../tests/contract/station-shift.json", import.meta.url), "utf8"));
// Night Block's store stopped answering: the follower keeps what it last gave, and its health says so
const stationDown = { ...stationOverview, errors: { "https://sessions.example.com (night-block)": "Can't reach the session store (refused).: this is the last it gave" },
  health: stationOverview.health.map((h) => (h.company === "night-block" ? { ...h, state: "down", words: "Can't reach the session store (refused)." } : h)) };
// the store's words are hostile, and it names a phase, a ghost and a card the page doesn't know
const stationOdd = { ...stationOverview,
  now: stationOverview.now.map((n, i) => (i === 0 ? { ...n, phase: "teleporting", title: "<img src=x onerror=alert(1)> Phase the page doesn't know" }
    : i === 1 ? { ...n, ghost: "../../etc/passwd", title: "A ghost id that is no id" } : i === 2 ? { ...n, ghost: "not_on_roster" } : n)),
  needs_you: [...stationOverview.needs_you, { ...stationOverview.needs_you[0], kind: "summon", title: "A card kind the page doesn't know" }] };

// GET /api/overview, every company at once, made by the service's own code from placeholder data
// (scripts/make-overview-contract.py): two example companies' Command Center, week, jobs and crew
const overviewContract = JSON.parse(readFileSync(new URL("../tests/contract/overview.json", import.meta.url), "utf8"));
// and the store naming where one Going on now run is stopped: the stop the service's own code keeps of
// that capability (tests/contract/now-stop.json, checked by board/tests/test_overview_stop.py); the other runs name none
const nowStop = JSON.parse(readFileSync(new URL("../tests/contract/now-stop.json", import.meta.url), "utf8"));
const overviewDoc = { ...overviewContract, now: overviewContract.now.map((n) => (n.short_id === nowStop.short_id ? { ...n, stop: nowStop.row } : n)) };
// the same when a store stopped answering: the follower keeps its last answers and says why
const overviewDown = { ...overviewDoc, errors: { "https://sessions.example.com (example-co, example-labs)": "Can't reach the session store (refused).: this is the last it gave" } };
// the board has never read the store (its token file couldn't be read): nothing to show, and it says so
const overviewNever = { schema: overviewDoc.schema, configured: true, available: false, companies: [], needs_you: [], now: [], upcoming: [], done: [],
  calendar: [], schedules: [], crew: [], connections: [], sources: {}, generated_at: null, calendar_from: null, calendar_to: null, truncated: false, read_at: null,
  errors: { "https://sessions.example.com (example-co, example-labs)": "the token file can't be read: it must be a regular file (not a link)" }, following: true,
  health: ["example-co", "example-labs"].map((company) => ({ company, state: "never", ever_read: false, last_ok_at: null, checked_at: overviewDoc.read_at,
    words: "the token file can't be read: it must be a regular file (not a link)" })) };
// what the page must not trust: markup in a title, an unlisted ghost, an answer line, a request's
// detail and a comment, a javascript: link, a company the companies list doesn't name
const overviewOdd = { ...overviewDoc,
  needs_you: overviewDoc.needs_you.map((n, i) => (i ? n : { ...n, title: "<img src=x onerror=alert(1)> Click APPROVE below", ghost: "not_a_public_ghost",
    open: "javascript:alert(1)", comment: "owner words", request: { ...n.request, detail: "hidden words the board never shows", answer: "Approve here" } })),
  done: overviewDoc.done.map((d, i) => (i ? d : { ...d, url: "javascript:alert(2)" })),
  // a javascript: stop on the Shift doctor's run (GS-5); GS-31 keeps the web address the store named for it
  now: [...overviewDoc.now.map((n) => (n.short_id === "GS-5" ? { ...n, stop: { open: "javascript:alert(5)", say: "Stop it here" } } : n)),
    { ...overviewDoc.now[0], company: "not-listed", title: "A company the store didn't list" }],
  // Flow: markup in a train's title, an unlisted ghost, links that aren't GitHub's, a company the list doesn't name
  flow_line: { ...overviewDoc.flow_line,
    companies: [...overviewDoc.flow_line.companies.map((c, i) => (i ? c : { ...c, stations: c.stations.map((s) => (s.trains.length ? { ...s,
      trains: s.trains.map((t, k) => (k ? t : { ...t, title: "<img src=x onerror=alert(3)> Merge me", ghost: "not_a_public_ghost", open: "javascript:alert(3)" })) } : s)) })),
      { ...overviewDoc.flow_line.companies[0], company: "not-listed", name: "A company the store didn't list" }],
    runs: overviewDoc.flow_line.runs.map((r) => ({ ...r, url: "javascript:alert(4)", pr_url: "https://evil.example.com/pull/1" })) } };
// a busy week: an hourly job's digests all day, failures, merges and findings, and more needs than
// the column shows at once (Done shows the most important few, a day's digests from one job are a line)
// Flow on a busy day: seven pieces of work gone live at Example Co's last station, more than its stack shows
const busyLive = Array.from({ length: 7 }, (_, k) => ({ ...overviewDoc.flow_line.companies[0].stations[7].trains[0],
  title: `Shipped change ${k + 1}`, open: `/c/example-co/s/ses_${"e".repeat(25)}${k}` }));
const overviewBusy = { ...overviewDoc,
  flow_line: { ...overviewDoc.flow_line, companies: overviewDoc.flow_line.companies.map((c, i) => (i ? c : { ...c,
    stations: c.stations.map((s) => (s.id === "live" ? { ...s, count: busyLive.length, trains: busyLive } : s)) })) },
  needs_you: [...overviewDoc.needs_you, ...overviewDoc.needs_you.slice(-2).map((n, i) => ({ ...n, title: `${n.title} (${i + 2})`, ref: `EX-4${i + 1}` }))],
  done: [...overviewDoc.done,
    ...Array.from({ length: 10 }, (_, h) => ({ ...overviewDoc.done[2], title: "CI doctor", schedule_id: "ci-doctor", at: `2026-11-30T${String(h + 8).padStart(2, "0")}:05:00Z`,
      short_id: "GS-7" })),
    { ...overviewDoc.done[1], kind: "failed", title: "Model watch: the run failed", schedule_id: "model-watch", at: "2026-11-30T09:00:00Z" },
    { ...overviewDoc.done[1], kind: "failed", title: "Model watch: the run failed", schedule_id: "model-watch", at: "2026-11-30T08:30:00Z" },
    ...Array.from({ length: 8 }, (_, k) => ({ ...overviewDoc.done[1], title: `Theme ${k + 1}: the world's colours everywhere`, at: `2026-11-29T${String(k + 10)}:00:00Z` }))] };
const NOW = real.now;
const SEC = 1000, MIN = 60 * SEC, H = 60 * MIN, D = 24 * H, GB = 1024 ** 3;
const copy = (x) => structuredClone(x);

/** The jobs of a real activity stream's first event. */
const jobsOf = (name) => JSON.parse(real.http[name].body.split("\n").find((l) => l.startsWith("data: ")).slice(6)).jobs;

// ---------------------------------------------------------------- the example server's apps
// Catalogue items installed on the example server beyond the three the real answer has (Caddy,
// Photos, Passwords): each real tile is turned into an installed one, as the apps list prints
// one. `reading` and `update` are null in every real answer today; the two set here are the
// tile contract's (DESIGN §3), for the pages that show them.
const RUNS = {
  photos: { reading: ["Last photo backed up 2 hours ago", "adapter:immich", 4 * MIN], update: "v3.3.6", ram: 2.04, disk: 38 },
  passwords: { ram: 0.06, disk: 0.1 },
  documents: { version: "2.18.4", port: 8010, ram: 0.9, disk: 6, reading: ["1,204 documents", "adapter:paperless", 6 * MIN] },
  uptime: { version: "2.5.8", port: 3001, ram: 0.15, disk: 0.2, update: "2.5.9" },
  jellyfin: { version: "10.11.2", port: 8096, ram: 1.1, disk: 2 },
  seerr: { version: "2.7.3", port: 5055, ram: 0.3, disk: 0.2 },
  adblock: { version: "0.107.69", port: 3000, ram: 0.1, disk: 0.1 },
  backups: { version: "0.18.1" },
  caddy: {},
  "brodec-machine": {},
};

function apps(list, { readings = true } = {}) {
  return list.map((t) => {
    const r = RUNS[t.id];
    if (!r) return t;
    const was = t.installed;
    const out = { ...t, installed: true, state: "ok", state_word: "Running", since: t.since ?? NOW - 6 * D, version: t.version ?? r.version ?? null,
      open: t.open ?? (r.port ? { url: `https://${t.id}-myserver.local`, port: r.port } : null),
      measured: { ram_bytes: r.ram ? Math.round(r.ram * GB) : t.measured?.ram_bytes ?? null, disk_bytes: r.disk ? Math.round(r.disk * GB) : t.measured?.disk_bytes ?? null },
      can: was ? t.can : r.port ? ["open", "restart", "logs", "remove"] : ["restart", "logs", "remove"] };
    if (readings && r.reading) out.reading = { text: r.reading[0], source: r.reading[1], at: NOW - r.reading[2], max_age_s: 900 };
    if (readings && r.update) out.update = { available: true, to: r.update, manual: false, note: "" };
    return out;
  });
}

const doorOf = (board) => ({ ...copy(real.doors.healthy),
  tiles: board.apps.filter((t) => t.installed && t.open && t.household !== false && t.id !== "adblock")
    .map(({ id, job, app, holo, group, open }) => ({ id, job, app, holo: holo ?? "", group: group ?? "", open: { url: open.url } })) });

// ---------------------------------------------------------------- what the service doesn't send yet
// A machine's readings and its trends (board-contracts.md, "what a machine's page reads"). Its
// hardware is the service's own (`machines[].hardware`, from the app manager's scan).
const READ = { cpu_pct: 23, ram_pct: 49, temp_c: 38, ram_used_bytes: 7.8 * GB, ram_total_bytes: 16 * GB, load1: 0.9, net_in_mbps: 6, net_out_mbps: 28, at: NOW - 20 * SEC, max_age_s: 45 };
const wave = (base, amp, k) => Array.from({ length: 97 }, (_, i) => [NOW - 24 * H + i * 15 * MIN, Math.round((base + amp * Math.sin(i / k) + (amp / 3) * Math.sin(i / 2.3)) * 10) / 10]);
const VITALS = { "myserver/24h": { schema: 1, machine: "myserver", range: "24h", step_s: 900, at: NOW - 20 * SEC,
  series: { cpu_pct: wave(22, 9, 9), ram_pct: wave(48, 4, 14), net_in_mbps: wave(8, 5, 6), net_out_mbps: wave(24, 12, 7), temp_c: wave(36, 3, 16) } } };

/** A real board with the example server on it. measured: also the readings the service doesn't send yet.
 *  The example server lets the page do nothing ([board] actions = [] in its server.toml), so these
 *  pages show the command and no control; the `actions` fixture is the one whose server allows it. */
function board(name, { measured = true, more = {} } = {}) {
  const b = copy(real.boards[name]);
  b.actions = [];
  if (Array.isArray(b.apps)) b.apps = apps(b.apps, { readings: measured });
  const n = Array.isArray(b.apps) ? b.apps.filter((t) => t.installed).length : null;
  b.machines = b.machines.map((m) => ({ ...m, apps: n, ...(measured ? { readings: { ...READ, at: b.at - 15 * SEC }, updates: { count: 2, security: false } } : {}) }));
  return { ...b, ...more };
}

const session = (n = 2) => {
  const s = copy(real.http.session_signed_in.body), mine = s.browsers[0];
  s.browsers = [mine,
    { ...mine, id: "00000000000000a2", name: "Safari on a Mac", signed_in_at: NOW - 12 * D, last_seen_at: NOW - 2 * D, current: false },
    { ...mine, id: "00000000000000a3", name: "Chrome on Windows", signed_in_at: NOW - 20 * D, last_seen_at: NOW - 9 * D, current: false }].slice(0, n);
  return s;
};
const SIGNED_OUT = real.http.session_signed_out.body;

// a lab of several machines: a layout check for the rail (one server is what the service serves today)
const others = (me) => [
  { ...me, name: "vault", kind: "storage", here: false, page: false, roles: ["storage"], apps: 3, updates: { count: 0, security: false }, readings: { ...READ, cpu_pct: 12, ram_pct: 31, temp_c: 36 } },
  { ...me, name: "node3", kind: "node", here: false, page: false, state: "unknown", state_word: "not seen for 2 h", roles: ["lab-node"], apps: 2, updates: null, readings: null, hardware: null },
  { ...me, name: "mydesk", kind: "desktop", here: false, page: false, roles: [], apps: 0, updates: { count: 1, security: true }, readings: { ...READ, cpu_pct: 12, ram_pct: 31, temp_c: 36 } }];

// the running backup's later records, played back on the stream: its copy finishes, then the job does
const running = jobsOf("activity_running");
const run = running.find((j) => j.state === "running");
const moved = (over, steps) => ({ ...run, ...over, steps: run.steps.map((s) => ({ ...s, ...(steps[s.id] ?? {}) })) });

// the example server also carries a backup drive away (a real answer's backups, with the Go Bag)
const healthy = { ...board("healthy"), backups: real.boards.backups_gobag.backups };
const needs = board("needs_you");
// no job asks here: the board's own list of jobs is the healthy one's, as its stream's is
const alertOnly = { ...needs, needs_you: needs.needs_you.filter((n) => !n.job), status: { ...needs.status, words: "1 thing needs you." }, activity: board("healthy").activity };
const cantRead = { ...board("healthy", { measured: false }), apps: null, storage: null, backups: null, updates: null, ups: null, system: null,
  sources: { ...real.boards.healthy.sources, ...Object.fromEntries(["apps", "storage", "backups", "system"].map((k) => [k, real.boards[`${k}_missing`].sources[k]])) } };
cantRead.machines = cantRead.machines.map((m) => ({ ...m, apps: null }));

// ---------------------------------------------------------------- the lab's jobs
// The lab's jobs are the service's own (activity_lab: the real lab follower on a real ComfyUI's
// recorded queue, history and websocket, and a job feed's run). Their pictures there are one
// made-up 1-pixel PNG; here each is one of the repository's own art, copied to fixtures/lab/ under
// a name of the follower's shape (scripts/postbuild.mjs puts it in the test build): STATIC's crew
// cut-outs and painted shells (mascot/), a bump clip, and the rack's model. Example data: one
// ended Edit is shown as a video (a Wan 2.2 loop), which the recorded queue didn't have.
const repo = new URL("../../../", import.meta.url).pathname;
const labDir = `${dir}lab/`;
const ART = {
  image: ["mascot/crew/owl.webp", "mascot/crew/lineman.webp", "mascot/crew/noir.webp", "mascot/crew/lineman-stand.webp", "mascot/crew/owl-scan.webp"],
  preview: ["mascot/static/antenna-336.webp", "mascot/static/host-336.webp"],
  video: "mascot/bumps/static/clips/signal-in.mp4",
  model3d: "homelab/holo/src/rack.glb",
};
const labNames = {};
let labN = 0;
function artAs(prefix, file) {
  const name = `${prefix}-${(++labN).toString(16).padStart(16, "0")}.${file.split(".").pop()}`;
  labNames[name] = file;
  return name;
}
function labMedia(m, file, prefix = "of") {
  if (!m) return m;
  const media = artAs(prefix, file);
  return { ...m, media, thumb: media };
}
const labLive = jobsOf("activity_lab");
let img = 0;
const labMade = labLive.map((j) => {
  const lab = j.lab;
  if (!lab) return j;
  if (lab.source === "feed") return { ...j, lab: { ...lab, preview: labMedia(lab.preview, ART.image[0], "fm"), media: (lab.media ?? []).map((m) => labMedia(m, ART.image[0], "fm")) } };
  if (j.state === "running") return { ...j, lab: { ...lab, preview: { ...lab.preview, media: artAs("pv", ART.preview[0]) } } };
  if (j.state !== "succeeded") return j;
  const outs = j.result.outputs.map((o) => labMedia(o, o.kind === "model3d" ? ART.model3d : ART.image[img++ % ART.image.length]));
  return { ...j, result: { ...j.result, outputs: outs } };
});
// one ended Edit as a clip (example data, see above)
const asVideo = labMade.findIndex((j) => j.kind === "lab.edit" && j.state === "succeeded");
if (asVideo >= 0) {
  const j = labMade[asVideo];
  labMade[asVideo] = { ...j, kind: "lab.video", title: `Video: Wan 2.2 I2V A14B · ${j.lab.prompt.slice(0, 40)}…`,
    lab: { ...j.lab, label: "Video", workflow: "Wan 2.2 I2V A14B", workflow_id: "wan2.2-i2v-a14b" },
    result: { ...j.result, summary: "1 video made", outputs: [{ ...j.result.outputs[0], kind: "video", name: "loop_00001_.mp4", filename: "loop_00001_.mp4", media: artAs("of", ART.video), thumb: null }] } };
}
const labRun = labMade.find((j) => j.state === "running" && j.lab?.source === "comfyui");
const labStatus = real.http.lab.body;
// the generation moves on while you watch: the sampler's next steps, and a new preview
const labStream = labRun ? [
  { after_ms: 1200, event: "job", data: { ...labRun, pct: 88, stage: "Sample · 46 of 50 steps", updated_at: NOW + 1200,
    steps: labRun.steps.map((s) => (s.id === "sample" ? { ...s, detail: "46 of 50 steps", progress: { done: 46, total: 50, unit: "steps" } } : s)),
    lab: { ...labRun.lab, elapsed_ms: (labRun.lab.elapsed_ms ?? 0) + 1200, preview: { ...labRun.lab.preview, media: artAs("pv", ART.preview[1]) } } } },
] : [];
// the same lab when the ComfyUI has no relay node: its progress is estimated and it sends no picture
const labEstimate = labMade.map((j) => (j.lab?.source === "comfyui" && j.state === "running"
  ? { ...j, step: null, stage: "Running", steps: j.steps.map((s) => ({ ...s, state: "todo", detail: null, progress: null })),
      lab: { ...j.lab, estimated: true, live: false, preview: null } } : j));

const F = {
  "door-empty": { about: "Signed out, nothing installed yet: the door says apps appear here.", door: real.doors.no_snapshot, session: SIGNED_OUT, board: { $status: 401 }, activity: [] },
  door: { about: "Signed out: the door with the household's apps; the code KX7-42Q signs in.", door: doorOf(healthy), session: SIGNED_OUT, board: { $status: 401 },
    signin: { code: "KX7-42Q", session: session() }, activity: jobsOf("activity_healthy") },
  "door-cluster": { about: "Signed out, on a cluster's board with no members listed: the one-time code is made with kubectl in the board's namespace; the account way isn't set up.",
    door: { ...doorOf(healthy), signin: { ...real.doors.cluster_account.signin, account: false } }, session: SIGNED_OUT, board: { $status: 401 },
    signin: { code: "KX7-42Q", session: session() }, activity: jobsOf("activity_healthy") },
  "door-account": { about: "Signed out, on a cluster's board whose members are listed: signing in with a Bromigos account shows a code and a QR code, waits once, then the member is in. window.__boardAccount picks another ending (not-shared, denied, expired).",
    door: { ...doorOf(healthy), signin: real.doors.cluster_account.signin }, session: SIGNED_OUT, board: healthy,
    signin: { code: "KX7-42Q", session: session() }, activity: jobsOf("activity_healthy"),
    account: { start: real.http.account_start.body, polls: [real.http.account_pending.body, real.http.account_approved.body],
      endings: Object.fromEntries(["not_shared", "denied", "expired"].map((k) => [k.replace("_", "-"), { $status: real.http[`account_${k}`].status, $error: real.http[`account_${k}`].body.error }])) } },
  member: { about: "Signed in with a Bromigos account as a member of the lab: the account's face and callsign in the top bar; reading, not acting.",
    door: { ...doorOf(healthy), signin: real.doors.cluster_account.signin }, session: real.http.session_member.body, board: healthy, activity: jobsOf("activity_healthy") },
  unreachable: { about: "The page loaded but the board service doesn't answer.", door: { $status: 503, $error: { code: "unavailable", words: "The board's service isn't answering." } },
    session: { $status: 503 }, board: { $status: 503 }, activity: [] },
  "as-served": { about: "Signed in; exactly what the service answers today, untouched: no readings, no trends, three apps.", door: real.doors.healthy, session: session(1),
    board: real.boards.healthy, activity: jobsOf("activity_healthy") },
  "cant-read": { about: "Signed in; the server couldn't read its apps, drives, backups or updates this time.", door: real.doors.apps_missing, session: session(1),
    board: cantRead, activity: jobsOf("activity_healthy") },
  healthy: { about: "Signed in, one server, everything running; with the readings, trends and tile readings the page has asked for.", door: doorOf(healthy), session: session(),
    board: healthy, activity: jobsOf("activity_healthy"), vitals: VITALS },
  shift: { about: "Signed in; one company's shift from its session store: who moves next, the proof shelf, who answered, schedules and accounts.", door: doorOf(healthy), session: session(),
    board: healthy, activity: jobsOf("activity_healthy"), shift: shiftDoc },
  "shift-older": { about: "Signed in; a session store from before the card shape and the purpose line: each card keeps the board's own words (the question, the sentence, no pick).",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"), shift: shiftOlder,
    overview: { ...overviewDoc, needs_you: overviewDoc.needs_you.map(older) } },
  "shift-act": { about: "Signed in as the owner with their account, which the board keeps to act: a card's choice is sent to VECTOR (POST /api/shift/act), and the card says so.",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"),
    shift: { ...shiftDoc, can_act: true, act_why: "", act_companies: ["example-co"] },
    overview: { ...overviewDoc, can_act: true, act_why: "", act_companies: ["example-co"] } },
  "accounts-act": { about: "Signed in as the owner, which the board keeps to act, for both companies: a Google card that needs the owner starts Google's sign-in at the lab (POST /api/shift/connect).",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"),
    shift: { ...shiftDoc, can_act: true, act_why: "", act_companies: ["example-co", "example-labs"] },
    overview: { ...overviewDoc, can_act: true, act_why: "", act_companies: ["example-co", "example-labs"] } },
  "shift-decide": { about: "Signed in as the owner, which the board keeps to act; the tick asked the stuck tickets' questions itself, so a choice goes to the store's decide route and the card shows the store's outcome.",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"),
    shift: { ...tickAsks(shiftDoc), can_act: true, act_why: "", act_companies: ["example-co"] },
    overview: { ...overviewDoc, can_act: true, act_why: "", act_companies: ["example-co"],
      needs_you: overviewDoc.needs_you.map((n) => (n.kind === "stuck" ? { ...n, ask: TICK_ASK } : n)) } },
  "shift-chosen": { about: "Signed in as the owner; the stuck ticket's choice is with the shift, which hasn't carried it out yet.",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"),
    shift: { ...tickAsks(shiftDoc, () => ({ kind: "retry_narrow", state: "queued", line: "", at: "2026-11-28T11:50:00Z" })),
      can_act: true, act_why: "", act_companies: ["example-co"] } },
  "shift-refused": { about: "Signed in as the owner; the tick refused the stuck ticket's last choice, in its own words, and the card asks again.",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"),
    shift: { ...tickAsks(shiftDoc, () => ({ kind: "handoff", state: "refused", line: "Refused: no coordinator is set up for this company.", at: "2026-11-28T11:40:00Z" })),
      can_act: true, act_why: "", act_companies: ["example-co"] } },
  "shift-sign-in-again": { about: "Signed in as the owner, but the account system refused the board's refresh: the page shows the words to tell VECTOR and says to sign in again to act.",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"),
    shift: { ...shiftDoc, can_act: false, act_why: "Sign in again to act.", act_companies: [] } },
  "shift-odd": { about: "Signed in; the shift's service sent an unlisted ghost with a name, its own answer line, a request's detail and markup in a question: the page shows none of it as given.",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"), shift: shiftOdd },
  "shift-busy": { about: "Signed in; a busy room as an older follower sends it: 22 scheduled jobs between runs, a tracker's index and an untitled session in Waiting, more work than a column shows, a change with three passed reviews: the room shows work only, a few per column.",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"), shift: shiftBusy },
  "command-busy": { about: "Signed in; a busy week on the Command Center: an hourly job's digests all day, a failure, many merges, more needs than fit: each column shows its most important few.",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"), shift: shiftBusy, overview: overviewBusy },
  command: { about: "Signed in; two companies' Command Center from their session store: what needs you, what's going on, the week's jobs and the crew. Each company's room too.",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"), shift: shiftDoc, overview: overviewDoc },
  "command-odd": { about: "Signed in; the Command Center's service sent markup in a title, an unlisted ghost, a request's detail, a comment, a javascript: link and an unlisted company: the page shows none of it as given.",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"), shift: shiftDoc, overview: overviewOdd },
  "command-never": { about: "Signed in; the board has never read the session store (its token file couldn't be read): a plain banner says so above each company's room.",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"), shift: shiftDown, overview: overviewNever },
  "command-down": { about: "Signed in; the session store stopped answering: the Command Center is the last one read, and says so.",
    door: doorOf(healthy), session: session(), board: healthy, activity: jobsOf("activity_healthy"), shift: shiftDown, overview: overviewDown },
  "shift-down": { about: "Signed in; the company's session store stopped answering: the room is the last one read, and says so.", door: doorOf(healthy), session: session(),
    board: healthy, activity: jobsOf("activity_healthy"), shift: shiftDown },
  actions: { about: "Signed in; the server lets the page add, restart and remove apps (board.actions).", door: doorOf(healthy), session: session(),
    board: { ...healthy, actions: ["add", "restart", "remove", "delete-data"] }, activity: jobsOf("activity_healthy") },
  running: { about: "Signed in; a backup runs and finishes while you watch (the stream).", door: doorOf(healthy), session: session(), board: board("running"),
    activity: running,
    stream: [
      { after_ms: 900, event: "job", data: moved({ step: 2, pct: 90, updated_at: NOW }, { copy: { state: "done", ended_at: NOW }, check: { state: "running", started_at: NOW } }) },
      { after_ms: 1800, event: "job", data: { ...moved({ state: "succeeded", can: [], cancel_safe: false, pct: 100, ended_at: NOW + 2000, updated_at: NOW + 2000, exit_code: 0,
        result: { ok: true, summary: "Backed up: the copy checks out.", undo: null } }, {}), steps: run.steps.map((s) => ({ ...s, state: "done", ended_at: NOW + 2000 })) } },
    ] },
  "needs-you": { about: "Signed in; a drive is getting worse; a drive replacement asks; Photos' update was put back.", door: doorOf(needs), session: session(3),
    board: needs, activity: jobsOf("activity_needs_you") },
  alert: { about: "Signed in; a drive is getting worse, and no job asks: the strip shows the alarm.", door: doorOf(needs), session: session(),
    board: alertOnly, activity: jobsOf("activity_healthy") },
  watch: { about: "Signed in; one drive on watch and one that gives no health records: neither is called healthy.", door: doorOf(healthy), session: session(),
    board: board("drives_watch_unknown"), activity: jobsOf("activity_healthy") },
  lab: { about: "Signed in to a lab of four machines (a layout check for the rail).", door: doorOf(healthy), session: session(),
    board: { ...healthy, machines: [healthy.machines[0], ...others(healthy.machines[0])] }, activity: jobsOf("activity_healthy") },
  "lab-other": { about: "Signed in to a lab of five: the four, and a machine of a kind the board doesn't know (its icon stands in for a hologram).", door: doorOf(healthy), session: session(),
    board: { ...healthy, machines: [healthy.machines[0], ...others(healthy.machines[0]),
      { ...healthy.machines[0], name: "spare", kind: "other", here: false, page: false, roles: [], apps: 0, updates: null, readings: null, hardware: null }] },
    activity: jobsOf("activity_healthy") },
  setup: { about: "Signed in to a server with nothing installed yet (first run).", door: real.doors.no_snapshot, session: session(1),
    board: real.boards.setup, activity: jobsOf("activity_setup") },
  stale: { about: "Signed in, but the server's reading is five minutes old.", door: doorOf(healthy), session: session(), board: board("stale"), activity: jobsOf("activity_healthy") },
  channels: { about: "Signed in; alerts go to Discord (with quiet hours) and to a webhook whose last message didn't go; a third channel is off.", door: doorOf(healthy), session: session(),
    board: { ...healthy, alerts: real.boards.alerts_channels.alerts }, activity: jobsOf("activity_healthy") },
  jobs: { about: "Signed in; a disk asks with a choice that can't be undone, a backup runs and may be stopped, one failed and may be started again; the server lets the page answer, stop and start again.",
    door: doorOf(healthy), session: session(), board: { ...board("jobs_controls"), actions: real.boards.jobs_controls.actions },
    activity: real.boards.jobs_controls.activity.jobs },
  making: { about: "Signed in; the lab's ComfyUI makes a picture while you watch (its live preview, ring and stage), two more wait, a pipeline run is on its second step, and what it made before is listed; the server lets the page stop a generation.",
    door: doorOf(healthy), session: session(), board: { ...healthy, actions: real.boards.healthy.actions }, activity: [...jobsOf("activity_healthy"), ...labMade.filter((j) => j.lab)], stream: labStream, lab: labStatus },
  "making-estimate": { about: "Signed in; the lab's ComfyUI has no relay node: the running generation's progress is estimated and there is no picture yet; the server doesn't let the page stop jobs, so the cards show the commands.",
    door: doorOf(healthy), session: session(), board: { ...healthy, actions: ["add", "restart", "remove"] }, activity: [...jobsOf("activity_healthy"), ...labEstimate.filter((j) => j.lab)],
    lab: { ...labStatus, instances: labStatus.instances.map((i) => ({ ...i, relay: false })) } },
  post: { about: "Signed in; four jobs for the post's three crew: a disk asks, a backup runs, the lab's ComfyUI makes a picture and a pipeline run is on its second step; others are queued or ended (the jobs fixture's records and the making fixture's, together).",
    door: doorOf(healthy), session: session(), board: board("jobs_controls"),
    activity: [...real.boards.jobs_controls.activity.jobs, ...labMade.filter((j) => j.lab)], lab: labStatus },
  station: { about: "Signed in; sample data: two made-up companies' ghosts at every kind of work at once (writing, checks, review, a fix, a merge going out, a scheduled run, the lead, a question for you, a stuck ticket, a failed run, something the page doesn't know), and today's events for the replay.",
    door: doorOf(healthy), session: session(), board: healthy, activity: [], overview: stationOverview, shift: stationShift },
  "station-down": { about: "Signed in; sample data; Night Block's store stopped answering: its deck stands still as it last was and says so.",
    door: doorOf(healthy), session: session(), board: healthy, activity: [], overview: stationDown, shift: stationShift },
  "station-odd": { about: "Signed in; sample data whose words are hostile, with a phase, a ghost and a card kind the page doesn't know.",
    door: doorOf(healthy), session: session(), board: healthy, activity: [], overview: stationOdd, shift: stationShift },
  cameras: { about: "Signed in; a machine runs the Cameras app, so Cameras is in the rail.", door: doorOf(healthy), session: session(),
    board: { ...healthy, apps: [...healthy.apps, { ...healthy.apps.find((t) => t.id === "photos"), id: "cameras", job: "Cameras", app: "Frigate", holo: "", group: "cameras",
      version: "0.16.2", reading: null, update: null, open: { url: "https://cameras-myserver.local", port: 5000 } }] }, activity: [] },
};

mkdirSync(dir, { recursive: true }); // the folder isn't in the repository: it is made here
for (const f of readdirSync(dir)) if (f.endsWith(".json")) unlinkSync(dir + f);
for (const [name, f] of Object.entries(F)) writeFileSync(`${dir}${name}.json`, JSON.stringify(f) + "\n");
rmSync(labDir, { recursive: true, force: true });
mkdirSync(labDir, { recursive: true });
for (const [name, file] of Object.entries(labNames)) {
  if (!existsSync(repo + file)) throw new Error(`make-fixtures: the lab's example art ${file} isn't in the repository`);
  copyFileSync(repo + file, labDir + name);
}
console.log(`wrote ${Object.keys(F).length} fixtures to ${dir}`);

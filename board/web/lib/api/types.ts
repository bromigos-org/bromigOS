// The documents the board's API serves, as the page's views read them. Nothing here is trusted
// as it arrives: lib/api/read.ts turns each answer into these types, checking every field, so a
// part the server couldn't read, or a document shaped another way, is `null` (and named in
// `unread`), never a crash. The shapes are the service's (board/lib/bromigos_board: door.py,
// board.py, api.py) around the commands' own --json; tests/contract/service.json holds real
// answers, and tests/contract.spec.ts runs the page against them.
// All times are milliseconds since the epoch, UTC, unless a field says seconds.

export const WORLDS = [
  "wick",
  "mire",
  "tidewell",
  "rime",
  "sunder",
  "cinder",
  "lowtown",
  "highwind",
  "deepvein",
  "wick-tidewell",
  "wick-mire",
] as const;
export type World = (typeof WORLDS)[number];

/** A state word's shape: lit dot, broken diamond, crossed square, dotted ring (DESIGN §5). */
export type Shape = "ok" | "warn" | "down" | "unknown";

// ---------------------------------------------------------------- the door (no session)

export interface DoorTile {
  id: string;
  job: string;
  app: string;
  holo: string | null;
  open: { url: string };
}

export interface Door {
  lab: { name: string; address: string | null };
  server: { name: string };
  world: string;
  /** false: the owner turned the door's app list off ([board] door in server.toml). */
  door: boolean;
  tiles: DoorTile[];
  signin: {
    code: boolean;
    phone: boolean;
    /** Signing in with a Bromigos account works here: the owner listed the lab's members. */
    account: boolean;
    /** The command that makes a one-time code where this board runs, and where it is run. */
    code_command: string;
    code_where: string;
    deployment: "server" | "cluster";
  };
}

/** A Bromigos account sign-in the board started (POST /api/session/account): the code to approve. */
export interface AccountFlow {
  flow: string;
  user_code: string;
  verification_uri: string;
  /** The account site's page with the code filled in: the QR code's link. */
  verification_uri_complete: string;
  expires_in: number;
  interval: number;
}

/** What became of it (POST /api/session/account/poll): still waiting, or signed in. Anything
 *  else is an ApiError (denied, expired, not-shared, no-flow, refused). */
export type AccountPoll = { state: "pending"; wait_s: number; words: string } | { state: "approved"; session: Session };

/** A Bromigos account as the board shows it: the callsign and the name, never its id. */
export interface Person {
  callsign: string;
  name: string;
}

// ---------------------------------------------------------------- the session

export interface Browser {
  id: string;
  name: string;
  signed_in_at: number | null;
  last_seen_at: number | null;
  /** When its sign-in ends by itself. */
  expires_at: number | null;
  current: boolean;
  /** How it signed in: a one-time code, or a Bromigos account (then `account`). */
  via: "code" | "account";
  role: "owner" | "member";
  account: Person | null;
}

export interface Session {
  signed_in: boolean;
  role: "owner" | "member" | null;
  via: "code" | "account" | null;
  /** The account this browser signed in with; null for a one-time code. */
  account: Person | null;
  browser: { id: string; name: string } | null;
  expires_at: number | null;
  browsers: Browser[];
}

// ---------------------------------------------------------------- a tile (DESIGN §3)

export type TileState = "ok" | "starting" | "updating" | "degraded" | "down" | "unknown";

export interface Reading {
  text: string;
  source: string;
  at: number;
  max_age_s: number;
}

export interface Tile {
  id: string;
  job: string;
  app: string;
  holo: string | null;
  group: string;
  installed: boolean;
  version: string | null;
  /** null while not installed. */
  state: TileState | null;
  /** Running, Starting, Updating, Degraded, Down, Unknown, or "Set up" for an item with no service. */
  state_word: string | null;
  since: number | null;
  reading: Reading | null;
  /** Only an http or https address ever gets here (lib/url.ts). */
  open: { url: string; port: number | null } | null;
  /** null: the app doesn't report updates. */
  update: { available: boolean; to: string | null; manual: boolean; note: string } | null;
  measured: { ram_bytes: number | null; disk_bytes: number | null };
  requires: { cpu: number; ram_gb: number; disk_gb: number } | null;
  /** open, restart, update, rollback, logs, remove; add when not installed. */
  can: string[];
  needed_by: string[];
  /** The machine it runs on, when the lab has several. */
  machine: string | null;
}

// ---------------------------------------------------------------- the board

export type MachineKind = "server" | "storage" | "node" | "desktop" | "other";

export interface MachineReadings {
  cpu_pct: number | null;
  ram_pct: number | null;
  temp_c: number | null;
  ram_used_bytes: number | null;
  ram_total_bytes: number | null;
  load1: number | null;
  net_in_mbps: number | null;
  net_out_mbps: number | null;
  /** When they were measured, and how old they may get. */
  at: number;
  max_age_s: number;
}

/** What is in the box, as the app manager's scan has it (`bromigos lab apps budget --json`, its
 *  `hardware`). The drives aren't here: `storage.drives` lists them, and no command prints their
 *  sizes yet. */
export interface Hardware {
  cpu: number | null;
  ram_gb: number | null;
  /** The free space where apps keep their data. */
  disk_gb: number | null;
  gpu: boolean;
  /** "nvidia", "amd", or null when the scan didn't say. */
  gpu_kind: string | null;
  /** Always null today: the scan doesn't print the card's name. */
  gpu_name: string | null;
  gpu_vram_gb: number | null;
}

export interface Machine {
  name: string;
  kind: MachineKind;
  here: boolean;
  state: Shape;
  state_word: string;
  roles: string[];
  updates: { count: number; security: boolean } | null;
  readings: MachineReadings | null;
  apps: number | null;
  hardware: Hardware | null;
}

export interface NeedsYou {
  id: string;
  machine: string;
  subject: { type: string; id: string; name: string } | null;
  severity: "warn" | "critical";
  words: string;
  detail: string | null;
  since: number | null;
  /** The route that owns the fact (lib/routes.ts), or null. */
  go: string | null;
  job: string | null;
}

export interface Fixed {
  id: string;
  machine: string;
  /** The job's own title ("Updating Photos"); null from a service that doesn't send it. */
  title: string | null;
  words: string;
  at: number | null;
}

export type DriveVerdict = "healthy" | "watch" | "checking" | "worse" | "replace" | "unknown";

/** `bromigos storage health --json` (docs/storage.md, Scripting): the keys the page reads. */
export interface Drive {
  key: string;
  device: string;
  model: string;
  kind: string;
  present: boolean;
  verdict: DriveVerdict;
  words: string;
  summary: string;
  advice: string;
  since: number | null;
  reasons: { level: string; text: string }[];
}
export interface DriveHealth {
  checked_at: number | null;
  drives: Drive[];
}

/** A carried backup drive (the Go Bag): lib/bromigos_backup_drive.py's view(). Times in seconds. */
export interface CarriedDrive {
  name: string;
  label: string;
  model: string;
  plugged_in: boolean | null;
  last_good_ts: number | null;
  last_failed: boolean;
  stale: boolean;
}

/** `bromigos lab backups status --json` (lib/bromigos_backups.py, status_doc). Times in seconds. */
export interface BackupsStatus {
  configured: boolean;
  to: string;
  health: { state: "ok" | "attention" | "waiting" | "off" | "unknown"; verdict: string };
  /** The last backup that worked. */
  last_success_ts: number | null;
  /** The last backup tried, and whether it failed. */
  last_backup: { ts: number | null; failed: boolean } | null;
  /** The last test restore, and the last one that passed. */
  last_test: { ts: number | null; failed: boolean } | null;
  proven_ts: number | null;
  snapshots: number | null;
  drives: CarriedDrive[];
}

/** The `updates` of `bromigos server status --json`, with its rollbacks. */
export interface UpdatesStatus {
  phase: string;
  finished_at: number | null;
  mode: string;
  window: string;
  auto: boolean;
  rollbacks: number;
}

/** A channel alerts go to, as `bromigos alerts channels --json` lists it (docs/alerts.md). The
 *  address and the signing key are never in it: only whether the address is set. */
export interface Channel {
  name: string;
  /** discord, webhook, or brodec (the paired phone: its own rules, set on the phone). */
  type: string;
  label: string;
  on: boolean;
  read_only: boolean;
  /** A read-only channel's rules, in its own words. */
  rules: string | null;
  detail: string | null;
  severities: string[];
  sources: string[];
  /** "22:00-07:00" by the server's clock, or "" for none. */
  quiet: string;
  critical_in_quiet: boolean;
  /** "set", "not set", or "unknown" (only root may look); null when the server didn't say. */
  address: string | null;
  last_ok: number | null;
  last_error: { at: number | null; why: string } | null;
  /** Settings the server found wrong and doesn't use, in its words. */
  problems: string[];
}

/** One check of the alerts' last pass: whether it could look. */
export interface Check {
  check: string;
  state: "ran" | "skipped" | "failed" | "unknown";
  ran_at: number | null;
  error: string | null;
}

/** Where alerts go and what raises them: `bromigos alerts --json`, as the board carries it. */
export interface Notify {
  /** The channels; null when this server's alerts don't list them. */
  channels: Channel[] | null;
  checks: Check[];
  checked_at: number | null;
  /** How many alerts each check has raised now. */
  raised: Record<string, number>;
}

/** A part of the board the server reads with one command. */
export type Part = "apps" | "drives" | "backups" | "updates" | "alerts" | "jobs";

export interface Board {
  /** When the server read itself, how old that was when it answered, and whether it calls that stale. */
  at: number;
  age_s: number;
  max_age_s: number;
  stale: boolean;
  lab: { name: string; address: string | null };
  server: { name: string; kind: MachineKind; roles: string[] };
  status: { state: "ok" | "needs-you" | "setup" | "unknown"; words: string };
  machines: Machine[];
  needs_you: NeedsYou[];
  fixed: Fixed[];
  /** The jobs as `bromigos activity list` printed them when the board was read (the stream has
   *  them live); null when that list couldn't be read. */
  jobs: JobRecord[] | null;
  /** Every catalogue item, installed or not; null when the apps list couldn't be read. */
  apps: Tile[] | null;
  storage: DriveHealth | null;
  backups: BackupsStatus | null;
  updates: UpdatesStatus | null;
  /** Why the machines' hardware couldn't be read (the budget command's reason), or null. */
  hardwareWhy: string | null;
  /** The parts the server couldn't read this time, each with why when it said. */
  unread: Part[];
  why: Partial<Record<Part, string>>;
  /** What the server lets the page do, in the words of root's [board] actions: "add", "restart",
   *  "remove", and "delete-data" (removing an app with its data). Empty until the service says. */
  actions: string[];
  /** Whether the server said what the page may do at all (an empty list is an answer too). */
  actionsSaid: boolean;
  /** Root's [board] table, as the server read it: the door and the world. null when it didn't say. */
  settings: { door: boolean; world: string } | null;
  /** The alerts' channels and checks; null when the alerts couldn't be read. */
  notify: Notify | null;
}

// ---------------------------------------------------------------- a machine's trends

export type VitalsRange = "24h" | "7d" | "30d";
export type SeriesName = "cpu_pct" | "ram_pct" | "net_in_mbps" | "net_out_mbps" | "temp_c";

export interface Vitals {
  machine: string;
  range: VitalsRange;
  series: Partial<Record<SeriesName, [number, number | null][]>>;
}

// ---------------------------------------------------------------- the activity record (DESIGN §4)

export const JOB_STATES = ["queued", "running", "needs-you", "waiting", "succeeded", "failed", "rolled-back", "cancelled", "interrupted"] as const;
export type JobState = (typeof JOB_STATES)[number];
export const STEP_STATES = ["todo", "running", "waiting", "done", "failed", "skipped"] as const;
export type StepState = (typeof STEP_STATES)[number];

export interface JobStep {
  id: string;
  label: string;
  state: StepState;
  ended_at: number | null;
  detail: string | null;
  progress: { done: number; total: number; unit: string } | null;
}

export interface JobQuestion {
  id: string;
  text: string;
  choices: { id: string; label: string; danger: boolean }[];
}

export interface JobRecord {
  id: string;
  kind: string;
  title: string;
  subject: { type: string; id: string; name: string } | null;
  state: JobState;
  waiting_for: string | null;
  question: JobQuestion | null;
  steps: JobStep[];
  step: number | null;
  pct: number | null;
  stage: string | null;
  started_at: number;
  updated_at: number;
  ended_at: number | null;
  via: string;
  /** The AI agent that asked for it, by its name (ledger); null when none did. */
  agent: string | null;
  result: { ok: boolean; summary: string } | null;
  error: { step: string | null; words: string; fix: string | null } | null;
  parent: string | null;
  children: string[];
  /** What the job said along the way, oldest first. */
  notes: { words: string; at: number | null }[];
  /** What the record says may be done to it now: answer, cancel, retry. */
  can: string[];
  /** Why stopping it now isn't safe, when it says. */
  cancel_note: string | null;
  /** For looking closer at the server: the command it runs, its unit and its log file. */
  command: string[];
  unit: string | null;
  log: string | null;
  /** A lab job's own facts (a ComfyUI generation, a job feed's run); null for this server's jobs. */
  lab: LabInfo | null;
}

// ---------------------------------------------------------------- the lab's jobs (docs/activity.md, "Lab jobs")

/** A picture, clip or 3D model the lab follower keeps: `media` is the file's name in GET
 *  /api/lab/media/NAME, `thumb` a small picture of it; both null when it wasn't kept. */
export interface LabMedia {
  kind: "image" | "video" | "model3d" | "file";
  name: string;
  media: string | null;
  thumb: string | null;
  width: number | null;
  height: number | null;
  step: string | null;
}

export interface LabInfo {
  source: "comfyui" | "feed";
  /** The ComfyUI it runs on (its name in labjobs.toml), or null for a feed. */
  instance: string | null;
  workflow: string | null;
  /** What it makes, in a word: Image, Edit, Cut-out, Upscale, Video, 3D, Pipeline. */
  label: string;
  prompt: string | null;
  /** Who queued it (a tool's name), when it said. */
  client: string | null;
  position: number | null;
  ahead: number | null;
  elapsed_ms: number | null;
  estimate_ms: number | null;
  /** The progress is an estimate from earlier runs: ComfyUI doesn't send this one's. */
  estimated: boolean;
  /** The websocket said something of it: its stage and progress are ComfyUI's own. */
  live: boolean;
  /** The picture being made now (a running generation), or a feed step's thumbnail. */
  preview: LabMedia | null;
  /** What it made (with the result's own outputs, for a generation that ended). */
  outputs: LabMedia[];
  /** Stopping it means interrupting it (it runs now), not taking it out of the queue. */
  interrupt: boolean;
}

/** GET /api/lab: the lab follower's word on each ComfyUI it follows. */
export interface LabStatus {
  /** The follower has written in the last 15 seconds. */
  following: boolean;
  at: number | null;
  instances: { name: string; state: "ok" | "down"; words: string; live: boolean; relay: boolean }[];
}

export const FINAL_STATES: JobState[] = ["succeeded", "failed", "rolled-back", "cancelled", "interrupted"];

/** One event of `GET /api/activity` (Server-Sent Events), read. */
export type ActivityEvent =
  | { event: "snapshot"; jobs: JobRecord[] }
  | { event: "job"; job: JobRecord }
  | { event: "gone"; id: string }
  | { event: "signed-out" };

/** A job's own actions, as the service names them in its route and in `board.actions` ("job.answer"). */
export type JobVerb = "answer" | "cancel" | "retry";
/** What each sends: the question and the choice for an answer (and a fresh code for a choice that
 *  can't be undone), nothing for the others. */
export type JobBody = { question: string; choice: string; code?: string } | Record<string, never>;

/** What `POST /api/actions` answers (the service's actions): the job it started, when it knows. */
export interface ActionAnswer {
  job: string | null;
  words: string;
}

// ---------------------------------------------------------------- the company room (GET /api/shift)
// One company's shift as the lab follower last read it from the session store
// (docs/shift.md, "On the Lab board"). Read-only; every text is someone else's words.

export type ShiftLane = "needs_you" | "working" | "waiting" | "finished";
export const SHIFT_LANES: readonly ShiftLane[] = ["needs_you", "working", "waiting", "finished"];

export interface ShiftProof {
  kind: string;
  label: string;
  url: string | null;
  who: string;
}

export interface ShiftAnswer {
  who: string;
  what: string;
  at: string | null;
}

/** A sealed proof edition on the proof shelf, as the board's reader sees it: metadata only.
 *  The board never gets an item, an audience or a link, and an edition never grants control. */
export interface ShiftEdition {
  number: number | null;
  items: number;
  note: string;
  sealed_at: string | null;
  expires_at: string | null;
  published: boolean;
}

export interface ShiftRow {
  id: string;
  short: string;
  title: string;
  lane: ShiftLane;
  phrase: string;
  next: string;
  ghost: string;
  kind: string;
  last_seq: number;
  updated_at: string | null;
  route: string;
  finding: { verb: string; text: string; who: string } | null;
  last_event: { verb: string; text: string; who: string; at: string | null } | null;
  proof: ShiftProof[];
  answered: ShiftAnswer | null;
  attempts: { mode: string; engine: string; outcome: string; started_at: string | null; ended_at: string | null }[];
  refs: { display: string; url: string | null }[];
  places: { label: string; open: string | null }[];
  editions: ShiftEdition[];
  /** The person-facing reading (shift.story): the ticket's own words when its writer sent them,
   *  else derived by the follower in fixed words. Never the ledger's phrase or raw reviewer notes. */
  plain_title: string;
  plain: string;
  what: string;
  why: string;
  ask: ShiftAsk | null;
  /** The store's card for the ask (null: the board's own words) and the work's purpose line. */
  card: ShiftCard | null;
  purpose: ShiftPurpose | null;
  choice: ShiftChoiceState | null;
  counts: { tries: number; reviews: number; turned_down: number; sent_back: number };
  /** How the reviews went, in the one wording the card and the page's facts share
   *  ("Reviewed 4 times and sent back 3 times"), made by the follower from `counts`. */
  said: string;
  points: ShiftPoint[];
  verdict: { round: number | null; word: string; url: string | null } | null;
  timeline: { at: string | null; tone: "ok" | "bad" | "wait" | ""; text: string }[];
  /** Its phases through the events the room read, oldest first: what the station's replay plays. */
  phases: { at: string; phase: ShiftPhase }[];
  /** The change: its pull request, else the branch the store names (a compare page), the ticket,
   *  what the ghost decided, and what changed and why for the summary. */
  change: { pr: ShiftRef | null; branch: ShiftRef | null; issue: ShiftRef | null; decisions: { what: string; why: string }[]; done_means: string;
    what: string; why: string };
  checks: { name: string; ok: boolean }[];
  files: { name: string; kind: string; bytes: number | null }[];
}

export interface ShiftRef {
  display: string;
  url: string | null;
}

/** The store's one card shape (agents docs/sessions.md, "Cards"), as the follower cleaned it: what it
 *  is, why it's yours, what was checked, and the ghost's pick among the choices with why. Drawn in that
 *  order, then the choices as buttons, the pick's marked. Null from an older store: the board keeps its
 *  own words then. `pick.choice` is the id of the button it marks. */
export interface ShiftCard {
  what: string;
  why_you: string;
  checked: string;
  pick: { choice: string; label: string; why: string } | null;
}

/** A piece of work's purpose line (agents docs/sessions.md, "Purpose"): its goal and state in at most
 *  six words each, and how far it got, a stage the facts cap (10 asked … 100 merged). */
export interface ShiftPurpose {
  goal: string;
  state: string;
  stage: 10 | 25 | 50 | 75 | 90 | 100 | null;
  /** The stage in words: "being built", "merged". */
  stage_words: string;
  /** "model": the lead put it in words; "facts": the store's own words from the lane and counts
   *  (its goal is the title's first words), which a card leaves to its own sentence. */
  by: "facts" | "model";
}

export type ChoiceKind = "retry" | "retry_narrow" | "handoff" | "drop" | "accept" | "decline" | "run_again" | "pause_job" | "answer";
export const CHOICE_KINDS: readonly ChoiceKind[] = ["retry", "retry_narrow", "handoff", "drop", "accept", "decline", "run_again", "pause_job", "answer"];

/** One way forward on a card that needs a person: `does` is the sentence the button's hint and
 *  the page say; `direction` is what VECTOR is told while the store can't take the choice itself. */
export interface ShiftChoice {
  id: string;
  kind: ChoiceKind;
  label: string;
  does: string;
  direction: string;
}

export interface ShiftAsk {
  question: string;
  choices: ShiftChoice[];
  /** "tick": the tick asked it (its snapshot.ask), so the store's decide route takes its choices
   *  (DECIDE_KINDS); otherwise the board made it, and a choice goes to VECTOR as words. */
  by?: "tick";
}

/** The choice kinds the store's decide route takes (POST /v1/t/{t}/sessions/{id}/decide). */
export const DECIDE_KINDS: readonly ChoiceKind[] = ["retry", "retry_narrow", "handoff", "drop"];

/** The latest choice made on a card, and what came of it (the store's choice.made and the tick's
 *  choice.outcome): queued until the tick carries it out; then its own plain line. */
export interface ShiftChoiceState {
  kind: ChoiceKind | null;
  state: "queued" | "done" | "refused";
  line: string;
  at: string | null;
}

export interface ShiftPoint {
  /** Whether it's fixed: the gate's status (passed is its pass line). */
  status: "fixed" | "new" | "still_open" | "passed" | "open";
  /** How serious, apart from the status: the gate's own, else derived; none for a pass. */
  severity: "blocking" | "should" | "nit" | "";
  text: string;
  where: string;
}

export interface ShiftAccount {
  label: string;
  words: string;
  state: "available" | "resting" | "unknown";
}

export interface ShiftSchedule {
  name: string;
  when: string;
  next: string;
  last: string;
  outcome: string;
  url: string | null;
}

/** An open request a ghost asked (Q-n). Read-only here: the board has no person, so it never
 *  answers. `word` is a fixed category word, never the ghost's text; `question` is the ghost's
 *  words, shown as text. Its `detail` never reaches the board. */
export interface ShiftRequest {
  short: string;
  word: string;
  /** Only the owner answers: money, arming, funds, legal terms, secrets, sending as a person. */
  reserved: boolean;
  question: string;
  scope: string;
  cost: string;
  audience: string;
  asked_by: string;
  short_session: string;
  expires_at: string | null;
  /** When it was asked (the record's created_at, or its request.opened), or null. */
  asked_at: string | null;
  options: string[];
  /** The session it was asked on (/c/<company>/s/<session>), or null. */
  session_route: string | null;
  /** The store's card for the question; its pick names one of the options' buttons (option-N). */
  card: ShiftCard | null;
  /** Where to answer it: "Answer on phone or CLI". */
  answer: string;
}

/** One ghost on the shift: its cast name ("Builder · Max"), or the plain mark for an id of no ghost. */
export interface ShiftGhost {
  callsign: string | null;
  mark: string;
  known: boolean;
  sessions: string[];
  lanes: Partial<Record<ShiftLane, number>>;
  now: string;
}

export interface ShiftRoom {
  tenant: string;
  /** The board may send an owner's choice to this company's store (its [[shift]] table names act_url). */
  acts: boolean;
  headline: string;
  /** Writers that stopped reporting (the store's `sources`): the rows may be old though the read worked. */
  stopped: string[];
  counts: Partial<Record<ShiftLane, number>>;
  lanes: { id: ShiftLane; title: string; rows: ShiftRow[] }[];
  /** Sessions the room leaves out: scheduled jobs between runs (they're on Schedules), and the
   *  other standing or untitled ones. Counted so the page can say where they went. */
  set_aside: { schedules: number; other: number };
  shelf: ShiftRow[];
  answered: (ShiftAnswer & { short: string; title: string; route: string })[];
  requests: ShiftRequest[];
  ghosts: ShiftGhost[];
  accounts: ShiftAccount[];
  schedules: ShiftSchedule[];
  report_age: string | null;
  state: "ok" | "down";
  words: string;
  read_at: number | null;
}

export interface ShiftDoc {
  configured: boolean;
  following: boolean;
  /** Whether the board may act for the signed-in person (send a choice): an owner signed in with
   *  their account, whose acting sign-in the board holds. False: a choice shows the words to tell
   *  VECTOR instead, and `act_why` says why. */
  can_act: boolean;
  act_why: string;
  /** The companies whose store the board may send to (each room's `acts`). */
  act_companies: string[];
  companies: ShiftRoom[];
  errors: Record<string, string>;
}

// ---------------------------------------------------------------- every company at once (GET /api/overview)
// The Command Center, calendar, job catalog and crew of every company the board's session stores
// serve (docs/shift.md, "The Command Center on the Lab board"). Read-only: the board has no person.

export type ModelTier = "local" | "frontier" | "subscription";
export const MODEL_TIERS: readonly ModelTier[] = ["local", "frontier", "subscription"];

export interface OvCompany {
  slug: string;
  name: string;
  /** Index 0 to 7 into the board's company palette (--co-N). */
  color: number;
}

// tracker_due: a ticket of the person's due soon or overdue (never on the board, which has no
// person); intake: a proposal waiting in the company's tracker intake.
export type OvNeedKind = "request" | "schedule_draft" | "stuck" | "proposal" | "failed_run" | "feedback_change" | "tracker_due" | "intake";
export const OV_NEED_KINDS: readonly OvNeedKind[] = ["request", "schedule_draft", "stuck", "proposal", "failed_run", "feedback_change", "tracker_due", "intake"];

export interface OvRequest {
  short_id: string;
  category: string;
  reserved: boolean;
  question: string;
  /** What waits on the answer: the exact operation, why it was asked, the session it holds. */
  scope: string;
  why: string;
  short_session: string;
  expires_at: string | null;
  options: string[];
}

export interface OvDraft {
  action: string;
  title: string;
  when: string;
  next_run: string | null;
  tools: string[];
  may_file: number | null;
  auto_start: boolean;
  model_tier: ModelTier | null;
  pr_url: string | null;
  because: string;
}

export interface OvNeed {
  company: string;
  kind: OvNeedKind;
  urgency: number;
  title: string;
  why: string;
  at: string | null;
  due_at: string | null;
  short_id: string;
  /** A tracker item's reference (EX-12), for tracker_due and intake. */
  ref: string | null;
  url: string | null;
  ghost: string | null;
  request: OvRequest | null;
  schedule: OvDraft | null;
  open: string | null;
  /** The tick's own sentence and choices for the card (agents #228), when the store carries them. */
  plain: string;
  ask: ShiftAsk | null;
  /** The store's card (agents #280) and, for a session, its purpose line; null from an older store. */
  card: ShiftCard | null;
  purpose: ShiftPurpose | null;
}

/** Where a session's work is (bromigos_homelab.shift.PHASES): the station draws its ghost at the place for it. */
export const SHIFT_PHASES = ["preparing", "writing", "fixing", "checks", "review", "merging", "scheduled", "lead", "waiting", "asks", "stuck", "elsewhere", "done", "unknown"] as const;
export type ShiftPhase = (typeof SHIFT_PHASES)[number];

export interface OvNow {
  company: string;
  short_id: string;
  kind: string;
  title: string;
  ghost: string | null;
  lane: string;
  phrase: string;
  since: string | null;
  attempt: { number: number | null; mode: string } | null;
  schedule_id: string | null;
  open: string | null;
  /** Where its work is, from the store's raw words ("unknown" for a word the page doesn't know). */
  phase: ShiftPhase;
  waiting_on: string | null;
}

export type OvDoneKind = "merged" | "closed" | "digest" | "finding" | "failed";
export const OV_DONE_KINDS: readonly OvDoneKind[] = ["merged", "closed", "digest", "finding", "failed"];

export interface OvDone {
  company: string;
  kind: OvDoneKind;
  title: string;
  at: string | null;
  short_id: string;
  ghost: string | null;
  url: string | null;
  /** The scheduled job that filed it (a digest or a finding), so a day's runs fold into a line. */
  schedule_id: string | null;
  open: string | null;
}

// due, cycle_start, cycle_end: the company's tracker, all-day items.
export type OvCalKind = "run" | "ran" | "deadline" | "due" | "cycle_start" | "cycle_end";
export const OV_CAL_KINDS: readonly OvCalKind[] = ["run", "ran", "deadline", "due", "cycle_start", "cycle_end"];
export interface OvCalItem {
  company: string;
  kind: OvCalKind;
  at: string;
  title: string;
  schedule_id: string | null;
  state: string;
  count: number | null;
  every: string;
  ghost: string | null;
  model_tier: ModelTier | null;
  tools: string[];
  may_file: number | null;
  short_id: string;
  url: string | null;
  open: string | null;
  /** The tracker's items are all day: `date` is the day, `at` its start in the company's zone. */
  all_day: boolean;
  date: string | null;
  ref: string | null;
  /** A cycle's progress. */
  done: number | null;
  total: number | null;
  /** A day's due dates folded into one line (`count`, the first `refs`); `yours`: the person's own. */
  folded: boolean;
  refs: string[];
  yours: boolean;
}

export interface OvSchedule {
  company: string;
  id: string;
  title: string;
  when: string;
  ghost: string | null;
  ghost_role: string;
  tools: string[];
  may_file: number | null;
  auto_start: boolean;
  model_tier: ModelTier | null;
  enabled: boolean;
  next_run: string | null;
  last: { at: string | null; result: string; words: string; url: string | null };
}

export interface OvCrew {
  company: string;
  ghost: string;
  roles: string[];
  schedules: string[];
  week: { sessions: number; attempts: number; merged: number; closed: number; reviews: number; runs: number; runs_failed: number };
  success_rate: number | null;
  success_basis: string;
  cost_tier: ModelTier | null;
  last_seen_at: string | null;
  now: number;
  /** Its open tickets in the company's tracker: how many, started, due soon, the first few. */
  plate: { open: number; started: number; due_soon: number; items: { ref: string; title: string; due: string | null }[] };
}

/** Whether the board reads a company's session store (the follower's last reads). */
export interface OvHealth {
  company: string;
  state: "ok" | "down" | "absent" | "never";
  ever_read: boolean;
  last_ok_at: number | null;
  /** The follower's last try failed (it tries again by itself, at least once a minute). */
  failing: boolean;
  /** Since when it hasn't answered, and the last try. */
  down_since: number | null;
  checked_at: number | null;
  words: string;
}

/** One project's health, as the company's project keeper computed it (numbers and states only). */
export interface OvProject {
  company: string;
  project: string;
  status: "active" | "maintained";
  overall: "healthy" | "attention" | "unknown";
  ci: "green" | "red" | "none" | "running" | null;
  open_bugs: number | null;
  untriaged_bugs: number | null;
  days_since_release: number | null;
  unreleased_commits: number | null;
  docs_gaps: number;
  checked_at: string;
  /** Each check the project's registry names: ok, attention or unknown. */
  checks: Partial<Record<"ci_green" | "bugs_triaged" | "deps_current" | "docs_match" | "release_cadence", "ok" | "attention" | "unknown">>;
  /** The company's projects view in its tracker, when the board was told one; "" otherwise. */
  url: string | null;
}

export interface OverviewDoc {
  configured: boolean;
  /** As GET /api/shift's: whether a card's choice is sent from here, why not, and for which companies. */
  can_act: boolean;
  act_why: string;
  act_companies: string[];
  /** False: no store has these routes (an older store) or none answered yet: the rooms are shown. */
  available: boolean;
  following: boolean;
  generated_at: string | null;
  read_at: number | null;
  companies: OvCompany[];
  needs_you: OvNeed[];
  now: OvNow[];
  upcoming: OvCalItem[];
  done: OvDone[];
  calendar: OvCalItem[];
  /** Per company, the tickets on the shared "any ghost" account: a plate with no ghost. */
  any_ghost: (OvCrew["plate"] & { company: string })[];
  calendar_from: string | null;
  calendar_to: string | null;
  truncated: boolean;
  schedules: OvSchedule[];
  crew: OvCrew[];
  /** Every company's active projects and their health (the project keeper's). */
  projects: OvProject[];
  /** Every company's connections for its agents, and how each stands. */
  connections?: OvConnections[];
  /** Per company: the writers whose report is past its time (a tick that stopped). */
  stale: Record<string, string[]>;
  /** Each company's oldest ticket list, only once the store calls it stale (over 30 minutes), with its age in the store's words. */
  stale_tickets: { company: string; project: string; synced_at: string; age: string }[];
  errors: Record<string, string>;
  /** Per company: whether the board has ever read its store, and its last good read. */
  health: OvHealth[];
  /** The work in motion, every company on one line each (bromigos_homelab.flowline); null from an older follower. */
  flow_line: FlowLine | null;
  merge_line: MergeRepo[];
  /** Every company's mailboxes (the Mail tab): "absent" from stores without the route, "owners" for a member. */
  mail: OvMail;
}

// ---------------------------------------------------------------- the mailboxes (GET /api/overview's mail)
/** One step of the work a mail led to, in order: a ticket, the session on it, its pull request, how it ended. */
export type OvChainStep =
  | { kind: "ticket"; ref: string; title: string; url: string | null; at: string | null }
  | { kind: "session"; short_id: string | null; title: string; open: string | null; at: string | null }
  | { kind: "pull"; repo: string; number: number; title: string; url: string | null; at: string | null }
  | { kind: "result"; state: "open" | "started" | "merged" | "live" | "closed" | "dropped" | "failed"; at: string | null };

export interface OvMailAnswer {
  choice: "send" | "not_now" | "accept" | "decline";
  result: string | null;
  why: string | null;
  at: string | null;
}

/** What the mail keeper did in a mailbox (archived, labelled, drafted…), with why and whether it can be undone. */
export interface OvMailAct {
  act_id: string; account: string | null; op: string; thread: string | null; why: string; by: string | null;
  dry_run: boolean; at: string | null; undo: string | null; can_undo: boolean; chain: OvChainStep[];
}

/** "Make this a filter?": the keeper's proposal, waiting for a person or answered. */
export interface OvMailProposal {
  proposal_id: string; account: string | null; thread: string | null; category: string | null; label: string; archive: boolean;
  cases: number | null; why: string; at: string | null; answer: OvMailAnswer | null; can_decide: boolean; chain: OvChainStep[];
}

/** A drafted reply or follow-up that waits for the owner's Send, or was answered. */
export interface OvMailAsk {
  ask_id: string; account: string | null; draft: string | null; thread: string | null; kind: "reply" | "follow_up";
  recipients: number | null; why: string; at: string | null; link: string | null; answer: OvMailAnswer | null;
  sent: boolean; can_send: boolean; chain: OvChainStep[];
}

export interface OvMailbox {
  account: string; at: string | null; dry_run: boolean;
  seen: number | null; acted: number | null; would: number | null; needs_you: number | null;
}

/** One company's mailbox page. */
export interface OvMailCompany {
  company: string; mailboxes: OvMailbox[]; acts: OvMailAct[]; proposals: OvMailProposal[]; asks: OvMailAsk[]; corrected_7d: number | null;
}

export interface OvMail {
  state: "ok" | "absent" | "owners";
  companies: OvMailCompany[];
}

// ---------------------------------------------------------------- the merge queue (GET /api/overview's merge_line)
export type MergePull = { number: number; title: string; pr_url: string | null; ghost: string | null; open: string | null };
export type MergeRun = {
  name: string; status: string; conclusion: string; running: boolean; waited_s: number | null; ran_s: number | null; url: string | null;
};
export type MergeEntry = MergePull & {
  position: number; front: boolean; doing: "testing" | "waiting" | "deferred";
  verdict: "green" | "red" | "pending" | "held" | "nochecks" | null; failing: string[];
  waited_s: number | null; testing_s: number | null; checks_url: string | null; runs: MergeRun[];
};
export type MergeEvent = MergePull & { what: "merged" | "dequeued" | "lost"; at: string | null; why: string; shadow: boolean };
export type MergeRepo = {
  company: string; as_of: string | null; repo: string; name: string; branch: string; shadow: boolean; stale: boolean;
  build: number | null; age_s: number | null; entries: MergeEntry[]; events: MergeEvent[];
};

// Every company's work in motion (docs/shift.md, "Flow"): one line a company, its stations in
// the order work meets them, each piece of work a train at the station it has reached, and the
// GitHub Actions runs on the companies' repositories with their jobs, as the store last had them.

export type FlowStationId = "queued" | "picked" | "coding" | "checks" | "review" | "merge" | "pin" | "live";
export const FLOW_STATIONS: readonly FlowStationId[] = ["queued", "picked", "coding", "checks", "review", "merge", "pin", "live"];
export type RunState = "running" | "queued" | "passed" | "failed" | "skipped" | "unknown";
export const RUN_STATES: readonly RunState[] = ["running", "queued", "passed", "failed", "skipped", "unknown"];

export interface FlowChecks {
  state: RunState;
  runs: number;
  jobs_done: number;
  jobs_total: number;
  steps_done: number;
  steps_total: number;
  failed: string[];
  url: string | null;
}

export interface FlowTrain {
  short_id: string;
  title: string;
  ghost: string | null;
  open: string | null;
  /** The station's own word for where it is ("Fixing", "Rolling out"). */
  word: string;
  since: string | null;
  attempt: number | null;
  why: string;
  /** stuck or asks, on the siding. */
  phase: string;
  checks: FlowChecks | null;
}

export interface FlowDay {
  day: string;
  started: number | null;
  merged: number | null;
  live: number | null;
  partial: boolean;
}

export interface FlowLineCompany {
  company: string;
  stations: { id: FlowStationId; count: number; trains: FlowTrain[] }[];
  siding: FlowTrain[];
  siding_count: number;
  days: FlowDay[];
  runs_running: number;
  /** of runs_running, those for work on this line; the rest are pull requests no ghost on it opened */
  runs_on_line: number;
}

export interface FlowJob {
  name: string;
  state: RunState;
  started_at: string | null;
  completed_at: string | null;
  steps_done: number | null;
  steps_total: number | null;
}

export interface FlowRun {
  company: string;
  repo: string;
  pr: number | null;
  pr_url: string | null;
  branch: string | null;
  /** The session it belongs to, when the pull request is a ghost's work. */
  short_id: string | null;
  title: string | null;
  ghost: string | null;
  open: string | null;
  name: string;
  display_title: string | null;
  state: RunState;
  attempt: number | null;
  started_at: string | null;
  updated_at: string | null;
  url: string | null;
  jobs: FlowJob[];
}

export interface FlowRunner {
  label: string;
  set: string;
  running: number | null;
  queued: number | null;
  max: number | null;
  companies: string[];
}

export interface FlowLine {
  stations: { id: FlowStationId; label: string; hint: string }[];
  companies: FlowLineCompany[];
  runners: FlowRunner[];
  slots: { in_use: number | null; capacity: number | null };
  runs: FlowRun[];
  flow_state: string;
  checks_state: string;
  checks_as_of: { company: string; as_of: string | null; stale: boolean }[];
}

/** One thing a company's agents can be connected to, connected or not (the engine's
 *  docs/connections.md): how it stands, as whom, since when, what it may do. Never a value. */
export interface OvConnection {
  id: string;
  group: "workspace" | "mail" | "tracker" | "code" | "models" | "tools" | "budgets" | "social";
  state: "connected" | "not_connected" | "needs_signin" | "refused" | "expiring" | "not_available" | "on" | "off" | "stopped" | "benched";
  name: string;
  provider: string | null;
  as_whom: string | null;
  since: string | null;
  may: ("read" | "write" | "act")[];
  outward: boolean;
  last_ok: string | null;
  last_refused: string | null;
  refused_reason: string | null;
  expires_at: string | null;
  /** What it is, in a sentence (the store's `detail`). */
  about: string | null;
  /** What it takes, when it isn't connected. */
  needs: string | null;
  /** How it is connected: a sign-in, a value pasted once, a founder's setting, the lab, or not built yet. */
  connect: "oauth" | "token" | "settings" | "lab" | "later";
  host: string | null;
  account: string | null;
  borrowed_from: string | null;
  customer_data: "marked" | "not_marked" | null;
  acts: number | null;
  queries: number | null;
  budget: { unit: string | null; period: "day" | "week" | "month" | null; period_end: string | null; budget: string | null; spent: string | null;
    reserved: string | null; left: string | null; per_act: string | null; per_run: string | null; acts: number | null; unknown: number | null;
    refused_24h: number | null; held: number | null } | null;
  switches: { acts: "on" | "off"; outward: "on" | "off"; stop: boolean } | null;
  usage: { state: "available" | "resting" | null; used_pct: number | null; window: string | null; resets_at: string | null; until: string | null;
    as_of: string | null } | null;
}

/** A company's connections: its rows in the catalogue's order, and how fresh the list is. */
export interface OvConnections {
  company: string;
  synced_at: string | null;
  heard_at: string | null;
  stale: boolean;
  says: string | null;
  entries: OvConnection[];
}

/** A card's choice, as POST /api/shift/act takes it: the company, which card, the choice's id and
 *  the person's own words (300 characters). */
export interface ActTarget {
  company: string;
  session?: string;
  request?: string;
  need?: { kind: string; ref: string };
  /** An account card's decision on the Accounts tab: today only "mail". */
  account?: "mail";
}

/** What became of a choice the board sent (GET /api/shift/act/<id>). */
export interface ActReceipt {
  id: string;
  status: "queued" | "sent" | "failed";
  words: string;
  /** A Connect's: Google's consent page to open (https://accounts.google.com/ only). */
  auth_url?: string | null;
}

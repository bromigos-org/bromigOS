// Every answer of the API passes through here before a view sees it. Nothing is assumed: each
// field is checked and given its type, a part that is missing, null or shaped another way (a
// command's error document, an older or newer service) becomes null and is named in `unread`,
// and a server-given address becomes a link only when it is http or https (lib/url.ts). A view
// can then read what these functions return without a single guard, and one bad document
// costs its own panel a "couldn't be read", never the page.
import { webUrl } from "../url";
import { CAST_NAMES } from "../legacy.gen";
import { newGhostId, unlegacy } from "../legacy";
import type {
  AccountFlow, AccountPoll, Person,
  ActionAnswer, ActivityEvent, BackupsStatus, Board, Browser, CarriedDrive, Door, DoorTile, Drive, DriveHealth, DriveVerdict, Fixed,
  Hardware, JobRecord, JobState, JobStep, Machine, MachineKind, MachineReadings, NeedsYou, Part, Reading, SeriesName, Session, Shape,
  StepState, Tile, TileState, UpdatesStatus, Vitals, VitalsRange,
  Channel, Check, Notify, LabInfo, LabMedia, LabStatus,
  ActReceipt, ChoiceKind, ShiftAsk, ShiftCard, ShiftChoiceState, ShiftChoice, ShiftPurpose, ShiftDoc, ShiftGhost, ShiftLane, ShiftRef, ShiftRequest, ShiftRoom, ShiftRow,
  OverviewDoc, OvCalItem, OvCompany, OvConnection, OvConnections, OvCrew, OvDone, OvDraft, OvHealth, OvNeed, OvNow, OvProject, OvRequest,
  OvSchedule, OvChainStep, OvMail, OvMailAct, OvMailAnswer, OvMailAsk, OvMailbox, OvMailCompany, OvMailProposal,
} from "./types";
import { FLOW_STATIONS, RUN_STATES, type FlowChecks, type FlowLine, type FlowRun, type FlowTrain } from "./types";
import type { MergeEntry, MergeEvent, MergeRepo } from "./types";
import { CHOICE_KINDS, JOB_STATES, MODEL_TIERS, OV_CAL_KINDS, OV_DONE_KINDS, OV_NEED_KINDS, SHIFT_LANES, SHIFT_PHASES, STEP_STATES, type ShiftPhase } from "./types";

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj | null => (v !== null && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : null);
const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
// every string the store sends is read with an old roster callsign used as a name ("@FANDROID") shown as
// its new ghost ("@Builder · Max"): lib/legacy.ts; ids and other words are left as they are
const str = (v: unknown, or = ""): string => (typeof v === "string" ? unlegacy(v) : or);
const strOrNull = (v: unknown): string | null => (typeof v === "string" && v ? unlegacy(v) : null);
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const bool = (v: unknown, or = false): boolean => (typeof v === "boolean" ? v : or);
const strs = (v: unknown): string[] => arr(v).filter((x): x is string => typeof x === "string");
const oneOf = <T extends string>(v: unknown, all: readonly T[], or: T): T => ((all as readonly unknown[]).includes(v) ? (v as T) : or);
const each = <T>(v: unknown, read: (o: Obj) => T | null): T[] =>
  arr(v).flatMap((x) => {
    const o = obj(x);
    const got = o ? read(o) : null;
    return got === null ? [] : [got];
  });

// ---------------------------------------------------------------- the door and the session

function doorTile(o: Obj): DoorTile | null {
  const id = str(o.id), url = webUrl(obj(o.open)?.url);
  if (!id || !url) return null;
  return { id, job: str(o.job, id), app: str(o.app), holo: strOrNull(o.holo), open: { url } };
}

export function readDoor(doc: unknown): Door {
  const d = obj(doc) ?? {};
  const lab = obj(d.lab) ?? {}, signin = obj(d.signin) ?? {};
  const server = str(obj(d.server)?.name, "this server");
  return {
    lab: { name: str(lab.name, server), address: webUrl(lab.address) },
    server: { name: server },
    world: str(d.world, "wick"),
    door: bool(d.door, true),
    tiles: each(d.tiles, doorTile),
    signin: {
      code: bool(signin.code),
      phone: bool(signin.phone),
      account: bool(signin.account),
      // an older service says neither: it is a server's, at its console
      code_command: str(signin.code_command, "sudo bromigos server board code"),
      code_where: str(signin.code_where, "at the server"),
      deployment: oneOf(signin.deployment, ["server", "cluster"] as const, "server"),
    },
  };
}

function person(v: unknown): Person | null {
  const o = obj(v);
  if (!o) return null;
  const callsign = str(o.callsign).slice(0, 40), name = str(o.name).slice(0, 40);
  return callsign || name ? { callsign, name } : null;
}

export function readAccountFlow(doc: unknown): AccountFlow {
  const d = obj(doc) ?? {};
  const uri = webUrl(d.verification_uri), complete = webUrl(d.verification_uri_complete) ?? uri;
  const code = str(d.user_code);
  if (!str(d.flow) || !code || !uri || !complete) throw new Error("not a flow");
  return { flow: str(d.flow), user_code: code, verification_uri: uri, verification_uri_complete: complete,
    expires_in: num(d.expires_in) ?? 600, interval: Math.max(1, num(d.interval) ?? 5) };
}

export function readAccountPoll(doc: unknown): AccountPoll {
  const d = obj(doc) ?? {};
  if (d.state === "approved") return { state: "approved", session: readSession(d) };
  return { state: "pending", wait_s: Math.max(1, Math.min(60, num(d.wait_s) ?? 5)), words: str(d.words, "Waiting for you to approve the code.") };
}

function browser(o: Obj): Browser | null {
  const id = str(o.id);
  if (!id) return null;
  return { id, name: str(o.name, "A browser"), signed_in_at: num(o.signed_in_at), last_seen_at: num(o.last_seen_at), expires_at: num(o.expires_at), current: bool(o.current),
    via: oneOf(o.via, ["code", "account"] as const, "code"), role: oneOf(o.role, ["owner", "member"] as const, "owner"), account: person(o.account) };
}

export function readSession(doc: unknown): Session {
  const d = obj(doc) ?? {};
  const b = obj(d.browser);
  const signed = d.signed_in === true;
  return {
    signed_in: signed,
    role: signed ? oneOf(d.role, ["owner", "member"] as const, "member") : null,
    via: signed ? oneOf(d.via, ["code", "account"] as const, "code") : null,
    account: signed ? person(d.account) : null,
    browser: signed && b && str(b.id) ? { id: str(b.id), name: str(b.name, "This browser") } : null,
    expires_at: num(d.expires_at),
    browsers: signed ? each(d.browsers, browser) : [],
  };
}

// ---------------------------------------------------------------- a tile

const TILE_STATES: readonly TileState[] = ["ok", "starting", "updating", "degraded", "down", "unknown"];

function reading(v: unknown): Reading | null {
  const o = obj(v);
  const text = str(o?.text), at = num(o?.at);
  return o && text && at !== null ? { text, source: str(o.source, "the app"), at, max_age_s: num(o.max_age_s) ?? 900 } : null;
}

function tile(o: Obj): Tile | null {
  const id = str(o.id);
  if (!id) return null;
  const installed = bool(o.installed, true);
  const open = obj(o.open), url = webUrl(open?.url);
  const update = obj(o.update), measured = obj(o.measured), requires = obj(o.requires);
  return {
    id,
    job: str(o.job, id),
    app: str(o.app),
    holo: strOrNull(o.holo),
    group: str(o.group),
    installed,
    version: strOrNull(o.version),
    // an installed app whose state the server didn't say is unknown, never "ok"
    state: installed ? oneOf(o.state, TILE_STATES, "unknown") : null,
    state_word: strOrNull(o.state_word),
    since: num(o.since),
    reading: reading(o.reading),
    open: url ? { url, port: num(open?.port) } : null,
    update: update ? { available: bool(update.available), to: strOrNull(update.to), manual: bool(update.manual), note: str(update.note) } : null,
    measured: { ram_bytes: num(measured?.ram_bytes), disk_bytes: num(measured?.disk_bytes) },
    requires: requires ? { cpu: num(requires.cpu) ?? 0, ram_gb: num(requires.ram_gb) ?? 0, disk_gb: num(requires.disk_gb) ?? 0 } : null,
    can: strs(o.can),
    needed_by: strs(o.needed_by),
    machine: strOrNull(o.machine),
  };
}

/** The apps list: a bare array of tiles, or {apps: [...]}. Anything else (an error document) is null. */
function tiles(v: unknown): Tile[] | null {
  const list = Array.isArray(v) ? v : obj(v) && Array.isArray(obj(v)!.apps) ? (obj(v)!.apps as unknown[]) : null;
  return list ? each(list, tile) : null;
}

// ---------------------------------------------------------------- the commands' documents

const VERDICTS: readonly DriveVerdict[] = ["healthy", "watch", "checking", "worse", "replace", "unknown"];

function drive(o: Obj): Drive | null {
  const key = str(o.key) || str(o.device);
  if (!key) return null;
  const verdict = oneOf(o.verdict, VERDICTS, "unknown");
  return {
    key,
    device: str(o.device, key),
    model: str(o.model, "A drive"),
    kind: str(o.kind),
    present: bool(o.present, true),
    verdict,
    // its own word; a verdict this page doesn't know reads "cannot tell", never "healthy"
    words: verdict === "unknown" && o.verdict !== "unknown" ? "cannot tell" : str(o.words, verdict),
    summary: str(o.summary),
    advice: str(o.advice),
    since: num(o.since),
    reasons: each(o.reasons, (r) => (str(r.text) ? { level: str(r.level), text: str(r.text) } : null)),
  };
}

function storage(v: unknown): DriveHealth | null {
  const o = obj(v);
  return o && Array.isArray(o.drives) ? { checked_at: num(o.checked_at), drives: each(o.drives, drive) } : null;
}

const ts = (v: unknown): number | null => num(obj(v)?.ts) ?? num(v);
const failed = (v: unknown): boolean => str(obj(v)?.phase) === "failed";

function carried(o: Obj): CarriedDrive | null {
  return {
    name: str(o.name, "The backup drive"),
    label: str(o.label),
    model: str(o.model),
    plugged_in: typeof o.plugged_in === "boolean" ? o.plugged_in : null,
    last_good_ts: ts(o.last_good_copy),
    last_failed: failed(o.last_copy),
    stale: bool(o.stale),
  };
}

function backups(v: unknown): BackupsStatus | null {
  const o = obj(v), health = obj(o?.health);
  if (!o || !health || typeof health.state !== "string") return null; // an error document (not a server), or nothing
  const test = obj(o.last_test), run = obj(o.last_backup);
  // the last test that passed: the command's own field, else the last test when that one passed
  const proven = ts(o.last_test_passed) ?? (test && str(test.phase) === "ok" ? ts(test) : null);
  return {
    configured: bool(o.configured),
    to: str(o.to),
    health: { state: oneOf(health.state, ["ok", "attention", "waiting", "off", "unknown"] as const, "unknown"), verdict: str(health.verdict) },
    last_success_ts: ts(o.last_success),
    last_backup: run ? { ts: ts(run), failed: failed(run) } : null,
    last_test: test ? { ts: ts(test), failed: failed(test) } : null,
    proven_ts: proven,
    snapshots: num(obj(o.snapshots)?.count) ?? num(o.snapshots),
    drives: each(o.drives, carried),
  };
}

function updates(v: unknown): UpdatesStatus | null {
  const o = obj(v), u = obj(o?.updates);
  if (!u || typeof u.phase !== "string") return null;
  const secs = num(u.finished_ts);
  const parsed = typeof u.finished === "string" ? Date.parse(u.finished) : NaN;
  return {
    phase: u.phase,
    finished_at: secs !== null ? secs * 1000 : Number.isFinite(parsed) ? parsed : null,
    mode: str(u.mode),
    window: str(u.window),
    auto: bool(u.auto),
    rollbacks: arr(o!.rollbacks).length,
  };
}

// ---------------------------------------------------------------- the board

const KINDS: readonly MachineKind[] = ["server", "storage", "node", "desktop", "other"];
const SHAPES: readonly Shape[] = ["ok", "warn", "down", "unknown"];

function readings(v: unknown): MachineReadings | null {
  const o = obj(v), at = num(o?.at);
  if (!o || at === null) return null;
  return {
    cpu_pct: num(o.cpu_pct), ram_pct: num(o.ram_pct), temp_c: num(o.temp_c), ram_used_bytes: num(o.ram_used_bytes),
    ram_total_bytes: num(o.ram_total_bytes), load1: num(o.load1), net_in_mbps: num(o.net_in_mbps), net_out_mbps: num(o.net_out_mbps),
    at, max_age_s: num(o.max_age_s) ?? 45,
  };
}

function hardware(v: unknown): Hardware | null {
  const o = obj(v);
  if (!o) return null;
  return {
    cpu: num(o.cpu), ram_gb: num(o.ram_gb), disk_gb: num(o.disk_gb),
    // a card is there only when the scan said so; its kind and memory only as the scan said them
    gpu: o.gpu === true, gpu_kind: strOrNull(o.gpu_kind), gpu_name: strOrNull(o.gpu_name), gpu_vram_gb: num(o.gpu_vram_gb),
  };
}

function machine(o: Obj): Machine | null {
  const name = str(o.name);
  if (!name) return null;
  const up = obj(o.updates);
  // a machine whose state the server didn't say is unknown, never "ok"
  const state = oneOf(o.state, SHAPES, "unknown");
  return {
    name, kind: oneOf(o.kind, KINDS, "other"), here: bool(o.here), state,
    state_word: str(o.state_word, state === "ok" ? "online" : state === "unknown" ? "can't check" : "needs you"),
    roles: strs(o.roles),
    updates: up && num(up.count) !== null ? { count: num(up.count)!, security: bool(up.security) } : null,
    readings: readings(o.readings),
    apps: num(o.apps),
    hardware: hardware(o.hardware),
  };
}

const subject = (v: unknown) => {
  const o = obj(v);
  return o && str(o.name || o.id) ? { type: str(o.type), id: str(o.id), name: str(o.name) || str(o.id) } : null;
};
/** A place on this page: letters, digits, "/", "-", ".". Never an address. */
const route = (v: unknown): string | null => (typeof v === "string" && /^[a-z][a-z0-9/._-]{0,80}$/.test(v) ? v : null);

function need(o: Obj): NeedsYou | null {
  const words = str(o.words);
  if (!words) return null;
  return {
    id: str(o.id, words), machine: str(o.machine), subject: subject(o.subject),
    severity: o.severity === "critical" || o.severity === "danger" ? "critical" : "warn",
    words, detail: strOrNull(o.detail), since: num(o.since), go: route(o.go), job: strOrNull(o.job),
  };
}

function fixedRow(o: Obj): Fixed | null {
  const id = str(o.id);
  return id ? { id, machine: str(o.machine), title: strOrNull(o.title), words: str(o.words), at: num(o.at) } : null;
}

function channel(o: Obj): Channel | null {
  const name = str(o.name);
  if (!name) return null;
  const e = obj(o.last_error);
  return {
    name, type: str(o.type, name), label: str(o.label, name), on: o.on === true, read_only: o.read_only === true,
    rules: strOrNull(o.rules), detail: strOrNull(o.detail), severities: strs(o.severities), sources: strs(o.sources),
    quiet: str(o.quiet), critical_in_quiet: o.critical_in_quiet === true, address: strOrNull(o.address),
    last_ok: num(o.last_ok), last_error: e && str(e.why) ? { at: num(e.at), why: str(e.why) } : null, problems: strs(o.problems),
  };
}

function check(o: Obj): Check | null {
  const name = str(o.check);
  if (!name) return null;
  return { check: name, state: oneOf(o.state, ["ran", "skipped", "failed"] as const, "unknown"), ran_at: num(o.ran_at), error: strOrNull(o.error) };
}

/** `bromigos alerts --json`: its channels, its checks, and how many alerts each check raised. */
function notify(v: unknown): Notify | null {
  const a = obj(v);
  if (!a) return null;
  const ch = obj(a.channels);
  const raised: Record<string, number> = {};
  for (const x of arr(a.alerts)) {
    const c = str(obj(x)?.check);
    if (c) raised[c] = (raised[c] ?? 0) + 1;
  }
  return { channels: ch && Array.isArray(ch.channels) ? each(ch.channels, channel) : null, checks: each(a.checks, check), checked_at: num(a.system_checked_at), raised };
}

export function readBoard(doc: unknown): Board {
  const d = obj(doc) ?? {};
  const lab = obj(d.lab) ?? {}, server = obj(d.server) ?? {}, status = obj(d.status) ?? {}, sources = obj(d.sources) ?? {};
  const name = str(server.name) || str(d.host, "this server");
  const at = num(d.at) ?? 0, max = num(d.max_age_s) ?? 45;
  // how old the server says its reading was when it answered; a board that doesn't say is treated as old
  const age = num(d.age_s) ?? max + 1;
  const parts: Record<Part, unknown> = {
    apps: tiles(d.apps), drives: storage(d.storage), backups: backups(d.backups), updates: updates(d.updates),
    // what needs you comes from the alerts, the jobs from the activity list: unread when its command didn't answer
    alerts: obj(d.alerts) ? true : null, jobs: Array.isArray(obj(d.activity)?.jobs) ? jobs(obj(d.activity)!.jobs) : null,
  };
  const SOURCE: Record<Part, string> = { apps: "apps", drives: "storage", backups: "backups", updates: "system", alerts: "alerts", jobs: "activity" };
  const unread = (Object.keys(parts) as Part[]).filter((p) => parts[p] === null);
  const why: Board["why"] = {};
  for (const p of unread) {
    const said = strOrNull(obj(sources[SOURCE[p]])?.why) ?? (p === "backups" ? strOrNull(obj(obj(d.backups)?.error)?.message) : null);
    if (said) why[p] = said;
  }
  const machines = each(d.machines, machine);
  return {
    at, age_s: age, max_age_s: max, stale: bool(d.stale, age > max),
    lab: { name: str(lab.name, name), address: webUrl(lab.address) },
    server: { name, kind: oneOf(server.kind, KINDS, "server"), roles: strs(server.roles) },
    status: { state: oneOf(status.state, ["ok", "needs-you", "setup", "unknown"] as const, "unknown"), words: str(status.words) },
    machines,
    needs_you: each(d.needs_you, need),
    fixed: each(d.fixed, fixedRow),
    jobs: parts.jobs as JobRecord[] | null,
    apps: parts.apps as Tile[] | null,
    storage: parts.drives as DriveHealth | null,
    backups: parts.backups as BackupsStatus | null,
    updates: parts.updates as UpdatesStatus | null,
    hardwareWhy: obj(sources.budget)?.ok === false ? (strOrNull(obj(sources.budget)?.why) ?? "the scan didn't answer") : null,
    unread, why,
    actions: strs(d.actions),
    actionsSaid: Array.isArray(d.actions),
    settings: obj(d.settings) ? { door: obj(d.settings)!.door !== false, world: str(obj(d.settings)!.world, "wick") } : null,
    notify: notify(d.alerts),
  };
}

// ---------------------------------------------------------------- trends

const SERIES: readonly SeriesName[] = ["cpu_pct", "ram_pct", "net_in_mbps", "net_out_mbps", "temp_c"];

export function readVitals(doc: unknown, machineName: string, range: VitalsRange): Vitals {
  const s = obj(obj(doc)?.series) ?? {};
  const series: Vitals["series"] = {};
  for (const k of SERIES) {
    if (!Array.isArray(s[k])) continue;
    series[k] = (s[k] as unknown[]).flatMap((p) => (Array.isArray(p) && num(p[0]) !== null ? [[p[0] as number, num(p[1])] as [number, number | null]] : []));
  }
  return { machine: machineName, range, series };
}

// ---------------------------------------------------------------- jobs

function step(o: Obj): JobStep | null {
  const id = str(o.id);
  if (!id) return null;
  const p = obj(o.progress);
  return {
    id, label: str(o.label, id), state: oneOf<StepState>(o.state, STEP_STATES, "todo"), ended_at: num(o.ended_at), detail: strOrNull(o.detail),
    progress: p && num(p.done) !== null && num(p.total) !== null ? { done: num(p.done)!, total: num(p.total)!, unit: str(p.unit) } : null,
  };
}

const MEDIA_NAME = /^(pv|th|of|fm)-[0-9a-f]{16}\.(png|jpg|webp|gif|mp4|webm|glb)$/;
const mediaName = (v: unknown): string | null => (typeof v === "string" && MEDIA_NAME.test(v) ? v : null);

function labMedia(o: Obj): LabMedia | null {
  const media = mediaName(o.media), thumb = mediaName(o.thumb);
  return {
    kind: oneOf(o.kind, ["image", "video", "model3d", "file"] as const, "file"),
    name: str(o.name, media ?? "a file"), media, thumb: thumb ?? (media && /\.(png|jpg|webp|gif)$/.test(media) ? media : null),
    width: num(o.width), height: num(o.height), step: strOrNull(o.step),
  };
}

/** A lab job's `lab` object, field by field; null for anything else. A media name is only ever
 *  one the follower makes (lib/bromigos_labjobs.py, MEDIA_NAME): nothing else reaches a URL. */
export function readLab(v: unknown, result: unknown): LabInfo | null {
  const o = obj(v);
  if (!o) return null;
  const source = oneOf(o.source, ["comfyui", "feed"] as const, "comfyui");
  const preview = obj(o.preview) ? labMedia(obj(o.preview)!) : null;
  const outs = each(obj(result)?.outputs, labMedia);
  return {
    source, instance: strOrNull(o.instance), workflow: strOrNull(o.workflow), label: str(o.label, source === "feed" ? "Pipeline" : "ComfyUI"),
    prompt: strOrNull(o.prompt), client: strOrNull(o.client), position: num(o.position), ahead: num(o.ahead),
    elapsed_ms: num(o.elapsed_ms), estimate_ms: num(o.estimate_ms), estimated: bool(o.estimated), live: bool(o.live),
    preview: preview && preview.media ? preview : null,
    outputs: outs.length ? outs : each(o.outputs, labMedia),
    interrupt: bool(o.interrupt),
  };
}

export function readLabStatus(doc: unknown): LabStatus {
  const d = obj(doc) ?? {};
  return {
    following: bool(d.following), at: num(d.at),
    instances: each(d.instances, (i) => (str(i.name) ? { name: str(i.name), state: i.state === "ok" ? "ok" : "down", words: str(i.words), live: bool(i.live), relay: bool(i.relay) } : null)),
  };
}

// An AI agent's name by the record's own rule (lib/bromigos_activity.py, AGENT_OK): anything else is no name.
const agentName = (v: unknown): string | null => (typeof v === "string" && v.length <= 64 && /^[a-z0-9][a-z0-9.-]*$/.test(v) ? v : null);

export function readJob(v: unknown): JobRecord | null {
  const o = obj(v);
  const id = str(o?.id);
  // a record in a state this page doesn't know is left out, not shown as something it isn't
  if (!o || !id || !(JOB_STATES as readonly unknown[]).includes(o.state)) return null;
  const q = obj(o.question), result = obj(o.result), error = obj(o.error);
  const started = num(o.started_at) ?? num(o.updated_at) ?? 0;
  const steps = each(o.steps, step);
  const at = num(o.step);
  return {
    id, kind: str(o.kind), title: str(o.title, id), subject: subject(o.subject), state: o.state as JobState,
    waiting_for: strOrNull(o.waiting_for),
    question: q && str(q.text)
      ? { id: str(q.id), text: str(q.text), choices: each(q.choices, (c) => (str(c.id) ? { id: str(c.id), label: str(c.label, str(c.id)), danger: bool(c.danger) } : null)) }
      : null,
    steps, step: at !== null && at >= 0 && at < steps.length ? at : null,
    pct: num(o.pct), stage: strOrNull(o.stage),
    started_at: started, updated_at: num(o.updated_at) ?? started, ended_at: num(o.ended_at),
    via: str(obj(o.requested_by)?.via, "cli"),
    agent: agentName(obj(o.requested_by)?.agent),
    result: result ? { ok: bool(result.ok), summary: str(result.summary) } : null,
    error: error && str(error.words) ? { step: strOrNull(error.step), words: str(error.words), fix: strOrNull(obj(error.fix)?.label) } : null,
    parent: strOrNull(o.parent), children: strs(o.children),
    notes: each(o.notes, (n) => (str(n.words) ? { words: str(n.words), at: num(n.at) } : null)),
    can: strs(o.can),
    cancel_note: strOrNull(o.cancel_note),
    command: strs(o.command), unit: strOrNull(o.unit), log: strOrNull(o.log),
    lab: readLab(o.lab, o.result),
  };
}

const jobs = (v: unknown): JobRecord[] => arr(v).flatMap((j) => readJob(j) ?? []);

/** One event of the activity stream, or null for one this page doesn't know. */
export function readEvent(event: string, data: unknown): ActivityEvent | null {
  if (event === "snapshot") return { event, jobs: jobs(obj(data)?.jobs) };
  if (event === "job") {
    const job = readJob(data);
    return job ? { event, job } : null;
  }
  if (event === "gone") return str(obj(data)?.id) ? { event, id: str(obj(data)!.id) } : null;
  if (event === "signed-out") return { event };
  return null;
}

export function readAction(doc: unknown): ActionAnswer {
  const d = obj(doc) ?? {};
  return { job: strOrNull(d.job), words: str(d.words) };
}

// ---------------------------------------------------------------- the company room (GET /api/shift)

const ROUTE = /^\/c\/[a-z0-9][a-z0-9-]{0,62}\/s\/[A-Za-z0-9_.:#/-]{1,120}$/;
/** A title a person can read, or "": an older service's "(untitled)" stand-in is no title. Nothing
 *  titled "(untitled)" is ever shown: an item without a title is left out or named by its kind. */
const titled = (v: unknown): string => (str(v) === "(untitled)" ? "" : str(v));
/** Standing sessions hold no work of their own (docs/shift.md, "On the Lab board"): a scheduled
 *  job's lives on Schedules and Coming up with its next run, a tracker project's index and VECTOR's
 *  own conversation nowhere in the room. An older follower still sends them; the room leaves them out. */
const STANDING_KINDS = ["schedule", "tracker", "assistant"];

function shiftRow(o: Obj): ShiftRow | null {
  const id = str(o.id), route = str(o.route);
  if (!id || !ROUTE.test(route) || !titled(o.title)) return null;
  const ev = obj(o.last_event), f = obj(o.finding), a = obj(o.answered);
  return {
    id, route, short: str(o.short), title: titled(o.title), lane: oneOf(o.lane, SHIFT_LANES, "waiting"),
    phrase: str(o.phrase), next: str(o.next), ghost: str(o.ghost), kind: str(o.kind), last_seq: num(o.last_seq) ?? 0,
    updated_at: strOrNull(o.updated_at),
    finding: f && str(f.text) ? { verb: str(f.verb), text: str(f.text), who: str(f.who) } : null,
    last_event: ev && str(ev.verb) ? { verb: str(ev.verb), text: str(ev.text), who: str(ev.who), at: strOrNull(ev.at) } : null,
    proof: each(o.proof, (p) => (str(p.label) ? { kind: str(p.kind), label: str(p.label), url: webUrl(p.url), who: str(p.who) } : null)),
    answered: a && str(a.who) ? { who: str(a.who), what: str(a.what), at: strOrNull(a.at) } : null,
    attempts: each(o.attempts, (x) => ({ mode: str(x.mode), engine: str(x.engine), outcome: str(x.outcome),
      started_at: strOrNull(x.started_at), ended_at: strOrNull(x.ended_at) })),
    refs: each(o.refs, (x) => (str(x.display) ? { display: str(x.display), url: webUrl(x.url) } : null)),
    places: each(o.places, (x) => (str(x.label) ? { label: str(x.label), open: webUrl(x.open) } : null)),
    // sealed editions' metadata only: whatever else the service sends (an item, an audience, a
    // link) is never read
    editions: each(o.editions, (x) => ({ number: num(x.number), items: num(x.items) ?? 0, note: str(x.note),
      sealed_at: strOrNull(x.sealed_at), expires_at: strOrNull(x.expires_at), published: bool(x.published) })),
    ...story(o),
  };
}

const plainRef = (v: unknown): ShiftRef | null => {
  const o = obj(v);
  return o && str(o.display) ? { display: str(o.display), url: webUrl(o.url) } : null;
};
const TONES = ["ok", "bad", "wait", ""] as const;
const POINT_STATUS = ["fixed", "new", "still_open", "passed", "open"] as const;
const SEVERITIES = ["blocking", "should", "nit", ""] as const;

/** A question and its two to four choices, or null: only the choice kinds the board knows. */
function askOf(v: unknown): ShiftAsk | null {
  const a = obj(v);
  if (!a) return null;
  const choices = each(a.choices, (x): ShiftChoice | null => (str(x.label) && CHOICE_KINDS.includes(x.kind as ChoiceKind)
    ? { id: str(x.id, str(x.kind)), kind: x.kind as ChoiceKind, label: str(x.label), does: str(x.does), direction: str(x.direction) } : null)).slice(0, 4);
  return choices.length >= 2 ? { question: str(a.question), choices, ...(a.by === "tick" ? { by: "tick" as const } : {}) } : null;
}

/** The store's card (FIELDS.md, §2), as the follower cleaned it: text only, never back-ticks; a pick
 *  only with a choice it names. Null without its words: the card keeps the board's own then. */
function cardOf(v: unknown): ShiftCard | null {
  const c = obj(v);
  if (!c) return null;
  const plain = (x: unknown, n: number) => str(x).replace(/`/g, "").slice(0, n);
  const what = plain(c.what, 200), why_you = plain(c.why_you, 300);
  if (!what && !why_you) return null;
  const p = obj(c.pick);
  const pick = p && str(p.choice) && str(p.label) ? { choice: str(p.choice).slice(0, 40), label: plain(p.label, 60), why: plain(p.why, 200) } : null;
  return { what, why_you, checked: plain(c.checked, 300), pick };
}

const STAGES = [10, 25, 50, 75, 90, 100] as const;

/** A purpose line: a goal and a state of at most six words each, and one of the six stages. */
function purposeOf(v: unknown): ShiftPurpose | null {
  const p = obj(v);
  if (!p) return null;
  const short = (x: unknown) => { const t = str(x).replace(/`/g, ""); return t.length <= 40 && t.split(/\s+/).length <= 6 ? t : ""; };
  const goal = short(p.goal), state = short(p.state);
  if (!goal && !state) return null;
  const stage = (STAGES as readonly unknown[]).includes(p.stage) ? (p.stage as ShiftPurpose["stage"]) : null;
  return { goal, state, stage, stage_words: stage === null ? "" : str(p.stage_words).slice(0, 40), by: p.by === "model" ? "model" : "facts" };
}

function choiceOf(v: unknown): ShiftChoiceState | null {
  const c = obj(v);
  if (!c) return null;
  return { kind: CHOICE_KINDS.includes(c.kind as ChoiceKind) ? (c.kind as ChoiceKind) : null, state: oneOf(c.state, ["queued", "done", "refused"] as const, "queued"),
    line: str(c.line).slice(0, 200), at: strOrNull(c.at) };
}

/** The person-facing reading: text only, back-ticks never trusted to mean anything. */
function story(o: Obj) {
  const c = obj(o.counts) ?? {}, v = obj(o.verdict), ch = obj(o.change) ?? {};
  const ask = askOf(o.ask);
  return {
    plain_title: str(o.plain_title), plain: str(o.plain), what: str(o.what), why: str(o.why),
    ask: ask && ask.question ? ask : null,
    card: ask && ask.question ? cardOf(o.card) : null,
    purpose: purposeOf(o.purpose),
    choice: choiceOf(o.choice),
    counts: { tries: num(c.tries) ?? 0, reviews: num(c.reviews) ?? 0, turned_down: num(c.turned_down) ?? 0, sent_back: num(c.sent_back) ?? 0 },
    said: str(o.said),
    points: each(o.points, (x) => (str(x.text) ? { status: oneOf(x.status, POINT_STATUS, "open"), severity: oneOf(x.severity, SEVERITIES, ""),
      text: str(x.text), where: str(x.where) } : null)).slice(0, 6),
    verdict: v && str(v.word) ? { round: num(v.round), word: str(v.word), url: webUrl(v.url) } : null,
    timeline: each(o.timeline, (x) => (str(x.text) ? { at: strOrNull(x.at), tone: oneOf(x.tone, TONES, ""), text: str(x.text) } : null)).slice(-20),
    phases: each(o.phases, (x) => (time(x.at) ? { at: time(x.at)!, phase: (SHIFT_PHASES as readonly unknown[]).includes(x.phase) ? (x.phase as ShiftPhase) : "unknown" } : null)).slice(-40),
    change: { pr: plainRef(ch.pr), branch: plainRef(ch.branch), issue: plainRef(ch.issue), done_means: str(ch.done_means),
      what: str(ch.what), why: str(ch.why),
      decisions: each(ch.decisions, (x) => (str(x.what) ? { what: str(x.what), why: str(x.why) } : null)).slice(0, 4) },
    checks: each(o.checks, (x) => (str(x.name) ? { name: str(x.name), ok: bool(x.ok) } : null)).slice(0, 12),
    files: each(o.files, (x) => (str(x.name) ? { name: str(x.name), kind: str(x.kind), bytes: num(x.bytes) } : null)).slice(0, 12),
  };
}

const REQUEST_ROUTE = /^(\/c\/[a-z0-9][a-z0-9-]{0,62}\/s\/[A-Za-z0-9_.:-]{1,120})\/request\/(?:Q-[0-9]{1,9}|req_[0-9a-z]{26})$/;
const GHOST_MARK = "◇";

function shiftRequest(o: Obj): ShiftRequest | null {
  const short = str(o.short);
  if (!/^Q-[0-9]{1,9}$/.test(short)) return null;
  const m = REQUEST_ROUTE.exec(str(o.route));
  return {
    short, word: str(o.word, "Decision"), reserved: bool(o.reserved), question: str(o.question, "(no question given)"),
    scope: str(o.scope), cost: str(o.cost), audience: str(o.audience), asked_by: str(o.asked_by),
    short_session: str(o.short_session), expires_at: strOrNull(o.expires_at), asked_at: typeof o.asked_at === "string" && !Number.isNaN(Date.parse(o.asked_at)) ? o.asked_at : null, options: strs(o.options),
    session_route: m ? m[1] : null,
    card: cardOf(o.card),
    // the board never answers: whatever the service says, the words are these
    answer: "Answer on phone or CLI",
  };
}

function shiftGhost(o: Obj): ShiftGhost | null {
  // a cast ghost's name ("Builder · Max"); an old lore callsign (REDLINE) is read too, and the views
  // show it as the new ghost of its role (lib/ghosts.ts)
  // an old one is shown as its new ghost's name, never as it was
  const old = newGhostId(str(o.callsign));
  const callsign = old ? CAST_NAMES[old] : str(o.callsign);
  const known = bool(o.known) && /^(?:[A-Z][A-Za-z ]{0,30} · [A-Z][A-Za-z]{0,20}|Lead · VECTOR)$/.test(callsign);
  const lanes: Partial<Record<ShiftLane, number>> = {};
  const l = obj(o.lanes) ?? {};
  for (const k of SHIFT_LANES) if (num(l[k]) !== null) lanes[k] = num(l[k])!;
  // an unlisted ghost is a plain mark: no id or name of it is shown
  return { callsign: known ? callsign : null, mark: known ? "" : GHOST_MARK, known, sessions: strs(o.sessions), lanes, now: str(o.now) };
}

function shiftRoom(o: Obj): ShiftRoom | null {
  const tenant = str(o.tenant);
  if (!/^[a-z0-9][a-z0-9-]{0,62}$/.test(tenant)) return null;
  // the room shows work: standing sessions an older follower sent are set aside and counted, and
  // the counts, headline and crew are made again from what is left
  const aside = obj(o.set_aside) ?? {};
  const set_aside = { schedules: num(aside.schedules) ?? 0, other: num(aside.other) ?? 0 };
  let untitled = 0;
  const work = (l: Obj): ShiftRow[] => {
    const all = Array.isArray(l.rows) ? l.rows.length : 0;
    const rows = each(l.rows, shiftRow);
    untitled += all - rows.length;
    return rows.filter((r) => {
      if (!STANDING_KINDS.includes(r.kind)) return true;
      if (r.kind === "schedule") set_aside.schedules++;
      else set_aside.other++;
      return false;
    });
  };
  const lanes = each(o.lanes, (l) => (SHIFT_LANES.includes(l.id as ShiftLane) ? { id: l.id as ShiftLane, title: str(l.title), rows: work(l) } : null));
  set_aside.other += untitled;
  const counts: Partial<Record<ShiftLane, number>> = {};
  for (const l of lanes) counts[l.id] = (counts[l.id] ?? 0) + l.rows.length;
  const shown = new Set(lanes.flatMap((l) => l.rows.map((r) => r.short)));
  const n = counts.needs_you ?? 0;
  const headline = [n ? `${n} need${n === 1 ? "s" : ""} you` : "Nothing needs you", counts.working ? `${counts.working} working` : "",
    counts.waiting ? `${counts.waiting} waiting` : ""].filter(Boolean).join(" · ");
  return {
    tenant, acts: o.acts === true, headline, stopped: strs(o.stopped), counts, lanes, set_aside,
    shelf: each(o.shelf, shiftRow).filter((r) => !STANDING_KINDS.includes(r.kind)),
    answered: each(o.answered, (x) => (str(x.who) && ROUTE.test(str(x.route))
      ? { who: str(x.who), what: str(x.what), at: strOrNull(x.at), short: str(x.short), title: str(x.title), route: str(x.route) } : null)),
    requests: each(o.requests, shiftRequest),
    ghosts: each(o.ghosts, shiftGhost).filter((g) => g.sessions.length === 0 || g.sessions.some((x) => shown.has(x))),
    // a window the report doesn't know is "unknown" with the report's age: never a number made up here
    accounts: each(o.accounts, (x) => (str(x.label) ? { label: str(x.label), words: str(x.words), state: oneOf(x.state, ["available", "resting", "unknown"] as const, "unknown") } : null)),
    schedules: each(o.schedules, (x) => (str(x.name) ? { name: str(x.name), when: str(x.when), next: str(x.next), last: str(x.last),
      outcome: str(x.outcome, "no outcome reported"), url: webUrl(x.url) } : null)),
    report_age: strOrNull(o.report_age), state: o.state === "ok" ? "ok" : "down", words: str(o.words), read_at: num(o.read_at),
  };
}

export function readShift(doc: unknown): ShiftDoc {
  const d = obj(doc) ?? {};
  const errors: Record<string, string> = {};
  for (const [k, v] of Object.entries(obj(d.errors) ?? {})) if (typeof v === "string") errors[k] = v;
  const companies = each(d.companies, shiftRoom);
  return { configured: bool(d.configured), following: bool(d.following), companies, errors, ...readActing(d) };
}

/** can_act, act_why and act_companies, as GET /api/shift and /api/overview send them: acting only
 *  when the service says so in so many words. */
function readActing(d: Obj): { can_act: boolean; act_why: string; act_companies: string[] } {
  const can = d.can_act === true;
  return { can_act: can, act_why: str(d.act_why).slice(0, 300), act_companies: can ? strs(d.act_companies).filter((c) => SLUG.test(c)) : [] };
}

const ACT_ID = /^[0-9a-f]{32}$/;
const ACT_STATUS = ["queued", "sent", "failed"] as const;

export function readActReceipt(doc: unknown): ActReceipt {
  const d = obj(doc) ?? {};
  const status = (ACT_STATUS as readonly unknown[]).includes(d.status) ? (d.status as ActReceipt["status"]) : "failed";
  const consent = /^https:\/\/accounts\.google\.com\/o\/oauth2\/v2\/auth\?[!-~]{1,4000}$/;
  return { id: ACT_ID.test(str(d.id)) ? str(d.id) : "", status, words: str(d.words).slice(0, 300),
    auth_url: consent.test(str(d.auth_url)) ? str(d.auth_url) : null };
}

// ---------------------------------------------------------------- every company at once (GET /api/overview)

const SLUG = /^[a-z0-9][a-z0-9-]{0,62}$/;
const GHOST_ID = /^[a-z][a-z0-9_]{0,40}$/;
const OPEN = /^\/c\/[a-z0-9][a-z0-9-]{0,62}\/s\/ses_[0-9a-z]{26}(?:\/event\/[0-9]{1,12}|\/request\/(?:req_[0-9a-z]{26}|Q-[0-9]{1,9}))?$/;
const TIME = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z$/;
const time = (v: unknown): string | null => (typeof v === "string" && TIME.test(v) ? v : null);
// a ghost's id: a cast id, or an old one ("fandroid", "FANDROID") read as the new ghost it became
const ghostId = (v: unknown): string | null => (typeof v === "string" ? newGhostId(v) ?? (GHOST_ID.test(v) ? v : null) : null);
const open = (v: unknown): string | null => (typeof v === "string" && OPEN.test(v) ? v : null);
const tier = (v: unknown) => ((MODEL_TIERS as readonly unknown[]).includes(v) ? (v as OvCalItem["model_tier"]) : null);
const count = (v: unknown): number => Math.max(0, Math.floor(num(v) ?? 0));
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const REF = /^[A-Z0-9]{1,12}-\d{1,9}$/;
const ref = (v: unknown): string | null => (typeof v === "string" && REF.test(v) ? v : null);

function ovRequest(v: unknown): OvRequest | null {
  const o = obj(v);
  if (!o) return null;
  // what is asked, never its detail, and never a way to answer: the board has no person
  return { short_id: str(o.short_id), category: str(o.category), reserved: bool(o.reserved), question: str(o.question, "(no question given)"),
    scope: str(o.scope), why: str(o.why), short_session: str(o.short_session), expires_at: time(o.expires_at), options: strs(o.options).slice(0, 5) };
}

function ovDraft(v: unknown): OvDraft | null {
  const o = obj(v);
  if (!o || !str(o.when)) return null;
  return { action: str(o.action), title: str(o.title), when: str(o.when), next_run: time(o.next_run), tools: strs(o.tools),
    may_file: num(o.may_file), auto_start: bool(o.auto_start), model_tier: tier(o.model_tier), pr_url: webUrl(o.pr_url), because: str(o.because) };
}

function ovNeed(o: Obj): OvNeed | null {
  if (!SLUG.test(str(o.company)) || !(OV_NEED_KINDS as readonly unknown[]).includes(o.kind)) return null;
  return { company: str(o.company), kind: o.kind as OvNeed["kind"], urgency: Math.min(3, count(o.urgency)), title: titled(o.title),
    why: str(o.why), at: time(o.at), due_at: time(o.due_at), short_id: str(o.short_id), ref: ref(o.ref), url: webUrl(o.url), ghost: ghostId(o.ghost),
    request: ovRequest(o.request), schedule: ovDraft(o.schedule), open: open(o.open), plain: str(o.plain), ask: askOf(o.ask),
    card: cardOf(o.card), purpose: purposeOf(o.purpose) };
}

function ovNow(o: Obj): OvNow | null {
  if (!SLUG.test(str(o.company)) || !titled(o.title)) return null;
  const a = obj(o.attempt);
  return { company: str(o.company), short_id: str(o.short_id), kind: str(o.kind), title: titled(o.title), ghost: ghostId(o.ghost),
    lane: str(o.lane), phrase: str(o.phrase), since: time(o.since), attempt: a ? { number: num(a.number), mode: str(a.mode) } : null,
    schedule_id: strOrNull(o.schedule_id), open: open(o.open),
    // a phase the page doesn't know stays a word of its own; the station draws it as unknown (lib/station/phases.ts)
    phase: (SHIFT_PHASES as readonly unknown[]).includes(o.phase) ? (o.phase as ShiftPhase) : "unknown",
    waiting_on: strOrNull(o.waiting_on) };
}

function ovDone(o: Obj): OvDone | null {
  if (!SLUG.test(str(o.company)) || !(OV_DONE_KINDS as readonly unknown[]).includes(o.kind) || !titled(o.title)) return null;
  return { company: str(o.company), kind: o.kind as OvDone["kind"], title: titled(o.title), at: time(o.at), short_id: str(o.short_id),
    ghost: ghostId(o.ghost), url: webUrl(o.url), schedule_id: strOrNull(o.schedule_id), open: open(o.open) };
}

function ovCal(o: Obj): OvCalItem | null {
  const at = time(o.at);
  if (!SLUG.test(str(o.company)) || !at || !(OV_CAL_KINDS as readonly unknown[]).includes(o.kind) || !titled(o.title)) return null;
  return { company: str(o.company), kind: o.kind as OvCalItem["kind"], at, title: titled(o.title), schedule_id: strOrNull(o.schedule_id),
    state: str(o.state), count: num(o.count), every: str(o.every), ghost: ghostId(o.ghost), model_tier: tier(o.model_tier), tools: strs(o.tools),
    may_file: num(o.may_file), short_id: str(o.short_id), url: webUrl(o.url), open: open(o.open), all_day: bool(o.all_day),
    date: typeof o.date === "string" && DAY.test(o.date) ? o.date : null, ref: ref(o.ref), done: num(o.done), total: num(o.total),
    folded: bool(o.folded), refs: strs(o.refs).filter((r) => REF.test(r)).slice(0, 5), yours: bool(o.yours) };
}

function ovSchedule(o: Obj): OvSchedule | null {
  if (!SLUG.test(str(o.company)) || !str(o.id)) return null;
  const l = obj(o.last) ?? {};
  return { company: str(o.company), id: str(o.id), title: str(o.title, str(o.id)), when: str(o.when), ghost: ghostId(o.ghost),
    ghost_role: str(o.ghost_role), tools: strs(o.tools), may_file: num(o.may_file), auto_start: bool(o.auto_start), model_tier: tier(o.model_tier),
    enabled: bool(o.enabled, true), next_run: time(o.next_run),
    last: { at: time(l.at), result: str(l.result), words: str(l.words), url: webUrl(l.url) } };
}

function ovCrew(o: Obj): OvCrew | null {
  const ghost = ghostId(o.ghost);
  if (!SLUG.test(str(o.company)) || !ghost) return null;
  const w = obj(o.week) ?? {};
  const rate = num(o.success_rate);
  return { company: str(o.company), ghost, roles: strs(o.roles), schedules: strs(o.schedules),
    week: { sessions: count(w.sessions), attempts: count(w.attempts), merged: count(w.merged), closed: count(w.closed), reviews: count(w.reviews),
      runs: count(w.runs), runs_failed: count(w.runs_failed) },
    success_rate: rate !== null && rate >= 0 && rate <= 1 ? rate : null, success_basis: str(o.success_basis), cost_tier: tier(o.cost_tier),
    last_seen_at: time(o.last_seen_at), now: count(o.now), plate: plate(o.plate) };
}

function plate(v: unknown): OvCrew["plate"] {
  const p = obj(v) ?? {};
  return { open: count(p.open), started: count(p.started), due_soon: count(p.due_soon),
    items: each(p.items, (i) => (ref(i.ref) ? { ref: ref(i.ref)!, title: titled(i.title) || ref(i.ref)!, due: typeof i.due === "string" && DAY.test(i.due) ? i.due : null } : null)).slice(0, 5) };
}

const PROJECT = /^[A-Za-z0-9._-]{1,100}$/;
const HEALTH_CHECKS = ["ci_green", "bugs_triaged", "deps_current", "docs_match", "release_cadence"] as const;
const maybe = <T extends string>(v: unknown, allowed: readonly T[]): T | null => ((allowed as readonly unknown[]).includes(v) ? (v as T) : null);
const whole = (v: unknown): number | null => {
  const n = num(v);
  return n !== null && n >= 0 ? Math.floor(n) : null;
};

function ovProject(o: Obj): OvProject | null {
  const at = time(o.checked_at);
  const status = maybe(o.status, ["active", "maintained"] as const);
  if (!SLUG.test(str(o.company)) || !PROJECT.test(str(o.project)) || !at || !status) return null;
  const c = obj(o.checks) ?? {};
  const checks: OvProject["checks"] = {};
  for (const k of HEALTH_CHECKS) {
    const v = maybe(c[k], ["ok", "attention", "unknown"] as const);
    if (v) checks[k] = v;
  }
  return { company: str(o.company), project: str(o.project), status, overall: maybe(o.overall, ["healthy", "attention", "unknown"] as const) ?? "unknown",
    ci: maybe(o.ci, ["green", "red", "none", "running"] as const), open_bugs: whole(o.open_bugs), untriaged_bugs: whole(o.untriaged_bugs),
    days_since_release: whole(o.days_since_release), unreleased_commits: whole(o.unreleased_commits), docs_gaps: count(o.docs_gaps),
    checked_at: at, checks, url: webUrl(o.url) };
}

// What each company has connected for its agents (the engine's docs/connections.md): every
// field checked; a word the board doesn't know drops the row, never the page.
const CN_GROUPS = ["workspace", "mail", "tracker", "code", "models", "tools", "budgets", "social"] as const;
const CN_STATES = ["connected", "not_connected", "needs_signin", "refused", "expiring", "not_available", "on", "off", "stopped", "benched"] as const;
const CN_HOW = ["oauth", "token", "settings", "lab", "later"] as const;
const CN_ID = /^[a-z][a-z0-9_.-]{0,59}$/;
const AMOUNT = /^-?[0-9]{1,12}(\.[0-9]{1,2})?$/;
const amount = (v: unknown): string | null => (typeof v === "string" && AMOUNT.test(v) ? v : null);
const line = (v: unknown, n: number): string | null => (typeof v === "string" && v ? v.slice(0, n) : null);

function ovConnection(o: Obj): OvConnection | null {
  const group = maybe(o.group, CN_GROUPS), state = maybe(o.state, CN_STATES);
  if (!CN_ID.test(str(o.id)) || !group || !state) return null;
  const b = obj(o.budget), sw = obj(o.switches), u = obj(o.usage);
  return {
    id: str(o.id), group, state, name: str(o.name, str(o.id)).slice(0, 80), provider: line(o.provider, 40), as_whom: line(o.as_whom, 120),
    since: time(o.since), may: strs(o.may).filter((m): m is "read" | "write" | "act" => m === "read" || m === "write" || m === "act"),
    outward: bool(o.outward), last_ok: time(o.last_ok), last_refused: time(o.last_refused), refused_reason: line(o.refused_reason, 40),
    expires_at: time(o.expires_at), about: line(o.about, 300), needs: line(o.needs, 300), connect: oneOf(o.connect, CN_HOW, "lab"),
    host: line(o.host, 120), account: line(o.account, 20), borrowed_from: SLUG.test(str(o.borrowed_from)) ? str(o.borrowed_from) : null,
    customer_data: maybe(o.customer_data, ["marked", "not_marked"] as const), acts: whole(o.acts), queries: whole(o.queries),
    budget: b ? { unit: line(b.unit, 10), period: maybe(b.period, ["day", "week", "month"] as const), period_end: time(b.period_end),
      budget: amount(b.budget), spent: amount(b.spent), reserved: amount(b.reserved), left: amount(b.left), per_act: amount(b.per_act),
      per_run: amount(b.per_run), acts: whole(b.acts), unknown: whole(b.unknown), refused_24h: whole(b.refused_24h), held: whole(b.held) } : null,
    switches: sw ? { acts: oneOf(sw.acts, ["on", "off"] as const, "off"), outward: oneOf(sw.outward, ["on", "off"] as const, "off"), stop: bool(sw.stop) } : null,
    usage: u ? { state: maybe(u.state, ["available", "resting"] as const), used_pct: whole(u.used_pct), window: line(u.window, 40),
      resets_at: time(u.resets_at), until: time(u.until), as_of: time(u.as_of) } : null,
  };
}

function ovConnections(o: Obj): OvConnections | null {
  if (!SLUG.test(str(o.company))) return null;
  return { company: str(o.company), synced_at: time(o.synced_at), heard_at: time(o.heard_at), stale: bool(o.stale), says: line(o.says, 200),
    entries: each(o.entries, ovConnection) };
}

export function readOverview(doc: unknown): OverviewDoc {
  const d = obj(doc) ?? {};
  const errors: Record<string, string> = {};
  for (const [k, v] of Object.entries(obj(d.errors) ?? {})) if (typeof v === "string") errors[k] = v;
  const seen = new Set<string>();
  const companies = each(d.companies, (c): OvCompany | null => {
    const slug = str(c.slug);
    if (!SLUG.test(slug) || seen.has(slug)) return null;
    seen.add(slug);
    const color = num(c.color);
    return { slug, name: str(c.name, slug), color: color !== null && color >= 0 && color <= 7 ? Math.floor(color) : seen.size - 1 };
  });
  const known = (x: { company: string }) => seen.has(x.company);
  // a writer past its time: the company's numbers may be old (its tick stopped reporting)
  const at = time(d.generated_at);
  const stale: Record<string, string[]> = {};
  for (const [k, v] of Object.entries(obj(d.sources) ?? {})) {
    if (!seen.has(k)) continue;
    const late = each(v, (s) => (time(s.stale_after) && at && time(s.stale_after)! < at && str(s.adapter) ? str(s.adapter) : null));
    if (late.length) stale[k] = late;
  }
  const lists = each(d.ticket_lists, (t) => {
    const synced = time(t.synced_at);
    return bool(t.stale) && synced !== null && str(t.age) ? { company: str(t.company), project: str(t.project), synced_at: synced, age: str(t.age) } : null;
  }).filter(known).sort((a, b) => (a.synced_at < b.synced_at ? -1 : 1));
  return {
    ...readActing(d),
    configured: bool(d.configured), available: bool(d.available) && companies.length > 0, following: bool(d.following),
    generated_at: at, read_at: num(d.read_at), companies,
    needs_you: each(d.needs_you, ovNeed).filter(known), now: each(d.now, ovNow).filter(known), upcoming: each(d.upcoming, ovCal).filter(known),
    done: each(d.done, ovDone).filter(known), calendar: each(d.calendar, ovCal).filter(known),
    any_ghost: each(d.any_ghost, (p) => (SLUG.test(str(p.company)) ? { company: str(p.company), ...plate(p) } : null)).filter(known),
    calendar_from: time(d.calendar_from), calendar_to: time(d.calendar_to), truncated: bool(d.truncated),
    schedules: each(d.schedules, ovSchedule).filter(known), crew: each(d.crew, ovCrew).filter(known),
    projects: each(d.projects, ovProject).filter(known).filter((p) => p.status === "active"), stale, errors,
    stale_tickets: lists.filter((t, i) => lists.findIndex((x) => x.company === t.company) === i),
    connections: each(d.connections, ovConnections).filter(known),
    health: each(d.health, (h): OvHealth | null => (SLUG.test(str(h.company)) ? { company: str(h.company),
      state: (["ok", "down", "absent", "never"] as const).find((x) => x === h.state) ?? "down", ever_read: bool(h.ever_read), last_ok_at: num(h.last_ok_at),
      failing: bool(h.failing), down_since: num(h.down_since), checked_at: num(h.checked_at), words: str(h.words) } : null)),
    flow_line: readFlowLine(d.flow_line, seen),
    merge_line: readMergeLine(d.merge_line, seen),
    mail: readMail(d.mail, seen),
  };
}

// ---------------------------------------------------------------- the mailboxes (docs/shift.md, "Mail")
// As bromigos_homelab.overview.clean_mail keeps them: ids, codes, counts and Gmail links, never an
// address, a subject or a body. A row this can't read is left out; the tab never breaks for one.
const MAIL_ID = { act: /^a[0-9a-f]{16}$/, proposal: /^p[0-9a-f]{16}$/, ask: /^k[0-9a-f]{16}$/ };
const MAILBOX = /^(default|[a-z][a-z0-9-]{0,30})$/;
const THREAD = /^[0-9a-f]{8,32}$/;
const DRAFT = /^(r-?[0-9]{1,25}|[0-9a-f]{8,32})$/;
const WORD = /^[a-z][a-z0-9_-]{0,30}$/;
const SHORT = /^GS-[1-9][0-9]{0,15}$/;
const SES_OPEN = /^\/c\/[a-z0-9][a-z0-9-]{0,62}\/s\/ses_[0-9a-z]{26}$/;
const MAIL_REPO = /^[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[A-Za-z0-9._-]{1,100}$/;
const GMAIL = /^https:\/\/mail\.google\.com\/mail\/u\/[0-9]{1,2}\/#[a-z]{1,20}\/[0-9a-f]{8,32}$/;
const MAIL_OPS = ["label_create", "filter_create", "label_add", "label_remove", "label_delete", "filter_delete", "archive", "unarchive",
  "mark_read", "mark_unread", "star", "unstar", "draft_create", "draft_delete", "trash", "untrash"] as const;
const CHAIN_ENDS = ["open", "started", "merged", "live", "closed", "dropped", "failed"] as const;
const re = (v: unknown, p: RegExp): string | null => (typeof v === "string" && p.test(v) ? v : null);

function chainStep(o: Obj): OvChainStep | null {
  const at = time(o.at), title = str(o.title).slice(0, 160);
  if (o.kind === "ticket") {
    const ref = re(o.ref, REF), url = webUrl(o.url);
    return ref ? { kind: "ticket", ref, title, url: url && url.startsWith("https://") ? url : null, at } : null;
  }
  if (o.kind === "session") {
    const short_id = re(o.short_id, SHORT), open = re(o.open, SES_OPEN);
    return short_id || open ? { kind: "session", short_id, title, open, at } : null;
  }
  if (o.kind === "pull") {
    const repo = re(o.repo, MAIL_REPO), number = whole(o.number);
    return repo && number ? { kind: "pull", repo, number, title, url: GITHUB(o.url), at } : null;
  }
  if (o.kind === "result") {
    const state = maybe(o.state, CHAIN_ENDS);
    return state ? { kind: "result", state, at } : null;
  }
  return null;
}

function mailAnswer(v: unknown): OvMailAnswer | null {
  const o = obj(v);
  const choice = o ? maybe(o.choice, ["send", "not_now", "accept", "decline"] as const) : null;
  return o && choice ? { choice, result: re(o.result, WORD), why: strOrNull(o.why)?.slice(0, 160) ?? null, at: time(o.at) } : null;
}

function mailCompany(o: Obj): OvMailCompany | null {
  if (!SLUG.test(str(o.company))) return null;
  const chain = (v: unknown) => each(v, chainStep).slice(0, 8);
  const mailboxes = each(o.mailboxes, (b): OvMailbox | null => {
    const account = re(b.account, MAILBOX);
    return account ? { account, at: time(b.at), dry_run: bool(b.dry_run), seen: whole(b.seen), acted: whole(b.acted), would: whole(b.would),
      needs_you: whole(b.needs_you) } : null;
  });
  const acts = each(o.acts, (a): OvMailAct | null => {
    const act_id = re(a.act_id, MAIL_ID.act), op = maybe(a.op, MAIL_OPS);
    return act_id && op ? { act_id, account: re(a.account, MAILBOX), op, thread: re(a.thread, THREAD), why: str(a.why).slice(0, 160),
      by: re(a.by, WORD), dry_run: bool(a.dry_run), at: time(a.at), undo: re(a.undo, WORD), can_undo: bool(a.can_undo), chain: chain(a.chain) } : null;
  });
  const proposals = each(o.proposals, (p): OvMailProposal | null => {
    const proposal_id = re(p.proposal_id, MAIL_ID.proposal);
    return proposal_id ? { proposal_id, account: re(p.account, MAILBOX), thread: re(p.thread, THREAD), category: re(p.category, WORD),
      label: str(p.label).slice(0, 60), archive: bool(p.archive), cases: whole(p.cases), why: str(p.why).slice(0, 160), at: time(p.at),
      answer: mailAnswer(p.answer), can_decide: bool(p.can_decide), chain: chain(p.chain) } : null;
  });
  const asks = each(o.asks, (k): OvMailAsk | null => {
    const ask_id = re(k.ask_id, MAIL_ID.ask);
    return ask_id ? { ask_id, account: re(k.account, MAILBOX), draft: re(k.draft, DRAFT), thread: re(k.thread, THREAD),
      kind: oneOf(k.kind, ["reply", "follow_up"] as const, "reply"), recipients: whole(k.recipients), why: str(k.why).slice(0, 160),
      at: time(k.at), link: re(k.link, GMAIL), answer: mailAnswer(k.answer), sent: bool(k.sent), can_send: bool(k.can_send), chain: chain(k.chain) } : null;
  });
  return { company: str(o.company), mailboxes, acts, proposals, asks, corrected_7d: whole(o.corrected_7d) };
}

/** GET /api/overview's `mail`: missing (a store from before the route) is "absent". */
export function readMail(v: unknown, seen: Set<string>): OvMail {
  const o = obj(v);
  const state = o ? maybe(o.state, ["ok", "absent", "owners"] as const) : null;
  if (!o || !state) return { state: "absent", companies: [] };
  return { state, companies: state === "ok" ? each(o.companies, mailCompany).filter((c) => seen.has(c.company)) : [] };
}

// ---------------------------------------------------------------- the line (docs/shift.md, "Flow")
const GITHUB = (v: unknown): string | null => {
  const u = webUrl(v);
  return u && u.startsWith("https://github.com/") ? u : null;
};
const REPO = /^[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[A-Za-z0-9._-]{1,100}$/;

function readMergeLine(v: unknown, companies: Set<string>): MergeRepo[] {
  const line = obj(v);
  if (line?.state !== "ok") return [];
  return each(line.repos, (r): MergeRepo | null => {
    const company = str(r.company), repo = str(r.repo);
    if (!companies.has(company) || !REPO.test(repo)) return null;
    const pull = (e: Obj) => {
      const route = open(e.open);
      return { number: count(e.number), title: titled(e.title) || "Untitled work", ghost: ghostId(e.ghost), pr_url: GITHUB(e.pr_url),
        open: route?.startsWith(`/c/${company}/s/`) && route.split("/").length === 5 ? route : null };
    };
    return { company, as_of: time(r.as_of), repo, name: str(r.name) || repo, branch: str(r.branch), shadow: bool(r.shadow), stale: bool(r.stale),
      build: whole(r.build), age_s: whole(r.age_s),
      entries: each(r.entries, (e): MergeEntry | null => {
        const doing = maybe(e.doing, ["testing", "waiting", "deferred"] as const);
        if (!doing || !count(e.number)) return null;
        return { ...pull(e), doing, position: count(e.position), front: bool(e.front), failing: strs(e.failing),
          verdict: maybe(e.verdict, ["green", "red", "pending", "held", "nochecks"] as const), checks_url: GITHUB(e.checks_url),
          waited_s: whole(e.waited_s), testing_s: whole(e.testing_s), runs: each(e.runs, (x) => ({ name: str(x.name),
            status: str(x.status), conclusion: str(x.conclusion), running: bool(x.running), waited_s: whole(x.waited_s),
            ran_s: whole(x.ran_s), url: GITHUB(x.url) })).slice(0, 256) };
      }).slice(0, 256),
      events: each(r.events, (e): MergeEvent | null => {
        const what = maybe(e.what, ["merged", "dequeued", "lost"] as const);
        return what && count(e.number) ? { ...pull(e), what, at: time(e.at), why: str(e.why), shadow: bool(e.shadow) } : null;
      }).slice(0, 40) };
  });
}

function flowChecks(v: unknown): FlowChecks | null {
  const o = obj(v);
  if (!o) return null;
  return { state: oneOf(o.state, RUN_STATES, "unknown"), runs: count(o.runs), jobs_done: count(o.jobs_done), jobs_total: count(o.jobs_total),
    steps_done: count(o.steps_done), steps_total: count(o.steps_total), failed: strs(o.failed).slice(0, 6), url: GITHUB(o.url) };
}

function flowTrain(o: Obj): FlowTrain | null {
  const title = titled(o.title);
  if (!title) return null;
  return { short_id: str(o.short_id), title, ghost: ghostId(o.ghost), open: open(o.open), word: str(o.word), since: time(o.since),
    attempt: whole(o.attempt), why: str(o.why), phase: str(o.phase), checks: flowChecks(o.checks) };
}

/** GET /api/overview's flow_line, every field checked; null from a follower older than the line. */
export function readFlowLine(v: unknown, companies: Set<string>): FlowLine | null {
  const d = obj(v);
  if (!d) return null;
  const stationIds = new Set<string>(FLOW_STATIONS);
  const runs = each(d.runs, (r): FlowRun | null => {
    if (!companies.has(str(r.company)) || !REPO.test(str(r.repo))) return null;
    return { company: str(r.company), repo: str(r.repo), pr: whole(r.pr), pr_url: GITHUB(r.pr_url), branch: strOrNull(r.branch),
      short_id: strOrNull(r.short_id), title: titled(r.title) || null, ghost: ghostId(r.ghost), open: open(r.open), name: str(r.name, "checks"),
      display_title: strOrNull(r.display_title), state: oneOf(r.state, RUN_STATES, "unknown"), attempt: whole(r.attempt),
      started_at: time(r.started_at), updated_at: time(r.updated_at), url: GITHUB(r.url),
      jobs: each(r.jobs, (j) => ({ name: str(j.name, "job"), state: oneOf(j.state, RUN_STATES, "unknown"), started_at: time(j.started_at),
        completed_at: time(j.completed_at), steps_done: whole(j.steps_done), steps_total: whole(j.steps_total) })).slice(0, 60) };
  });
  return {
    stations: each(d.stations, (s) => (stationIds.has(str(s.id)) ? { id: s.id as FlowLine["stations"][number]["id"], label: str(s.label), hint: str(s.hint) } : null)),
    companies: each(d.companies, (c) => (companies.has(str(c.company)) ? {
      company: str(c.company),
      stations: each(c.stations, (s) => (stationIds.has(str(s.id)) ? { id: s.id as FlowLine["stations"][number]["id"], count: count(s.count),
        trains: each(s.trains, flowTrain).slice(0, 12) } : null)),
      siding: each(c.siding, flowTrain).slice(0, 12), siding_count: count(c.siding_count),
      days: each(c.days, (x) => (DAY.test(str(x.day)) ? { day: str(x.day), started: whole(x.started), merged: whole(x.merged), live: whole(x.live),
        partial: bool(x.partial) } : null)),
      runs_running: count(c.runs_running),
      runs_on_line: count(c.runs_on_line),
    } : null)),
    runners: each(d.runners, (r) => (str(r.label) ? { label: str(r.label), set: str(r.set, "other"), running: whole(r.running), queued: whole(r.queued),
      max: whole(r.max), companies: strs(r.companies).filter((c) => companies.has(c)) } : null)),
    slots: { in_use: whole(obj(d.slots)?.in_use), capacity: whole(obj(d.slots)?.capacity) },
    runs, flow_state: str(d.flow_state, "absent"), checks_state: str(d.checks_state, "absent"),
    checks_as_of: each(d.checks_as_of, (a) => (companies.has(str(a.company)) ? { company: str(a.company), as_of: time(a.as_of), stale: bool(a.stale) } : null)),
  };
}

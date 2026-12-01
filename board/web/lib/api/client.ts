// The client for the board's API: /api/door, /api/session, /api/board, /api/vitals, the activity
// stream /api/activity (Server-Sent Events) and /api/actions. Same origin only; the session is
// the service's HttpOnly cookie, which this code never reads. Every request that changes
// something carries X-Bromigos-Board: 1 and a JSON body (the service refuses one without them).
// Every answer goes through lib/api/read.ts before anything else sees it.
//
// In a fixture build (BOARD_FIXTURES=1, never the package's) `?fixture=NAME` swaps the API
// for fixtures/NAME.json, so pages can be built and tested without a server.

import { ApiError, cleanCode } from "./errors";
import { fixtureApi, fixtureName } from "./fixtures";
import { readAccountFlow, readAccountPoll, readAction, readActReceipt, readBoard, readDoor, readEvent, readLabStatus, readOverview, readSession, readShift, readVitals } from "./read";
import type { AccountFlow, AccountPoll, ActionAnswer, ActReceipt, ActTarget, ActivityEvent, Board, Door, JobBody, JobRecord, JobVerb, LabStatus, OverviewDoc, Session, ShiftDoc, Vitals, VitalsRange } from "./types";

export { ApiError, cleanCode } from "./errors";

/** The stream as the page sees it: open, or closed and trying again. */
export interface Stream {
  close(): void;
}

/** The calls the page makes. The real one talks to the service; the fixture one reads a file. */
export interface Api {
  door(): Promise<Door>;
  session(): Promise<Session>;
  signIn(code: string): Promise<Session>;
  /** Start signing in with a Bromigos account: a code to approve on any signed-in device. */
  accountStart(): Promise<AccountFlow>;
  /** Whether it was approved; signed in when it was. Declined, ran out, not shared: ApiError. */
  accountPoll(flow: string): Promise<AccountPoll>;
  accountCancel(flow: string): Promise<void>;
  signOut(): Promise<Session>;
  signOutBrowser(id: string): Promise<Session>;
  board(): Promise<Board>;
  /** One machine's trends; ApiError 404 while the server keeps none. */
  vitals(machine: string, range: VitalsRange): Promise<Vitals>;
  /** Opens the activity stream, and reopens it whenever it ends, until close(). `up` says
   *  whether it is connected; `ended` is called each time a connection is refused or lost. */
  activity(on: (ev: ActivityEvent) => void, up: (connected: boolean) => void, ended: () => void): Stream;
  /** Add, restart or remove an app (the service's actions). Removing keeps the app's data,
   *  unless `more` asks to delete it: that takes a fresh one-time code, which root checks. */
  act(verb: "add" | "restart" | "remove", app: string, more?: { delete_data: true; code: string }): Promise<ActionAnswer>;
  /** A job's own action (the service's POST /api/activity/<id>/<verb>): answer its question
   *  (a choice that can't be undone also carries a fresh code), stop it, or start it again. */
  jobAct(verb: JobVerb, job: string, body: JobBody): Promise<ActionAnswer>;
  /** The lab follower's word on each ComfyUI (GET /api/lab). */
  lab(): Promise<LabStatus>;
  /** Each company's room, as the lab follower last read its session store (GET /api/shift). */
  shift(): Promise<ShiftDoc>;
  /** Every company at once: the Command Center, calendar, job catalog and crew (GET /api/overview). */
  overview(): Promise<OverviewDoc>;
  /** Where a picture, clip or model the lab follower keeps is served: same origin, by its name. */
  mediaUrl(name: string): string;
  /** A card's choice, sent as the signed-in owner (POST /api/shift/act): the card, the choice's id
   *  and the person's own words. The service checks it against the card and queues it. */
  shiftAct(target: ActTarget, choice: string, words: string): Promise<ActReceipt>;
  /** A founder's Connect, started at the lab's connections receiver (POST /api/shift/connect). */
  shiftConnect(company: string, connection: "google", customerData: Record<string, unknown>): Promise<ActReceipt>;
  /** What became of it (GET /api/shift/act/<id>): queued, sent or failed, in words. */
  actReceipt(id: string): Promise<ActReceipt>;
}

const HEADERS = { "X-Bromigos-Board": "1", "Content-Type": "application/json" };
const TIMEOUT_MS = 20_000;

/** What the page says to a 503 `busy` that came without the service's own words. */
export const BUSY_WORDS = "The server is busy. Try again in a moment.";

async function call(path: string, init?: RequestInit): Promise<unknown> {
  let res: Response;
  try {
    res = await fetch(path, { credentials: "same-origin", cache: "no-store", signal: AbortSignal.timeout(TIMEOUT_MS), ...init });
  } catch {
    throw new ApiError(0, "unreachable", "The server isn't answering.");
  }
  let doc: unknown = null;
  try {
    doc = JSON.parse(await res.text());
  } catch {
    doc = null; // not JSON: a proxy's error page, or a route the service doesn't have
  }
  if (!res.ok) {
    const err = (doc as { error?: { code?: unknown; words?: unknown } } | null)?.error;
    const retry = Number(res.headers.get("Retry-After"));
    const said = typeof err?.words === "string" && err.words ? err.words : null;
    // 503 `busy`: many codes were being checked at once and this one waited too long for its turn.
    // Nothing was wrong with it, and nothing was used up: the same request works in a moment.
    // (A 503 without words stays "couldn't answer": it may be the service restarting.)
    // The service words it itself ("…Your code wasn't used. Try it again in a moment."): shown as it is.
    const busy = res.status === 503 && err?.code === "busy";
    throw new ApiError(
      res.status,
      busy ? "busy" : typeof err?.code === "string" ? err.code : `http-${res.status}`,
      said ?? (busy ? BUSY_WORDS : res.status >= 500 ? "The server couldn't answer just now." : "The server couldn't do that."),
      Number.isFinite(retry) && retry > 0 ? retry : null,
    );
  }
  if (doc === null) throw new ApiError(res.status, "not-json", "The server's answer couldn't be read.");
  return doc;
}

const send = (method: string, path: string, body?: unknown) => call(path, { method, headers: HEADERS, body: JSON.stringify(body ?? {}) });

const REOPEN_MS = [1_000, 3_000, 5_000, 15_000];

const realApi: Api = {
  door: async () => readDoor(await call("/api/door")),
  session: async () => readSession(await call("/api/session")),
  signIn: async (code) => readSession(await send("POST", "/api/session", { code: cleanCode(code) })),
  accountStart: async () => readAccountFlow(await send("POST", "/api/session/account")),
  accountPoll: async (flow) => readAccountPoll(await send("POST", "/api/session/account/poll", { flow })),
  accountCancel: async (flow) => {
    await send("DELETE", "/api/session/account", { flow });
  },
  signOut: async () => readSession(await send("DELETE", "/api/session")),
  signOutBrowser: async (id) => readSession(await send("DELETE", `/api/session/${encodeURIComponent(id)}`)),
  board: async () => readBoard(await call("/api/board")),
  vitals: async (machine, range) => readVitals(await call(`/api/vitals?machine=${encodeURIComponent(machine)}&range=${range}`), machine, range),
  activity(on, up, ended) {
    let es: EventSource | null = null, timer = 0, tries = 0, closed = false;
    const open = () => {
      if (closed) return;
      const src = (es = new EventSource("/api/activity"));
      const pass = (event: string) => (m: MessageEvent) => {
        let data: unknown = null;
        try {
          data = JSON.parse(m.data);
        } catch {
          return; // a broken event is skipped; the next snapshot puts it right
        }
        const ev = readEvent(event, data);
        if (ev) on(ev);
      };
      for (const e of ["snapshot", "job", "gone", "signed-out"]) src.addEventListener(e, pass(e));
      src.onopen = () => {
        tries = 0;
        up(true);
      };
      // An error ends this connection. The browser retries a dropped one by itself, but not one
      // the server refused (a 502 while the service restarts, a 401): either way this one is
      // closed and a new one opened on a timer, so the stream always comes back.
      src.onerror = () => {
        src.close();
        if (closed || es !== src) return;
        up(false);
        ended();
        timer = window.setTimeout(open, REOPEN_MS[Math.min(tries++, REOPEN_MS.length - 1)]);
      };
    };
    open();
    return {
      close() {
        closed = true;
        window.clearTimeout(timer);
        es?.close();
      },
    };
  },
  act: async (verb, app, more) => readAction(await send("POST", "/api/actions", { verb, app, ...(more ?? {}) })),
  jobAct: async (verb, job, body) => readAction(await send("POST", `/api/activity/${encodeURIComponent(job)}/${verb}`, body)),
  lab: async () => readLabStatus(await call("/api/lab")),
  shift: async () => readShift(await call("/api/shift")),
  overview: async () => readOverview(await call("/api/overview")),
  mediaUrl: (name) => `/api/lab/media/${encodeURIComponent(name)}`,
  shiftAct: async (target, choice, words) => readActReceipt(await send("POST", "/api/shift/act", { ...target, choice, words })),
  shiftConnect: async (company, connection, customerData) =>
    readActReceipt(await send("POST", "/api/shift/connect", { company, connection, customer_data: customerData })),
  actReceipt: async (id) => readActReceipt(await call(`/api/shift/act/${encodeURIComponent(id)}`)),
};

let chosen: Api | null = null;

/** The API for this page load: the fixture's when a fixture build names one, else the server's. */
export function api(): Api {
  if (!chosen) {
    // compiled to `null` outside a fixture build, so the fixture code isn't in the package at all
    const name = process.env.NEXT_PUBLIC_BOARD_FIXTURES === "1" ? fixtureName() : null;
    // (a fixture sends a choice to the network as the page does, for a test to answer: tests/room.spec.ts)
    chosen = name ? { ...fixtureApi(name), shiftAct: realApi.shiftAct, shiftConnect: realApi.shiftConnect, actReceipt: realApi.actReceipt } : realApi;
  }
  return chosen;
}

/** Newest first. */
export const byNewest = (a: JobRecord, b: JobRecord) => b.started_at - a.started_at || (a.id < b.id ? 1 : -1);

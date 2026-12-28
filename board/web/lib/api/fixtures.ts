// Fixture mode: a fixture build (BOARD_FIXTURES=1) reads `?fixture=NAME` and answers every API
// call from fixtures/NAME.json (copied to /fixtures/ by scripts/postbuild.mjs). The package's
// build leaves this out, so the installed page always talks to the server.
//
// A fixture file is one page state of the whole lab, in the documents the service sends (the
// same shapes: tests/shapes.spec.ts checks them against real answers), read by the same reader
// as the real ones (lib/api/read.ts):
//   { "about": "…",
//     "door": <GET /api/door>, "session": <GET /api/session>, "board": <GET /api/board>,
//     "signin": { "code": "…", "session": <the session after it> } | absent,
//     "account": { "start": <POST /api/session/account>, "polls": [<POST …/poll answers, in turn>] } | absent,
//                  (window.__boardAccount = "not-shared" | "denied" picks that ending instead, for a test)
//     "activity": [<job record>…],                  the stream's first snapshot
//     "stream": [ { "after_ms": 600, "event": "job" | "gone", "data": … } ],  replayed after it
//     "vitals": { "myserver/24h": <GET /api/vitals> },
//     "lab": <GET /api/lab>,                            the lab follower's word (absent: not following)
//     "shift": <GET /api/shift>,                        the company room (absent: no [[shift]] set up)
//     "overview": <GET /api/overview> }                 every company at once (absent: an older store)
// The lab's media come from fixtures/lab/NAME (scripts/make-fixtures.mjs copies the repository's
// own art there under the follower's names).
// Any document may be {"$status": N, "$error": {"code", "words"}} to stand for an error answer.

import type { Api } from "./client";
import { ApiError, cleanCode } from "./errors";
import { readAccountFlow, readAccountPoll, readAction, readBoard, readDoor, readEvent, readLabStatus, readOverview, readSession, readShift, readVitals } from "./read";
import type { Session } from "./types";

type Err = { $status: number; $error?: { code: string; words: string } };

interface Fixture {
  door: unknown;
  session: unknown;
  board: unknown;
  signin?: { code: string; session: unknown };
  account?: { start: unknown; polls: unknown[]; endings?: Record<string, unknown> };
  activity: unknown[];
  stream?: { after_ms: number; event: string; data: unknown }[];
  vitals?: Record<string, unknown>;
  lab?: unknown;
  shift?: unknown;
  overview?: unknown;
  mailPreview?: unknown;
}

export function fixtureName(): string | null {
  if (typeof window === "undefined") return null;
  const name = new URLSearchParams(window.location.search).get("fixture");
  return name && /^[a-z0-9-]{1,64}$/.test(name) ? name : null;
}

const SIGNED_OUT = readSession(null);

/** Every call but sending a card's choice, which goes to the network in a fixture build too (client.ts). */
export function fixtureApi(name: string): Omit<Api, "shiftAct" | "shiftConnect" | "actReceipt"> {
  let fx: Promise<Fixture> | null = null;
  const load = () =>
    (fx ??= fetch(`/fixtures/${name}.json`, { cache: "no-store" }).then((r) => {
      if (!r.ok) throw new ApiError(0, "no-fixture", `No fixture named ${name}.`);
      return r.json() as Promise<Fixture>;
    }));
  let session: Session | null = null;
  let polls = 0;

  const answer = (d: unknown): unknown => {
    if (d && typeof d === "object" && "$status" in (d as object)) {
      const e = d as Err;
      throw new ApiError(e.$status, e.$error?.code ?? `http-${e.$status}`, e.$error?.words ?? "The server couldn't do that.");
    }
    return d;
  };
  const owner = () => {
    if (session && !session.signed_in) throw new ApiError(401, "signed-out", "Sign in first.");
  };

  return {
    door: async () => readDoor(answer((await load()).door)),
    session: async () => session ?? readSession(answer((await load()).session)),
    async signIn(code) {
      const f = await load();
      if (!f.signin || cleanCode(code) !== cleanCode(f.signin.code))
        throw new ApiError(401, "bad-code", "That code isn't right, or it was used already. Run sudo bromigos server board code at the server for a new one.");
      return (session = readSession(f.signin.session));
    },
    async accountStart() {
      const a = (await load()).account;
      if (!a) throw new ApiError(404, "account-off", "Signing in with a Bromigos account isn't set up on this lab. Use a one-time code.");
      polls = 0;
      return readAccountFlow(answer(a.start));
    },
    async accountPoll() {
      const a = (await load()).account;
      if (!a) throw new ApiError(404, "no-flow", "This board isn't waiting for that sign-in any more. Start again.");
      const ending = (window as { __boardAccount?: string }).__boardAccount;
      const list = ending && a.endings?.[ending] ? [a.polls[0], a.endings[ending]] : a.polls;
      const doc = answer(list[Math.min(polls++, list.length - 1)]);
      const got = readAccountPoll(doc);
      if (got.state === "approved") session = got.session;
      return got;
    },
    accountCancel: async () => undefined,
    signOut: async () => (session = SIGNED_OUT),
    async signOutBrowser(id) {
      const s = session ?? readSession(answer((await load()).session));
      return (session = { ...s, browsers: s.browsers.filter((b) => b.id !== id) });
    },
    async board() {
      owner();
      return readBoard(answer((await load()).board));
    },
    async vitals(machine, range) {
      owner();
      const v = (await load()).vitals?.[`${machine}/${range}`];
      if (!v) throw new ApiError(404, "http-404", "The server couldn't do that.");
      return readVitals(v, machine, range);
    },
    activity(on, up) {
      const timers: number[] = [];
      let open = true;
      const say = (event: string, data: unknown) => {
        const ev = readEvent(event, data);
        if (ev && open) on(ev);
      };
      load().then(
        (f) => {
          if (!open) return;
          up(true);
          say("snapshot", { schema: 1, jobs: f.activity });
          for (const s of f.stream ?? []) timers.push(window.setTimeout(() => say(s.event, s.data), s.after_ms));
        },
        () => up(false),
      );
      return {
        close() {
          open = false;
          timers.forEach(clearTimeout);
        },
      };
    },
    jobAct: async (verb, job) => readAction({ ok: true, job: verb === "retry" ? null : job, words: `${verb}: a fixture changes no job.` }),
    async lab() {
      owner();
      return readLabStatus(answer((await load()).lab ?? { following: false, instances: [] }));
    },
    async shift() {
      owner();
      return readShift(answer((await load()).shift ?? { configured: false, following: false, companies: [], errors: {} }));
    },
    async overview() {
      owner();
      // a fixture without one stands for a store older than the Command Center: the rooms are shown
      const fixture = await load();
      return readOverview(answer(fixture.overview ?? { configured: false, available: false, companies: [], errors: {} }), fixture.mailPreview);
    },
    mediaUrl: (n) => `/fixtures/lab/${encodeURIComponent(n)}`,
    act: async (verb, app, more) => readAction({ ok: true, job: null, words: `${verb} ${app}${more?.delete_data ? " and delete its data" : ""}: a fixture starts nothing.` }),
  };
}

// The company room (docs/shift.md, "On the Lab board"): one company's shift as the lab follower last
// read it from the session store. Plain first: who moves next, the proof shelf, who answered what.
// DETAIL (the toggle, deeper on demand) adds each session's attempts, links and places. Schedules with what their last
// run did; account windows with their reset times, or the report's age when it doesn't know: never a
// number made up here. Read-only: a session is steered where it lives. Every card opens the same
// address every bromigOS surface uses for it (#c/<company>/s/<session>). Open requests a ghost asked
// are shown with who asked, the exact operation and its cost, and where to answer them: the board has
// no person, so it never answers. Ghost cards show who is on the shift, by callsign; a ghost that isn't
// on the public roster is a plain mark.
import { useCallback, useEffect, useState } from "react";
import { Icon, State } from "@/components/ui";
import { api } from "@/lib/api/client";
import type { ShiftDoc, ShiftGhost, ShiftLane, ShiftRequest, ShiftRoom, ShiftRow } from "@/lib/api/types";
import { useLab } from "@/lib/lab";
import { routeHash, type Route } from "@/lib/routes";
import { Sheet } from "@/shell/Shell";

const POLL_MS = 30_000;
const SEEN_KEY = "board.shift.seen";
const DEPTH_KEY = "board.shift.depth";
const LANE_HINT: Record<ShiftLane, string> = {
  needs_you: "Needs you: sessions only a person can move on",
  working: "Working: a ghost is on it",
  waiting: "Waiting: queued, scheduled, or waiting on something outside",
  finished: "Finished: done, newest first",
};
const LANE_SHAPE: Record<ShiftLane, "warn" | "busy" | "unknown" | "ok"> = { needs_you: "warn", working: "busy", waiting: "unknown", finished: "ok" };

function useShift(): ShiftDoc | null | "error" {
  const { session } = useLab();
  const signedIn = session.state === "ok" && session.doc.signed_in;
  const [doc, setDoc] = useState<ShiftDoc | null | "error">(null);
  useEffect(() => {
    if (!signedIn) return;
    let over = false;
    const read = () => !document.hidden && api().shift().then((d) => !over && setDoc(d), () => !over && setDoc((d) => d ?? "error"));
    read();
    const t = window.setInterval(read, POLL_MS);
    return () => {
      over = true;
      window.clearInterval(t);
    };
  }, [signedIn]);
  return doc;
}

/** What this browser has read: the last event seen per session. Private to this browser: the other
 *  founder's page keeps its own, and reading never changes the work. */
function useSeen(): [(r: ShiftRow, co: string) => boolean, (r: ShiftRow, co: string) => void] {
  const [seen, setSeen] = useState<Record<string, number>>({});
  useEffect(() => {
    try {
      setSeen(JSON.parse(localStorage.getItem(SEEN_KEY) ?? "{}") as Record<string, number>);
    } catch {
      /* private window: nothing is remembered, and every session reads as new */
    }
  }, []);
  const unread = useCallback((r: ShiftRow, co: string) => r.last_seq > (seen[`${co}/${r.id}`] ?? 0), [seen]);
  const mark = useCallback((r: ShiftRow, co: string) => {
    setSeen((s) => {
      const next = { ...s, [`${co}/${r.id}`]: r.last_seq };
      try {
        localStorage.setItem(SEEN_KEY, JSON.stringify(next));
      } catch {
        /* not remembered */
      }
      return next;
    });
  }, []);
  return [unread, mark];
}

function useDepth(): [boolean, () => void] {
  const [deep, setDeep] = useState(false);
  useEffect(() => {
    try {
      setDeep(localStorage.getItem(DEPTH_KEY) === "1");
    } catch {
      /* the plain view */
    }
  }, []);
  const flip = () =>
    setDeep((d) => {
      try {
        localStorage.setItem(DEPTH_KEY, d ? "0" : "1");
      } catch {
        /* not remembered */
      }
      return !d;
    });
  return [deep, flip];
}

const ago = (iso: string | null): string => {
  if (!iso) return "";
  const s = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 1000));
  return s < 60 ? "now" : s < 3600 ? `${Math.floor(s / 60)}m` : s < 86400 ? `${Math.floor(s / 3600)}h` : `${Math.floor(s / 86400)}d`;
};

function Card({ r, co, deep, isNew }: { r: ShiftRow; co: string; deep: boolean; isNew: boolean }) {
  const link = routeHash(r.route) ?? "#room";
  return (
    <a className={`rm-card rm-${r.lane}`} href={link} title={`${r.short} ${r.title}: ${r.phrase}${r.next ? ` · next: ${r.next}` : ""}${isNew ? " · news you haven't read here" : ""}. Opens the session.`}>
      <span className="rm-top">
        {isNew && <span className="rm-dot" aria-label="unread">•</span>}
        {r.ghost && <span className="rm-ghost">{r.ghost}</span>}
        <span className="rm-short">{r.short}</span>
        <span className="rm-when">{ago(r.updated_at)}</span>
      </span>
      <span className="rm-title">{r.title}</span>
      <span className="rm-phrase">
        {r.phrase}
        {r.next && <span className="muted"> · next: {r.next}</span>}
      </span>
      {r.finding && r.finding.verb !== "Now" && (
        <span className="rm-finding" title="The top finding, from the session's evidence">
          <b>{r.finding.verb}</b>
          {r.finding.who && <span className="muted"> · {r.finding.who}</span>}: {r.finding.text}
        </span>
      )}
      {r.answered && (
        <span className="rm-answered" title="Who answered this session's decision: the same for everyone who looks">
          <Icon id="i-person" size={16} /> answered by {r.answered.who}{r.answered.what ? `: ${r.answered.what}` : ""}
        </span>
      )}
      {deep && <Deep r={r} />}
    </a>
  );
}

function Deep({ r }: { r: ShiftRow }) {
  return (
    <span className="rm-deep" title="Depth: the session's attempts, last event and links, as the store has them">
      {r.last_event && (
        <span className="small">
          last event: {r.last_event.verb}
          {r.last_event.who ? ` · ${r.last_event.who}` : ""}
          {r.last_event.text ? ` · ${r.last_event.text}` : ""}
        </span>
      )}
      {r.attempts.map((a, i) => (
        <span key={i} className="small muted">
          attempt {i + 1}: {a.mode || "run"}
          {a.engine ? ` · ${a.engine}` : ""}
          {a.outcome ? ` · ${a.outcome.replace(/_/g, " ")}` : " · running"}
        </span>
      ))}
      {r.refs.length > 0 && <span className="small muted">{r.refs.map((x) => x.display).join(" · ")}</span>}
    </span>
  );
}

function Lanes({ room, deep, unread }: { room: ShiftRoom; deep: boolean; unread: (r: ShiftRow, co: string) => boolean }) {
  return (
    <div className="rm-lanes">
      {room.lanes
        .filter((l) => l.id !== "finished")
        .map((l) => (
          <section key={l.id} className="rm-lane" aria-label={l.title} title={LANE_HINT[l.id]}>
            <h3 className="rm-lanehead">
              <State shape={LANE_SHAPE[l.id]} word={`${l.title} · ${l.rows.length}`} hint={LANE_HINT[l.id]} />
            </h3>
            {l.rows.length === 0 ? (
              <p className="small muted">{l.id === "needs_you" ? "Nothing needs you." : "None."}</p>
            ) : (
              l.rows.map((r) => <Card key={r.id} r={r} co={room.tenant} deep={deep} isNew={unread(r, room.tenant)} />)
            )}
          </section>
        ))}
    </div>
  );
}

const until = (iso: string | null): string => {
  if (!iso) return "";
  const s = Math.round((Date.parse(iso) - Date.now()) / 1000);
  if (s <= 0) return "expired";
  return s < 3600 ? `in ${Math.max(1, Math.floor(s / 60))}m` : s < 86400 ? `in ${Math.floor(s / 3600)}h` : `in ${Math.floor(s / 86400)}d`;
};

function RequestCard({ q }: { q: ShiftRequest }) {
  const session = q.session_route ? routeHash(q.session_route) : null;
  const left = until(q.expires_at);
  const facts = [q.cost && `cost ${q.cost}`, q.audience && `reaches ${q.audience}`, left && (left === "expired" ? "expired: the work holds" : `expires ${left}`)]
    .filter(Boolean).join(" · ");
  return (
    <li className={`rq-card${q.reserved ? " rq-reserved" : ""}`}>
      <span className="rm-top">
        <span className="rq-word" title={`Category: ${q.word}. A fixed word, never the ghost's own`}>
          <Icon id="i-ask" size={16} />
          {q.word}
        </span>
        {q.reserved && (
          <span className="rq-badge" title="Reserved: only the owner answers this, on their phone or at a terminal. No option approves it">
            <Icon id="i-lock" size={16} />
            reserved
          </span>
        )}
        <span className="rm-short">{q.short}</span>
        {session ? (
          <a className="rm-when" href={session} title={`${q.short} was asked on ${q.short_session || "this session"}: open the session`}>
            {q.asked_by || q.short_session}
          </a>
        ) : (
          <span className="rm-when">{q.asked_by}</span>
        )}
      </span>
      {/* the ghost's words: text, never a heading or a control */}
      <span className="rq-question">{q.question}</span>
      {q.scope && (
        <span className="small" title="The exact operation the answer is about">
          <span className="muted">scope · </span>
          {q.scope}
        </span>
      )}
      {facts && <span className="small muted">{facts}</span>}
      {q.options.length > 0 && <span className="small muted" title="The options the ghost offered">options: {q.options.join(" · ")}</span>}
      <span className="rq-answer" title={`The board has no person, so it never answers. Answer ${q.short} in BRODEC on your phone, or with: bromigos ghosts answer ${q.short} --choice ID`}>
        <Icon id="i-phone" size={16} />
        {q.answer}
        <code className="small">bromigos ghosts answer {q.short}</code>
      </span>
    </li>
  );
}

function Requests({ room }: { room: ShiftRoom }) {
  return (
    <section className="panel rq" title="Open requests: what the ghosts asked a person to decide. Read-only here: answer on your phone or with bromigos ghosts answer">
      <h3>
        <span>
          <Icon id="i-requests" size={16} />
          ASKED · {room.requests.length}
        </span>
      </h3>
      {room.requests.length === 0 ? (
        <p className="small muted">No ghost is waiting on an answer.</p>
      ) : (
        <ul className="rq-list">
          {room.requests.map((q) => (
            <RequestCard key={q.short} q={q} />
          ))}
        </ul>
      )}
    </section>
  );
}

const LANE_WORD: Record<ShiftLane, string> = { needs_you: "needs you", working: "working", waiting: "waiting", finished: "finished" };
const SHIFT_LANE_ORDER: ShiftLane[] = ["needs_you", "working", "waiting", "finished"];

function GhostCard({ g }: { g: ShiftGhost }) {
  const name = g.known ? g.callsign! : g.mark;
  const lanes = SHIFT_LANE_ORDER.filter((l) => g.lanes[l]).map((l) => `${g.lanes[l]} ${LANE_WORD[l]}`).join(" · ");
  return (
    <li className={`gh-card${g.known ? "" : " gh-plain"}`}
      title={g.known ? `${g.callsign}: on ${g.sessions.join(", ")}${g.now ? ` · now: ${g.now}` : ""}` : "A ghost that isn't on the public roster: shown as a plain mark, never by name"}>
      <span className="gh-face" aria-hidden="true">
        {g.known ? <Icon id="i-ghost" size={16} /> : g.mark}
      </span>
      <span className="gh-name">{g.known ? name : "unlisted ghost"}</span>
      <span className="small muted">{g.sessions.join(" · ")}</span>
      {lanes && <span className="small">{lanes}</span>}
      {g.now && <span className="small muted">{g.now}</span>}
    </li>
  );
}

function Ghosts({ room }: { room: ShiftRoom }) {
  if (room.ghosts.length === 0) return null;
  return (
    <section className="panel" title="Who is on the shift: each ghost by callsign, the sessions they're on and what they're doing now">
      <h3>
        <span>
          <Icon id="i-ghost" size={16} />
          ON SHIFT · {room.ghosts.length}
        </span>
      </h3>
      <ul className="gh-list">
        {room.ghosts.map((g, i) => (
          <GhostCard key={g.callsign ?? `plain-${i}`} g={g} />
        ))}
      </ul>
    </section>
  );
}

function Shelf({ room }: { room: ShiftRoom }) {
  return (
    <section className="panel" title="The proof shelf: finished work with the evidence the store recorded for it (a passed review, a merge, a receipt), and its sealed editions. Nothing a worker only claimed">
      <h3>
        <span>PROOF SHELF</span>
      </h3>
      {room.shelf.length === 0 ? (
        <p className="small muted">No finished work with recorded proof yet.</p>
      ) : (
        <ul className="rm-list">
          {room.shelf.map((r) => (
            <li key={r.id}>
              <a href={routeHash(r.route) ?? "#room"} title={`${r.short} ${r.title}: open the session`}>
                <b>{r.title}</b> <span className="muted">{r.short}</span>
              </a>
              <span className="chips">
                {r.proof.map((p, i) =>
                  p.url ? (
                    <a key={i} className="chip" href={p.url} target="_blank" rel="noreferrer noopener" title={`${p.label}${p.who ? ` (${p.who})` : ""}: open its source`}>
                      {p.label}
                    </a>
                  ) : (
                    <span key={i} className="chip" title={`${p.label}${p.who ? ` (${p.who})` : ""}`}>
                      {p.label}
                    </span>
                  ),
                )}
              </span>
              {r.editions.length > 0 && (
                <ul className="rm-editions">
                  {r.editions.map((e, i) => (
                    <li key={i} title="A sealed proof edition: its items go only to the people it was cut for. The board sees what it is, never its items, its audience or a link, and an edition never grants control">
                      <span className="chip ed">EDITION {e.number ?? "?"}</span> {e.items} item{e.items === 1 ? "" : "s"}
                      {e.sealed_at && <span className="muted"> · sealed {ago(e.sealed_at)} ago</span>}
                      {e.expires_at && <span className="muted"> · expires {until(e.expires_at)}</span>}
                      {e.published && <span className="muted"> · a read-only copy is out</span>}
                      {e.note && <span className="small muted"> · {e.note}</span>}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Answered({ room }: { room: ShiftRoom }) {
  return (
    <section className="panel" title="Decisions a person answered, and who: everyone in the company sees the same attribution">
      <h3>
        <span>ANSWERED</span>
      </h3>
      {room.answered.length === 0 ? (
        <p className="small muted">No decision answered yet.</p>
      ) : (
        <ul className="rm-list">
          {room.answered.map((a, i) => (
            <li key={i}>
              <a href={routeHash(a.route) ?? "#room"} title={`${a.short} ${a.title}: open the session`}>
                <b>{a.what || "answered"}</b>
              </a>
              <span className="small muted">
                {" "}
                · {a.who} · {a.short} {a.title}
                {a.at ? ` · ${ago(a.at)} ago` : ""}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Strip({ room }: { room: ShiftRoom }) {
  return (
    <div className="rm-strip">
      <section className="panel" title="Schedules: each one's next run, and what its last run did, from the company's fleet report">
        <h3>
          <span>SCHEDULES</span>
        </h3>
        {room.schedules.length === 0 ? (
          <p className="small muted">No schedules in the company's fleet report.</p>
        ) : (
          room.schedules.map((s) => (
            <p key={s.name} className="rm-line" title={`${s.name} (${s.when}): last ${s.last || "never"}, next ${s.next || "not reported"}`}>
              <b>{s.name}</b>
              <span className="muted"> · {s.when}</span>
              <br />
              <span className="small">
                last: {s.url ? <a href={s.url} target="_blank" rel="noreferrer noopener" title={`What the last run of ${s.name} did: open its run`}>{s.outcome}</a> : s.outcome}
                {s.next ? ` · next ${s.next}` : ""}
              </span>
            </p>
          ))
        )}
      </section>
      <section className="panel" title="Account windows from the company's fleet report: available, resting until its reset, or unknown with how old the report is. Never a made-up percentage">
        <h3>
          <span>ACCOUNTS</span>
          {room.report_age && <span className="tags small muted">report {room.report_age} old</span>}
        </h3>
        {room.accounts.length === 0 ? (
          <p className="small muted">No account windows in the company's fleet report.</p>
        ) : (
          room.accounts.map((a) => (
            <p key={a.label} className={`rm-line rm-acct-${a.state}`} title={`${a.label}: ${a.words}`}>
              <State shape={a.state === "available" ? "ok" : a.state === "resting" ? "warn" : "unknown"} word={`${a.label} · ${a.words}`} />
            </p>
          ))
        )}
      </section>
    </div>
  );
}

function SessionSheet({ room, sid, seq }: { room: ShiftRoom | null; sid: string; seq: string }) {
  const row = room?.lanes.flatMap((l) => l.rows).find((r) => r.id === sid || r.short === sid) ?? null;
  const close = room ? `#c/${room.tenant}` : "#room";
  return (
    <Sheet title={row ? row.title : "A session"} close={close} closeHint="Close: back to the company room">
      {row ? (
        <div className="pg">
          <div className="body stack">
            <p className="small muted">
              {row.short} · {row.ghost || row.kind} · {row.route}
              {seq ? ` · event ${seq}` : ""}
            </p>
            <p className={`rm-phrase rm-${row.lane}`}>
              {row.phrase}
              {row.next ? ` · next: ${row.next}` : ""}
            </p>
            {row.finding && (
              <section className="panel is-warn" title="The top finding, from the session's evidence">
                <h3>
                  <span>{row.finding.verb.toUpperCase()}</span>
                  {row.finding.who && <span className="tags small">{row.finding.who}</span>}
                </h3>
                <p>{row.finding.text}</p>
              </section>
            )}
            {row.answered && (
              <p title="Who answered: the same for everyone who looks">
                Answered by <b>{row.answered.who}</b>
                {row.answered.what ? `: ${row.answered.what}` : ""}
              </p>
            )}
            {row.proof.length > 0 && (
              <p className="chips" title="The evidence the store recorded">
                {row.proof.map((p, i) => (
                  <span key={i} className="chip">
                    {p.label}
                  </span>
                ))}
              </p>
            )}
            <Deep r={row} />
            <p className="chips" title="Where this session lives: steer, stop or read it there">
              {row.places.filter((p) => p.open).map((p) => (
                <a key={p.label} className="chip" href={p.open!} target="_blank" rel="noreferrer noopener" title={`Open it in ${p.label}`}>
                  {p.label} ↗
                </a>
              ))}
            </p>
            <p className="small muted">
              Read-only here. On a desktop: <code>bromigos shift open {row.route}{seq ? `/event/${seq}` : ""}</code>
            </p>
          </div>
        </div>
      ) : (
        <p className="muted" role="status">
          {room ? "This company's shift has no session with that id now." : "The shift hasn't been read yet."}
        </p>
      )}
    </Sheet>
  );
}

export function Room({ route }: { route: Route }) {
  const doc = useShift();
  const [deep, flip] = useDepth();
  const [unread, mark] = useSeen();
  const rooms = doc && doc !== "error" ? doc.companies : [];
  const room = rooms.find((r) => r.tenant === route.id) ?? rooms[0] ?? null;
  const sheetRow = route.sheet === "session" && room ? room.lanes.flatMap((l) => l.rows).find((r) => r.id === route.sheetId || r.short === route.sheetId) : null;
  useEffect(() => {
    if (sheetRow && room) mark(sheetRow, room.tenant);
  }, [sheetRow, room, mark]);
  const under = route.sheet === "session";
  return (
    <>
      <section className={`page room${under ? " sh-under" : ""}`} aria-label="Shift" inert={under || undefined}>
        <section className="panel" title="The company room: what each company's ghosts are doing, read from its session store by the lab's follower (docs/shift.md)">
          <h2 className="ph">
            <span>
              <Icon id="i-ghost" size={16} />
              SHIFT
            </span>
            <span className="tags">
              {rooms.map((r) => (
                <a key={r.tenant} className={`chip${room && r.tenant === room.tenant ? " on" : ""}`} href={`#c/${r.tenant}`} title={`${r.tenant}: ${r.headline}`}>
                  {r.tenant}
                </a>
              ))}
              <button type="button" className={`chip${deep ? " on" : ""}`} onClick={flip} aria-pressed={deep} aria-label="Detail: each session's attempts and links"
                title={deep ? "Detail: on. Each session shows its attempts, last event and links. Click for the plain view" : "Detail: each session's attempts, last event and links. Click to show them"}>
                DETAIL
              </button>
            </span>
          </h2>
          {doc === null && <p className="muted">Reading the company room…</p>}
          {doc === "error" && <p className="muted">The board couldn't read the shift this time. It tries again every 30 seconds.</p>}
          {doc && doc !== "error" && !doc.configured && (
            <p className="muted" title="A [[shift]] table in /etc/bromigos/labjobs.toml names a company's session store (docs/shift.md, “On the Lab board”)">
              No company's session store is set up on this server. Add a <code>[[shift]]</code> table to <code>/etc/bromigos/labjobs.toml</code>.
            </p>
          )}
          {doc && doc !== "error" && Object.entries(doc.errors).map(([k, v]) => (
            <p key={k} className="small warn" role="status">
              {k}: {v}
            </p>
          ))}
          {room && (
            <p className="rm-head" title="Who moves next, counted from the sessions below">
              <b>{room.tenant}</b> · {room.headline}
              <span className="small muted">
                {" "}
                · read {room.read_at ? ago(new Date(room.read_at).toISOString()) : "never"}
                {room.state !== "ok" ? " · the store didn't answer: this is the last it gave" : ""}
                {doc && doc !== "error" && !doc.following ? " · the follower isn't running" : ""}
              </span>
              {room.stopped.length > 0 && (
                <span className="small warn" title="A writer that feeds the store stopped reporting, so some sessions may be old, though the store answered">
                  {" "}
                  · {room.stopped.join("; ")}
                </span>
              )}
            </p>
          )}
        </section>
        {room && (
          <>
            <Requests room={room} />
            <Lanes room={room} deep={deep} unread={unread} />
            <Ghosts room={room} />
            <div className="rm-strip">
              <Shelf room={room} />
              <Answered room={room} />
            </div>
            <Strip room={room} />
          </>
        )}
      </section>
      {under && route.sheetId && <SessionSheet room={room} sid={route.sheetId} seq={route.tab} />}
    </>
  );
}

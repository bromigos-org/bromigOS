// The company room (docs/shift.md, "On the Lab board"): one company's shift as the lab follower last
// read it from the session store, in the Ghost UI (docs/DRIFTGLASS.md, "Shape and type"; the approved
// board design): round ghost faces whose ring says their state, rounded tonal cards, Geist. Plain
// first, in four columns: Needs you (the ghosts' questions first, then the sessions only a person can
// move on), Working, the proof shelf and what a person answered; then Schedules, Accounts and Now.
// DETAIL (the toggle, deeper on demand) adds each session's attempts, links and places. Schedules with what their last
// run did; account windows with their reset times, or the report's age when it doesn't know: never a
// number made up here. A card's choice is sent as the signed-in owner when the board may act
// (lib/act.ts); otherwise it shows the words to tell VECTOR. Every card opens the same
// address every bromigOS surface uses for it (#c/<company>/s/<session>), and every card wears a face,
// its age and its company. Open requests a ghost asked are shown with who asked, the exact operation,
// what holds on the answer, and its options as choices; the other ways to answer (the phone, a
// terminal) are folded behind the card's Details. Ghost cards show who is on the shift, by callsign; a
// ghost that isn't on the public roster is a plain mark, and a person's own session a person.
import { useCallback, useEffect, useState } from "react";
import { CardParts, PurposeLine } from "@/components/AskCard";
import { ActWhy, Choices } from "@/components/Choices";
import { sendChoice } from "@/lib/act";
import { Capped } from "@/components/More";
import { answerChoices } from "@/lib/choices";
import { Icon } from "@/components/ui";
import roster from "@/lib/ghost-roster.gen.json";
import { api } from "@/lib/api/client";
import type { ShiftDoc, ShiftGhost, ShiftLane, ShiftRequest, ShiftRoom, ShiftRow } from "@/lib/api/types";
import { useLab } from "@/lib/lab";
import { routeHash, type Route } from "@/lib/routes";
import { SessionPage } from "./Session";

const POLL_MS = 30_000;
const SEEN_KEY = "board.shift.seen";
const DEPTH_KEY = "board.shift.depth";
const LANE_HINT: Record<ShiftLane, string> = {
  needs_you: "Needs you: sessions only a person can move on",
  working: "Working: a ghost is on it",
  waiting: "Waiting: work queued for a free slot, a reviewer or an account's reset. Scheduled jobs between runs aren't here: they're under Schedules",
  finished: "Finished: done, newest first",
};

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

const FACE_ID: Record<string, { id: string; role: string }> = Object.fromEntries(
  (roster.ghosts as { id: string; callsign: string; role: string }[]).map((g) => [g.callsign, { id: g.id, role: g.role }]),
);
export const roleOf = (callsign: string | null | undefined): string => {
  const r = callsign ? FACE_ID[callsign]?.role ?? "" : "";
  return r === "ci_doctor" ? "CI doctor" : r.replace(/_/g, " ");
};
const LANE_TONE: Record<ShiftLane, string> = { needs_you: "amber", working: "accent", waiting: "idle", finished: "done" };

/** A ghost's round face, its ring and corner dot in its state's tone (GHOST_UI.md, "Ghost avatar"):
 *  the public roster's portrait, or the plain mark for any other ghost, or a person (the person
 *  icon) for no ghost: a person's own session, or who answered. */
export function Face({ ghost, lane, size = 36, who }: { ghost: string | null | undefined; lane: ShiftLane | "idle"; size?: number;
  /** A person with no ghost (who answered): their initials in the badge, their name in its hint. */
  who?: string }) {
  const known = ghost ? FACE_ID[ghost] : undefined;
  const tone = lane === "idle" ? "idle" : LANE_TONE[lane];
  return (
    <span className={`gx-face gx-${tone}`} style={{ width: size, height: size }} aria-hidden="true" title={!ghost && who ? `${who}: who answered` : undefined}>
      {known ? <img src={`/ghosts/${known.id}-128.webp`} alt="" width={size} height={size} />
        : ghost ? <span className="gx-mark">◇</span>
        : who && initials(who) ? <span className="gx-initials">{initials(who)}</span>
        : <span className="gx-mark gx-person"><Icon id="i-person" size={size >= 40 ? 20 : 16} /></span>}
      {size >= 24 && <span className="gx-dot" />}
    </span>
  );
}

/** A person's initials for their badge: the first letters of their first two names ("Ada Example" →
 *  "AE"). The board has no photos of people. */
export const initials = (name: string): string => {
  const words = name.replace(/[^\p{L}\p{N}]+/gu, " ").trim().split(" ").filter(Boolean);
  // a one-word id ("cofounder", a handle) is no name: no initials are made from it, the badge stays a person
  return words.length > 1 ? (words[0][0] + words[1][0]).toUpperCase() : "";
};

/** The repository a session's work is in, from its ticket or pull request ("app#250" → "app"). */
export const repoOf = (r: ShiftRow | undefined): string => {
  const ref = r ? (r.change.issue ?? r.change.pr)?.display ?? "" : "";
  return ref.includes("#") ? ref.split("#")[0] : "";
};

/** The company's chip: its dot and its name, on every card. */
export function CoChip({ co }: { co: string }) {
  return <span className="ov-co" title={`The company ${co}`}><span className="ov-co-dot" aria-hidden="true" />{co}</span>;
}

/** A card's age at its far edge, in mono, with the exact time in its hint. */
function Age({ at, what }: { at: string | null; what: string }) {
  if (!at) return null;
  return <span className="rm-when" title={`${what} ${new Date(at).toLocaleString()}`}>{ago(at)}</span>;
}

/** A ticket's card (the approved direction A): its face, plain title, who · company · repository,
 *  how long, its purpose line (goal and state, when the store words them), one sentence saying where
 *  it stands in everyday words, and, in Needs you, the question with its choices. With the store's
 *  card, Needs you says what it is, why you, what was checked and the ghost's pick, in that order,
 *  then the choices, the pick's marked. The title opens the ticket's page. No reviewer notes, no ids. */
function Card({ r, co, deep, isNew, canAct }: { r: ShiftRow; co: string; deep: boolean; isNew: boolean; canAct: boolean }) {
  const link = routeHash(r.route) ?? "#room";
  const tone = LANE_TONE[r.lane];
  const title = r.plain_title || r.title;
  const line = r.plain || r.phrase;
  // the sentence says more than the purpose's state, or it isn't said twice
  const said = line && !(r.purpose?.by === "model" && r.purpose.state && same(line, r.purpose.state));
  const repo = repoOf(r);
  return (
    <article className={`rm-card gx-card rm-${r.lane}${r.ask ? " gx-decision" : ""}`} aria-label={title}>
      <span className="gx-row">
        <Face ghost={r.ghost} lane={r.lane} />
        <span className="gx-text">
          <a className="rm-title rm-open" href={link} title={`${title}: open its page${isNew ? " (news you haven't read here)" : ""}`}>{title}</a>
          <span className="rm-meta small muted">
            <span title={r.ghost ? `${r.ghost}${roleOf(r.ghost) ? `, ${roleOf(r.ghost)}` : ""}` : "Your own session"}>{r.ghost || "Your session"}</span>
            <CoChip co={co} />
            {repo && <span title="The repository the work is in">{repo}</span>}
          </span>
          {/* the purpose line under the title and its meta (the goal, then the state); a card with its
              own sentence has it lead the sentence instead */}
          {r.purpose && (r.card || !said) && <PurposeLine p={r.purpose} title={title} said={r.card ? r.card.what : ""} />}
        </span>
        <span className="rm-when" title={r.updated_at ? `Last change ${new Date(r.updated_at).toLocaleString()}` : ""}>
          {ago(r.updated_at)}
          {isNew && <span className="rm-dot" role="img" aria-label="unread" />}
        </span>
      </span>
      {r.card ? <CardParts card={r.card} />
        : said && <p className={`rm-phrase gx-tone-${tone}`} title="Where it stands">
          {r.purpose && <PurposeLine p={r.purpose} title={title} said={line} lead />}{line}</p>}
      {r.ask && <Choices ask={r.ask} canAct={canAct} chose={r.choice} pick={r.card?.pick?.choice} question={!r.card}
        onChoose={(c, note) => sendChoice({ company: co, session: r.id }, c, note)} />}
      {r.answered && (
        <span className="rm-answered" title="Who answered this session's decision: the same for everyone who looks">
          <Icon id="i-person" size={16} /> answered by {r.answered.who}{r.answered.what ? `: ${r.answered.what}` : ""}
        </span>
      )}
      {deep && <Deep r={r} />}
    </article>
  );
}

const plainWords = (t: string) => t.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
/** Two sentences that say the same words. */
export const same = (a: string, b: string): boolean => plainWords(a) === plainWords(b);

function Deep({ r }: { r: ShiftRow }) {
  return (
    <span className="rm-deep" title="Depth: the session's id, attempts, last event and links, as the store has them">
      <span className="small muted mono">{r.short}</span>
      {r.finding && (
        <span className="small">
          {r.finding.verb}
          {r.finding.who ? ` · ${r.finding.who}` : ""}: {r.finding.text}
        </span>
      )}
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

const until = (iso: string | null): string => {
  if (!iso) return "";
  const s = Math.round((Date.parse(iso) - Date.now()) / 1000);
  if (s <= 0) return "expired";
  return s < 3600 ? `in ${Math.max(1, Math.floor(s / 60))}m` : s < 86400 ? `in ${Math.floor(s / 3600)}h` : `in ${Math.floor(s / 86400)}d`;
};

/** "DEEPWIRE on GS-231" → "DEEPWIRE": who asked, for the face. */
const askerOf = (q: ShiftRequest): string | null => {
  const who = (q.asked_by || "").split(" on ")[0];
  return FACE_ID[who] ? who : null;
};

/** What holds on a ghost's question, in one line under it: its cost, the work that waits for the
 *  answer, and when it expires (an expired question only ever holds: nothing runs). */
const holding = (q: ShiftRequest, left: string): string =>
  left === "expired" ? `${q.short_session || "The work"} holds: it expired, and nothing runs`
    : `${q.short_session || "The work"} waits on you${left ? ` · expires ${left}` : ""}`;

/** A question's facts, in their own quiet line: what it costs and who it reaches. */
const facts = (q: ShiftRequest): string => [q.cost && `cost ${q.cost}`, q.audience && `reaches ${q.audience}`].filter(Boolean).join(" · ");

/** A ghost's open question, as the design's decision card: who asked, the company and how long ago;
 *  the question as the title, the exact operation, what holds on it in one line, and its options as
 *  choices: until the board may act, a choice shows the words to tell VECTOR. Who it reaches and the
 *  phone and command-line ways to answer are folded behind Details. */
function RequestCard({ q, co, repo, canAct }: { q: ShiftRequest; co: string; repo: string; canAct: boolean }) {
  const session = q.session_route ? routeHash(q.session_route) : null;
  const left = until(q.expires_at);
  const asker = askerOf(q);
  const ask = answerChoices(q.short, q.options);
  return (
    <li className={`rq-card gx-card gx-decision${q.reserved ? " rq-reserved" : ""}`}>
      <span className="gx-row">
        <Face ghost={asker ?? (q.asked_by ? "◇" : null)} lane="needs_you" />
        <span className="gx-text">
          {/* the ghost's words: text, never a heading or a control */}
          <span className="rq-question">{q.question}</span>
          <span className="rm-meta small">
            <span className="rq-word" title={`Category: ${q.word}. A fixed word, never the ghost's own`}>{q.word}</span>
            {session ? (
              <a className="rq-who" href={session} title={`${q.short} was asked on ${q.short_session || "this session"}: open the session`}>
                {q.asked_by || q.short_session}
              </a>
            ) : (
              q.asked_by && <span className="rq-who">{q.asked_by}</span>
            )}
            <CoChip co={co} />
            {repo && <span title="The repository the work it was asked on is in">{repo}</span>}
            {q.reserved && (
              <span className="rq-badge" title="Reserved: only the owner answers this. No option approves it">
                <Icon id="i-lock" size={16} />
                owner only
              </span>
            )}
          </span>
        </span>
        <Age at={q.asked_at} what={`${q.short} was asked`} />
      </span>
      {q.card ? <CardParts card={q.card} what={!same(q.card.what, q.question)} />
        : q.scope && (
          <span className="small gx-why" title="The exact operation the answer is about">
            {q.scope}
          </span>
        )}
      {facts(q) && <span className="small gx-why rq-facts" title="What it costs and who it reaches">{facts(q)}</span>}
      <span className="rq-foot">
        <span className="small rq-hold" title={`What holds on the answer${q.expires_at ? `; it expires ${new Date(q.expires_at).toLocaleString()}, and expiring only ever holds` : ""}`}>
          {holding(q, left)}
        </span>
        <details className="rq-more">
          <summary className="gx-ib" aria-label={`Details: who ${q.short} reaches, and other ways to answer it`}
            title={`Details: who ${q.short} reaches, and other ways to answer it (BRODEC on your phone, or a terminal)`}>
            <Icon id="i-phone" size={16} />
          </summary>
          <span className="rq-fold small">
            {ask && (
              <span className="rq-answer" title={canAct ? `Your pick is sent to the store as your answer to ${q.short}, under your own sign-in` : `Pick an answer: the card gives you the words to send VECTOR. BRODEC on your phone answers ${q.short} too`}>
                <Icon id="i-voice" size={16} />
                {canAct ? "Your pick is sent as your answer" : "Pick one: the card gives you the words for VECTOR"}
              </span>
            )}
            <span className="rq-answer rq-elsewhere" title={`Answer ${q.short} in BRODEC on your phone, or with: bromigos ghosts answer ${q.short} --choice ID`}>
              <Icon id="i-phone" size={16} />
              {ask ? "Or answer in BRODEC on your phone, or at a terminal:" : `${q.answer}:`}
              <code className="small">bromigos ghosts answer {q.short}</code>
            </span>
          </span>
        </details>
      </span>
      {ask ? <Choices ask={ask} canAct={canAct} pick={q.card?.pick?.choice} onChoose={(c, note) => sendChoice({ company: co, request: q.short }, c, note)} />
        : q.options.length > 0 && <span className="small gx-why" title="The options the ghost offered">options: {q.options.join(" · ")}</span>}
    </li>
  );
}

function ColHead({ icon, tone, title, count, hint }: { icon: string; tone: string; title: string; count?: number; hint: string }) {
  return (
    <h3 className={`gx-colhead gx-tone-${tone}`} title={hint}>
      <span className="gx-colicon" aria-hidden="true"><Icon id={icon} size={16} /></span>
      <span className="gx-coltitle">{title}</span>
      {count !== undefined && <span className="gx-count">{count}</span>}
    </h3>
  );
}

// How many cards a column shows before "Show N more", so the room fits one screen
const CAP = { needs: 2, working: 4, shelf: 4, answered: 4, schedules: 4 };

const cards = (rows: ShiftRow[], co: string, deep: boolean, unread: (r: ShiftRow, co: string) => boolean, canAct: boolean) =>
  rows.map((r) => (
    <li key={r.id}>
      <Card r={r} co={co} deep={deep} isNew={unread(r, co)} canAct={canAct} />
    </li>
  ));

/** One Needs you column: the ghosts' open questions first, then the sessions only a person can move on. */
function NeedsYou({ room, deep, unread, canAct }: { room: ShiftRoom; deep: boolean; unread: (r: ShiftRow, co: string) => boolean; canAct: boolean }) {
  const rows = room.lanes.find((l) => l.id === "needs_you")?.rows ?? [];
  const all = room.lanes.flatMap((l) => l.rows);
  const items = [...room.requests.map((q) => <RequestCard key={q.short} q={q} co={room.tenant} canAct={canAct}
    repo={repoOf(all.find((r) => r.short === q.short_session))} />), ...cards(rows, room.tenant, deep, unread, canAct)];
  return (
    <section className="rm-lane gx-col rq" aria-label="Needs you" title={`${LANE_HINT.needs_you}. The owner, signed in with their account, answers from the card; or answer on your phone or with bromigos ghosts answer`}>
      <ColHead icon="i-ask" tone="amber" title="Needs you" count={items.length} hint={LANE_HINT.needs_you} />
      {items.length === 0 ? <p className="small muted gx-empty">Nothing needs you.</p> : <Capped items={items} cap={CAP.needs} what="things that need you" className="rq-list rq-fit" />}
    </section>
  );
}

function Working({ room, deep, unread, canAct }: { room: ShiftRoom; deep: boolean; unread: (r: ShiftRow, co: string) => boolean; canAct: boolean }) {
  const working = room.lanes.find((l) => l.id === "working")?.rows ?? [];
  const waiting = room.lanes.find((l) => l.id === "waiting")?.rows ?? [];
  return (
    <section className="rm-lane gx-col" aria-label="Working" title={LANE_HINT.working}>
      <ColHead icon="i-ghost" tone="accent" title="Working" count={working.length} hint={LANE_HINT.working} />
      {working.length === 0 ? <p className="small muted gx-empty">No ghost is at work.</p> :
        <Capped items={cards(working, room.tenant, deep, unread, canAct)} cap={CAP.working} what="sessions at work" />}
      {/* folded by default: what's waiting, and on what, a click away; never the page's weight */}
      {waiting.length > 0 && (
        <details className="rm-wait">
          <summary title={`${LANE_HINT.waiting}. Click to show or fold them`}>
            <span className="gx-colicon" aria-hidden="true"><Icon id="i-snooze" size={16} /></span>
            <span className="gx-coltitle">Waiting</span>
            <span className="gx-count">{waiting.length}</span>
          </summary>
          <ul className="rm-list gx-scroll">
            {waiting.map((r) => (
              <li key={r.id}>
                <Card r={r} co={room.tenant} deep={deep} isNew={unread(r, room.tenant)} canAct={canAct} />
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

const LANE_WORD: Record<ShiftLane, string> = { needs_you: "needs you", working: "working", waiting: "waiting", finished: "finished" };
const SHIFT_LANE_ORDER: ShiftLane[] = ["needs_you", "working", "waiting", "finished"];

/** The crew: each ghost on the shift by face, callsign, role and state; an unlisted one is a plain mark. */
function Crew({ room }: { room: ShiftRoom }) {
  if (room.ghosts.length === 0) return null;
  return (
    <section className="gx-crew" aria-label="On shift" title="Who is on the shift: each ghost by face, callsign and role, and what they're doing">
      <ul className="gh-list" tabIndex={0} aria-label="The crew" title="The crew: scroll sideways on a narrow screen">
        {room.ghosts.map((g, i) => {
          const lane = SHIFT_LANE_ORDER.find((l) => g.lanes[l]) ?? "waiting";
          const lanes = SHIFT_LANE_ORDER.filter((l) => g.lanes[l]).map((l) => `${g.lanes[l]} ${LANE_WORD[l]}`).join(" · ");
          return (
            <li key={g.callsign ?? `plain-${i}`} className={`gh-card${g.known ? "" : " gh-plain"}`}
              title={g.known ? `${g.callsign}${roleOf(g.callsign) ? `, ${roleOf(g.callsign)}` : ""}: on ${g.sessions.join(", ")}${g.now ? ` · now: ${g.now}` : ""}` : "A ghost that isn't on the public roster: shown as a plain mark, never by name"}>
              <Face ghost={g.known ? g.callsign : "◇"} lane={lane} size={44} />
              <span className="gh-name">{g.known ? g.callsign : "unlisted ghost"}</span>
              {g.known && roleOf(g.callsign) && <span className="gh-role">{roleOf(g.callsign)}</span>}
              <span className={`gh-state gx-tone-${LANE_TONE[lane]}`}>{lanes}</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** Finished: one row each, its face, its title, its company, what changed when the ghost recorded
 *  it, its age, and one mark: the merge (or, without one, the strongest proof). The rest of its proof
 *  and its sealed editions are on its page, one click away; the mark's hint lists them too. */
function Shelf({ room }: { room: ShiftRoom }) {
  return (
    <section className="gx-col" aria-label="Finished" title="Finished: work with the evidence the store recorded for it (a merge, a passed review, a receipt), newest first. Each row opens its page, with all its proof and its sealed editions. Nothing a worker only claimed">
      <ColHead icon="i-shares" tone="done" title="Finished" count={room.shelf.length} hint="Finished work, each with one mark of its proof" />
      {room.shelf.length === 0 ? (
        <p className="small muted gx-empty">No finished work with recorded proof yet.</p>
      ) : (
        <Capped what="finished items" cap={CAP.shelf} items={room.shelf.map((r) => {
          const proof = proofOnce(r.proof);
          const mark = proof[0];
          const label = mark ? (mark.kind === "pr" ? `merged ${mark.label.replace(/^merged\s+/, "").replace(/^[^#]*(?=#)/, "")}` : mark.label) : "";
          const eds = r.editions.length ? ` · ${r.editions.length} sealed edition${r.editions.length === 1 ? "" : "s"}` : "";
          const hint = proof.map((p) => `${p.label}${p.who ? ` (${p.who})` : ""}`).join(" · ") + eds;
          const what = changedLine(r, mark?.kind === "pr" ? label.replace(/^merged\s+/, "") : "");
          const repo = repoOf(r);
          const title = r.plain_title || r.title;
          return (
            <li key={r.id} className="gx-card rm-done">
              <span className="gx-row">
                <Face ghost={r.ghost} lane="finished" size={28} />
                <span className="gx-text">
                  <a className="rm-title rm-open" href={routeHash(r.route) ?? "#room"} title={`${title}: open its page, with all its proof${eds ? " and its sealed editions" : ""}`}>{title}</a>
                  <span className="rm-meta small">
                    <CoChip co={room.tenant} />
                    {repo && <span title="The repository the work is in">{repo}</span>}
                  </span>
                  <span className="rm-what" title={`What changed: ${what}`}>{clauseCut(what, 72)}</span>
                </span>
                <span className="rm-end">
                  {mark && (mark.url ? (
                    <a className="chip gx-ok rm-mark" href={mark.url} target="_blank" rel="noreferrer noopener" title={`${hint}: open its source`}>✓ {label}</a>
                  ) : (
                    <span className="chip gx-ok rm-mark" title={hint}>✓ {label}</span>
                  ))}
                  <Age at={r.updated_at} what="Finished" />
                </span>
              </span>
            </li>
          );
        })} />
      )}
    </section>
  );
}

/** A finished row's line of what changed (two lines at most on the card), never empty: what the ghost decided, else the
 *  ticket's own "what this is", else what done means, else, for a merge, "Merged as #205: <title>". */
export const changedLine = (r: ShiftRow, merged: string): string =>
  r.change.decisions[0]?.what || r.change.what || r.what || r.change.done_means
    || (merged ? `Merged as ${merged}: ${r.plain_title || r.title}` : r.plain || r.plain_title || r.title);

/** Text at most `n` characters, cut at a word's end with "…", never mid-word. */
export const wordCut = (t: string, n: number): string => {
  if (t.length <= n) return t;
  const cut = t.slice(0, n + 1);
  const end = cut.lastIndexOf(" ");
  return `${(end > n / 2 ? cut.slice(0, end) : t.slice(0, n)).replace(/[\s,;:.]+$/, "")}…`;
};

/** Text at most `n` characters that still makes sense on its own: a sentence that doesn't fit is cut
 *  at its last clause mark inside the limit (, ; : —) and ends there with a full stop; with no
 *  clause to end on, at a word's end with "…". */
export const clauseCut = (t: string, n: number): string => {
  if (t.length <= n) return t;
  const cut = t.slice(0, n);
  const at = Math.max(...[", ", "; ", ": ", " — "].map((m) => cut.lastIndexOf(m)));
  return at > n / 3 ? `${cut.slice(0, at).replace(/[\s,;:.—]+$/, "")}.` : wordCut(t, n);
};

/** Each piece of proof once, the merge first: three reviews that passed are one mark, not three. */
export const proofOnce = (proof: ShiftRow["proof"]): ShiftRow["proof"] => {
  const seen = new Set<string>();
  const once = proof.filter((p) => !seen.has(p.label) && seen.add(p.label));
  return [...once.filter((p) => p.kind === "pr"), ...once.filter((p) => p.kind !== "pr")];
};

/** What a person answered: their face (a person), what they chose, on which ticket, the company and when. */
function Answered({ room }: { room: ShiftRoom }) {
  return (
    <section className="gx-col" aria-label="Answered" title="Decisions a person answered, and who: everyone in the company sees the same attribution">
      <ColHead icon="i-person" tone="idle" title="Answered" count={room.answered.length} hint="Decisions a person answered, and who" />
      {room.answered.length === 0 ? (
        <p className="small muted gx-empty">No decision answered yet.</p>
      ) : (
        <Capped what="answered decisions" cap={CAP.answered} items={room.answered.map((a, i) => (
            <li key={i} className="gx-card rm-ans">
              <span className="gx-row">
                <Face ghost={null} lane="idle" size={28} who={a.who} />
                <span className="gx-text">
                  <a className="rm-title rm-open" href={routeHash(a.route) ?? "#room"} title={`${a.title}: open the session`}>{a.what || "answered"}</a>
                  <span className="rm-meta small">
                    <span title="Who answered: the same for everyone who looks">{a.who}</span>
                    <CoChip co={room.tenant} />
                    <span className="rm-what" title="The ticket it answered">{a.title}</span>
                  </span>
                </span>
                <Age at={a.at} what="Answered" />
              </span>
            </li>
          ))} />
      )}
    </section>
  );
}

function Strip({ room }: { room: ShiftRoom }) {
  const c = room.counts;
  return (
    <div className="rm-strip">
      <section className="gx-card gx-panel" title="Schedules: each one's next run, and what its last run did, from the company's fleet report">
        <ColHead icon="i-snooze" tone="idle" title="Schedules" hint="From the company's fleet report" />
        {room.set_aside.schedules > 0 && (
          <p className="small rm-aside" title="Scheduled jobs aren't work waiting on anyone: each is idle until its next run. Their times and last runs are here, and on the Command Center's Coming up">
            {room.set_aside.schedules} scheduled job{room.set_aside.schedules === 1 ? " is" : "s are"} idle until {room.set_aside.schedules === 1 ? "its" : "their"} next run.
          </p>
        )}
        {room.schedules.length === 0 ? (
          <p className="small muted">No schedules in the company's fleet report.</p>
        ) : (
          <Capped className="rm-plain" cap={CAP.schedules} what="schedules" items={room.schedules.map((s) => (
            <li key={s.name} className="rm-line gx-line" title={`${s.name} (${s.when}): last ${s.last || "never"}, next ${s.next || "not reported"}`}>
              <span><b>{s.name}</b><span className="muted"> · {s.when}</span></span>
              <span className="small">
                last: {s.url ? <a href={s.url} target="_blank" rel="noreferrer noopener" title={`What the last run of ${s.name} did: open its run`}>{s.outcome}</a> : s.outcome}
                {s.next ? ` · next ${s.next}` : ""}
              </span>
            </li>
          ))} />
        )}
      </section>
      <section className="gx-card gx-panel" title="Account windows from the company's fleet report: available, resting until its reset, or unknown with how old the report is. Never a made-up percentage">
        <ColHead icon="i-user" tone="idle" title="Accounts" hint="Account windows from the company's fleet report" />
        {room.report_age && <span className="gx-age mono small">report {room.report_age} old</span>}
        {room.accounts.length === 0 ? (
          <p className="small muted">No account windows in the company's fleet report.</p>
        ) : (
          room.accounts.map((a) => (
            <p key={a.label} className={`rm-line gx-line rm-acct-${a.state}`} title={`${a.label}: ${a.words}`}>
              <span><span className={`gx-pip gx-${a.state === "available" ? "accent" : a.state === "resting" ? "amber" : "idle"}`} aria-hidden="true" />{a.label}</span>
              <span className="small">{a.words}</span>
            </p>
          ))
        )}
      </section>
      <section className="gx-card gx-panel" title="Now: the company's sessions by who moves next, as the store last said">
        <ColHead icon="i-gauge" tone="idle" title="Now" hint="The sessions by who moves next" />
        <p className="rm-line gx-line"><span>needs you {c.needs_you ?? 0} · working {c.working ?? 0}</span><span className="small">waiting {c.waiting ?? 0}</span></p>
        <p className="rm-line gx-line"><span>finished</span><span className="small mono">{c.finished ?? 0}</span></p>
      </section>
    </div>
  );
}

/** A ticket's address with no ticket behind it now (closed long ago, another company's, or not read yet). */
function NoTicket({ room, read }: { room: ShiftRoom | null; read: boolean }) {
  return (
    <section className="page room gx tp" aria-label="A ticket">
      <nav className="tp-crumbs">
        <a href={room ? `#c/${room.tenant}` : "#room"} title="Back to the room (Esc)">← {room ? `${room.tenant} · the room` : "The room"}</a>
      </nav>
      <p className="muted" role="status">{read ? "This company's shift has no ticket with that id now." : "Reading the ticket…"}</p>
    </section>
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
  // a choice is sent from here for an owner signed in with their account, to a company the board may send to
  const canAct = doc && doc !== "error" && room ? doc.can_act && doc.act_companies.includes(room.tenant) : false;
  const why = doc && doc !== "error" ? doc.act_why : "";
  // the ticket's page replaces the room: Esc goes back to it
  useEffect(() => {
    if (!under) return;
    const back = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !(e.target instanceof HTMLInputElement)) location.hash = room ? `#c/${room.tenant}` : "#room";
    };
    window.addEventListener("keydown", back);
    return () => window.removeEventListener("keydown", back);
  }, [under, room]);
  if (under) return sheetRow && room ? <ActWhy.Provider value={why}><SessionPage room={room} row={sheetRow} canAct={canAct} seq={route.tab} /></ActWhy.Provider>
    : <NoTicket room={room} read={doc !== null} />;
  return (
    <ActWhy.Provider value={why}>
      <section className="page room gx" aria-label="Shift">
        <header className="gx-head" title="The company room: what each company's ghosts are doing, read from its session store by the lab's follower (docs/shift.md)">
          <h2 className="gx-title">{room ? `${room.tenant} · the room` : "The room"}</h2>
          <span className="gx-pills">
            {route.id && (
              <a className="chip" href="#room" title="All companies: the Command Center, the week's jobs and the crew, every company at once">
                All companies
              </a>
            )}
            {rooms.map((r) => (
              <a key={r.tenant} className={`chip${room && r.tenant === room.tenant ? " on" : ""}`} href={`#c/${r.tenant}`} title={`${r.tenant}: ${r.headline}`}>
                {r.tenant}
                {(r.counts.needs_you ?? 0) + r.requests.length > 0 && <span className="gx-bubble">{(r.counts.needs_you ?? 0) + r.requests.length}</span>}
              </a>
            ))}
          </span>
          {room && (
            <p className="rm-head gx-sub" title="Who moves next, counted from the sessions below">
              {room.headline}
              <span className="muted">
                {" "}
                · read {room.read_at ? ago(new Date(room.read_at).toISOString()) : "never"}
                {room.state !== "ok" ? " · the store didn't answer: this is the last it gave" : ""}
                {doc && doc !== "error" && !doc.following ? " · the follower isn't running" : ""}
              </span>
              {room.stopped.length > 0 && (
                <span className="warn" title="A writer that feeds the store stopped reporting, so some sessions may be old, though the store answered">
                  {" "}
                  · {room.stopped.join("; ")}
                </span>
              )}
            </p>
          )}
          <button type="button" className={`gx-ib gx-detail${deep ? " on" : ""}`} onClick={flip} aria-pressed={deep} aria-label="Detail: each session's attempts and links"
            title={deep ? "Details: on. Each session shows its id, attempts, last event and links. Click for the plain view" : "Details: each session's id, attempts, last event and links. Click to show them"}>
            <Icon id="i-layers" size={16} />
          </button>
        </header>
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
          <>
            <Crew room={room} />
            <div className="rm-lanes gx-cols">
              <NeedsYou room={room} deep={deep} unread={unread} canAct={canAct} />
              <Working room={room} deep={deep} unread={unread} canAct={canAct} />
              <Shelf room={room} />
              <Answered room={room} />
            </div>
            <Strip room={room} />
          </>
        )}
      </section>
    </ActWhy.Provider>
  );
}

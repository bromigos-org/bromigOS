// Every company at once, for the big screen (docs/shift.md, "The Command Center on the Lab board"):
// the Shift place opens here, on All companies, never on one company. Three views of one answer of
// the lab follower (GET /api/overview, read from each session store's service port):
//   #room           the Command Center: Needs you, Going on now, Coming up, Done; the crew by face
//   #room/calendar  the week: every company's scheduled jobs, the runs that happened and deadlines
//   #room/crew      each company's ghosts: role, owned jobs, this week's work, success rate, cost tier
//   #room/connections  what each company has connected for its agents, and how each stands
//   #room/mail         every company's mailboxes: the inbox, the action history and the decision log (views/Mail.tsx)
// Each item wears its company's chip (the store's `color`, an index into --co-0..7). The company
// chips narrow the view and never gate it. Like the room's, a card's choice is sent as the owner
// when the board may act (lib/act.ts), and otherwise gives the words to tell VECTOR. A store older than
// these routes (`available` false) leaves the Shift place on each company's room (views/Room.tsx).
import { useEffect, useMemo, useState } from "react";
import { Command as Cmd, PillLink } from "@/components/ghost";
import { CardParts, PurposeLine } from "@/components/AskCard";
import { ActWhy, Choices } from "@/components/Choices";
import { sendChoice } from "@/lib/act";
import { Capped } from "@/components/More";
import { needChoices } from "@/lib/choices";
import { SNOOZE_KEY, alive, choices as snoozeChoices, clamp, endWord, limitOf, needKey } from "@/lib/snooze";
import { Icon } from "@/components/ui";
import { CAST_GHOSTS, castGhost, ghostName, monogram } from "@/lib/ghosts";
import { api } from "@/lib/api/client";
import type { OverviewDoc, OvCalItem, OvCompany, OvCrew, OvDone, OvNeed, OvNow, OvProject, OvSchedule } from "@/lib/api/types";
import { useLab } from "@/lib/lab";
import { ago as agoMs, when } from "@/lib/time";
import { routeHash, type Route } from "@/lib/routes";
import { Room, same, wordCut } from "./Room";
import { Connections } from "./Connections";
import { Mail } from "./Mail";
import { Station } from "@/components/Station";
import { Flow } from "@/components/Flow";

const POLL_MS = 30_000;
const FILTER_KEY = "board.overview.companies";
const MIN = 60_000, HOUR = 60 * MIN, DAY = 24 * HOUR;

const roleWords = (r: string) => CAST_GHOSTS.find((g) => g.role === r || g.id === r)?.job ?? r.replace(/_/g, " ");
/** A ghost's shown name ("Builder · Max"), an old lore callsign's new ghost included, or null for no ghost. */
const callsign = (id: string | null) => (id ? castGhost(id)?.callsign ?? null : null);

export function useOverview(): OverviewDoc | null | "error" {
  const { session } = useLab();
  const signedIn = session.state === "ok" && session.doc.signed_in;
  const [doc, setDoc] = useState<OverviewDoc | null | "error">(null);
  useEffect(() => {
    if (!signedIn) return;
    let over = false;
    const read = () => !document.hidden && api().overview().then((d) => !over && setDoc(d), () => !over && setDoc((d) => d ?? "error"));
    read();
    const t = window.setInterval(read, POLL_MS);
    return () => {
      over = true;
      window.clearInterval(t);
    };
  }, [signedIn]);
  return doc;
}

/** Which companies this browser narrowed the view to: none means all. Private to this browser. */
function useFilter(): [Set<string>, (slug: string | null) => void] {
  const [on, setOn] = useState<Set<string>>(new Set());
  useEffect(() => {
    try {
      setOn(new Set(JSON.parse(localStorage.getItem(FILTER_KEY) ?? "[]") as string[]));
    } catch {
      /* every company */
    }
  }, []);
  const flip = (slug: string | null) =>
    setOn((s) => {
      const next = new Set(slug === null ? [] : s);
      if (slug !== null) (next.has(slug) ? next.delete(slug) : next.add(slug));
      try {
        localStorage.setItem(FILTER_KEY, JSON.stringify([...next]));
      } catch {
        /* not remembered */
      }
      return next;
    });
  return [on, flip];
}

interface Snoozes {
  /** Each snoozed item's key (lib/snooze.ts needKey) and when it comes back, in ms. */
  until: Record<string, number>;
  /** The browser's own clock, read every 15 seconds and at each wake, so a snooze ends by itself. */
  clock: number;
  set: (key: string, until: number) => void;
  wake: (key: string) => void;
}

/** Needs you items set aside until later. Private to this browser, like the company chips. */
function useSnoozes(): Snoozes {
  const [until, setUntil] = useState<Record<string, number>>({});
  const [clock, setClock] = useState(() => Date.now());
  useEffect(() => {
    try {
      setUntil(alive(JSON.parse(localStorage.getItem(SNOOZE_KEY) ?? "{}"), Date.now()));
    } catch {
      /* nothing snoozed */
    }
    const t = window.setInterval(() => setClock(Date.now()), 15_000);
    return () => window.clearInterval(t);
  }, []);
  // the next one to wake is woken on time, not at the next 15-second read
  const next = Math.min(...Object.values(until).filter((t) => t > clock));
  useEffect(() => {
    if (!Number.isFinite(next)) return;
    const t = window.setTimeout(() => setClock(Date.now()), Math.min(next - Date.now() + 50, 2 ** 31 - 1));
    return () => window.clearTimeout(t);
  }, [next]);
  const keep = (f: (m: Record<string, number>) => Record<string, number>) =>
    setUntil((m) => {
      const n = alive(f({ ...m }), Date.now());
      try {
        localStorage.setItem(SNOOZE_KEY, JSON.stringify(n));
      } catch {
        /* not remembered past this page */
      }
      setClock(Date.now());
      return n;
    });
  return {
    until, clock,
    set: (key, t) => keep((m) => ({ ...m, [key]: t })),
    wake: (key) => keep((m) => {
      delete m[key];
      return m;
    }),
  };
}

// ---------------------------------------------------------------- time, as of the follower's read

/** Relative words against `now`: "now", "4m", "2h", "3d" ago; "in 23h" ahead. */
const ago = (iso: string | null, now: number): string => {
  if (!iso) return "";
  const s = Math.max(0, Math.round((now - Date.parse(iso)) / 1000));
  return s < 60 ? "now" : s < 3600 ? `${Math.floor(s / 60)}m` : s < 86400 ? `${Math.floor(s / 3600)}h` : `${Math.floor(s / 86400)}d`;
};
const ahead = (iso: string | null, now: number): string => {
  if (!iso) return "";
  const s = Math.round((Date.parse(iso) - now) / 1000);
  if (s <= 0) return "now";
  return s < 3600 ? `in ${Math.max(1, Math.floor(s / 60))}m` : s < 86400 ? `in ${Math.floor(s / 3600)}h` : `in ${Math.floor(s / 86400)}d`;
};
const clock = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
const dayStart = (t: number) => {
  const d = new Date(t);
  d.setHours(0, 0, 0, 0);
  return d.getTime();
};
/** Monday 00:00 of the week `t` is in, local time. */
const weekStart = (t: number) => {
  const d = new Date(dayStart(t));
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return d.getTime();
};
const addDays = (t: number, n: number) => {
  const d = new Date(t);
  d.setDate(d.getDate() + n);
  return d.getTime();
};
const dayName = (t: number, long = false) =>
  long ? new Date(t).toLocaleDateString([], { weekday: "long", month: "short", day: "numeric" })
    : `${new Date(t).toLocaleDateString([], { weekday: "short" })} ${new Date(t).getDate()}`;

// ---------------------------------------------------------------- the small parts

function Face({ ghost, tone = "idle", size = 32 }: { ghost: string | null; tone?: string; size?: number }) {
  const known = castGhost(ghost);
  return (
    <span className={`gx-face gx-${tone}`} style={{ width: size, height: size }} aria-hidden="true">
      {known?.portrait ? <img src={`/ghosts/${known.id}-128.webp`} alt="" width={size} height={size} />
        : known ? <span className="gx-job" data-icon={known.icon}>{monogram(known)}</span>
        : ghost ? <span className="gx-mark">◇</span> : <span className="gx-mark gx-person"><Icon id="i-person" size={16} /></span>}
      {size >= 24 && <span className="gx-dot" />}
    </span>
  );
}

function Co({ c }: { c: OvCompany | undefined }) {
  if (!c) return null;
  return (
    <span className="ov-co" style={{ ["--co" as string]: `var(--co-${c.color})` }} title={`${c.name}: this item is the company ${c.name}'s`}>
      <span className="ov-co-dot" aria-hidden="true" />
      {c.name}
    </span>
  );
}

const NEED_WORD: Record<OvNeed["kind"], string> = {
  request: "Decision", schedule_draft: "New job", stuck: "Stuck", proposal: "Proposal", failed_run: "Failed run", feedback_change: "Change from your feedback",
  tracker_due: "Your ticket is due", intake: "Proposal in intake",
};
const TIER_WORD: Record<string, string> = { local: "local model", frontier: "frontier model", subscription: "plan tokens" };
const TIER_HINT: Record<string, string> = {
  local: "Local: a lab model, free to run",
  frontier: "Frontier: a frontier model through the gateway, metered",
  subscription: "Plan tokens: Claude on the company's own accounts",
};
const reads = (tools: string[]) =>
  tools.map((t) => ({ "github-read": "GitHub", web: "the web", "lab-read": "the lab's numbers", "tracker-read": "the tracker" })[t] ?? t).join(", ") || "nothing";
const writes = (mayFile: number | null, autoStart: boolean) =>
  !mayFile ? "digest only" : `up to ${mayFile} ticket${mayFile === 1 ? "" : "s"}${autoStart ? ", starts ghosts" : ""}`;

function ColHead({ icon, tone, title, count, hint }: { icon: string; tone: string; title: string; count?: number; hint: string }) {
  return (
    <h3 className={`gx-colhead gx-tone-${tone}`} title={hint}>
      <span className="gx-colicon" aria-hidden="true"><Icon id={icon} size={16} /></span>
      <span className="gx-coltitle">{title}</span>
      {count !== undefined && <span className="gx-count">{count}</span>}
    </h3>
  );
}

// ---------------------------------------------------------------- the Command Center's columns

/** What waits on a ghost's question, in one quiet line: the exact operation (or why it was asked),
 *  and the session that holds until it's answered. */
const waitsOn = (q: OvNeed["request"] & object, now: number): string => {
  const what = wordCut((q.scope || q.short_session || "The work").replace(/\.$/, ""), 40);
  const left = q.expires_at ? ahead(q.expires_at, now) : "";
  return `${what} waits on you${left ? ` · expires ${left}` : ""}`;
};

/** "HH:MM" today, else "Tue 25 09:00", in this browser's time zone. */
const backAt = (t: number, now: number) =>
  `${dayStart(t) === dayStart(now) ? "" : `${dayName(t)} `}${new Date(t).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false })}`;
/** A datetime-local input's value: "2026-12-24T18:30", local time. */
const localInput = (t: number) => {
  const d = new Date(t - new Date(t).getTimezoneOffset() * MIN);
  return d.toISOString().slice(0, 16);
};

/** The clock icon on a Needs you card: set it aside until a chosen time, never past its expiry. */
function SnoozeMenu({ n, title, wall, onSnooze }: { n: OvNeed; title: string; wall: number; onSnooze: (until: number) => void }) {
  const [at, setAt] = useState("");
  const offer = snoozeChoices(n, wall);
  if (!offer.length) return null;
  const limit = limitOf(n, wall);
  const cap = limit === null ? "" : ` It comes back when ${endWord(n, wall)} (${backAt(limit, wall)}) at the latest.`;
  const pick = (t: number, e: { currentTarget: HTMLElement }) => {
    const until = clamp(n, t, Date.now());
    if (until === null) return;
    (e.currentTarget.closest("details") as HTMLDetailsElement | null)?.removeAttribute("open");
    onSnooze(until);
  };
  return (
    <details className="ov-snooze">
      <summary className="gx-ib" aria-label={`Snooze: set "${title}" aside until later`}
        title={`Snooze: set this aside until a time you pick; it comes back by itself, and the column counts it meanwhile.${cap}`}>
        <Icon id="i-snooze" size={16} />
      </summary>
      <span className="ov-snooze-menu" role="group" aria-label={`Snooze "${title}" until`}>
        {offer.map((c) => (
          <button key={c.label} type="button" className="chip ov-snooze-pick" title={c.hint} onClick={(e) => pick(c.until, e)}>{c.label}</button>
        ))}
        <span className="ov-snooze-at">
          <input type="datetime-local" value={at} onChange={(e) => setAt(e.target.value)} min={localInput(wall)} max={limit === null ? undefined : localInput(limit)}
            aria-label={`Snooze "${title}" until a date and time`} title={`A date and time of your own${cap}`} />
          <button type="button" className="chip ov-snooze-pick" disabled={!at} onClick={(e) => pick(Date.parse(at), e)}
            title={at ? `Snooze until the time you picked${limit !== null ? `, or until ${endWord(n, wall)} if that comes first` : ""}` : "Pick a date and time first"}>Snooze</button>
        </span>
      </span>
    </details>
  );
}

/** A snoozed item, folded under the Needs you column: what it is, when it comes back, and Wake. */
function SnoozedLine({ n, co, until, wall, onWake }: { n: OvNeed; co: OvCompany | undefined; until: number; wall: number; onWake: () => void }) {
  const title = n.title || `${NEED_WORD[n.kind]}${n.ref || n.short_id ? ` ${n.ref || n.short_id}` : ""}`;
  const limit = limitOf(n, wall);
  const atEnd = limit !== null && until >= limit;
  return (
    <li className="gx-card ov-asleep" title={`${co?.name ?? n.company} · ${NEED_WORD[n.kind]}: ${title}. Snoozed in this browser; it comes back by itself`}>
      <span className="gx-row gx-top">
        <span className="rq-word">{NEED_WORD[n.kind]}</span>
        <Co c={co} />
        <span className="rm-when ov-back" title={`Comes back ${new Date(until).toLocaleString()}${atEnd ? `, when ${endWord(n, wall)}` : ""}`}>
          {atEnd ? `until ${endWord(n, wall)} · ${backAt(until, wall)}` : `back ${backAt(until, wall)}`}
        </span>
        <button type="button" className="gx-ib ov-wake" onClick={onWake} aria-label={`Wake: put "${title}" back in Needs you now`} title="Wake: put it back in Needs you now">
          <Icon id="i-undo" size={16} />
        </button>
      </span>
      <span className="small ov-asleep-title">{title}</span>
    </li>
  );
}

function NeedCard({ n, co, now, canAct, wall, onSnooze }: { n: OvNeed; co: OvCompany | undefined; now: number; canAct: boolean; wall: number; onSnooze: (until: number) => void }) {
  const link = n.open ? routeHash(n.open) : null;
  const due = n.due_at ? ahead(n.due_at, now) : "";
  const q = n.request;
  const d = n.schedule;
  const decision = n.kind === "request" || n.kind === "schedule_draft" || n.kind === "feedback_change" || needChoices(n) !== null;
  // never "(untitled)": a need with no title is named by what it is
  const title = n.title || `${NEED_WORD[n.kind]}${n.ref || n.short_id ? ` ${n.ref || n.short_id}` : ""}`;
  const where = q ? `Answer ${q.short_id} in BRODEC on your phone, or with: bromigos ghosts answer ${q.short_id} --choice ID` : "";
  return (
    <li className={`gx-card ov-need ov-u${n.urgency}${decision ? " gx-decision" : ""}${q?.reserved ? " rq-reserved" : ""}`}
      title={`${co?.name ?? n.company} · ${NEED_WORD[n.kind]}: ${title}${n.why ? `. ${n.why}` : ""}`}>
      <span className="gx-row gx-top">
        <Face ghost={n.ghost} tone={decision ? "amber" : n.kind === "stuck" || n.kind === "failed_run" ? "amber" : "idle"} size={28} />
        <span className="rq-word">{NEED_WORD[n.kind]}</span>
        <Co c={co} />
        {q?.reserved && (
          <span className="rq-badge" title="Reserved: only the owner answers this, on their phone or at a terminal. No option approves it">
            <Icon id="i-lock" size={16} />
            owner only
          </span>
        )}
        {(due || n.at) && (
          <span className="rm-when" title={due ? `Due ${new Date(n.due_at!).toLocaleString()}` : `Since ${new Date(n.at!).toLocaleString()}`}>
            {due ? (due === "now" ? "due now" : `due ${due}`) : ago(n.at, now)}
          </span>
        )}
        <SnoozeMenu n={n} title={title} wall={wall} onSnooze={onSnooze} />
      </span>
      {link ? (
        <a className="rq-question ov-link" href={link} title={`${title}: open it in its company's room`}>{title}</a>
      ) : (
        <span className="rq-question">{title}</span>
      )}
      {n.purpose && <PurposeLine p={n.purpose} title={title} said={n.card?.what || n.plain || n.why} />}
      {q && <span className="small gx-why ov-waits" title={`What waits on your answer to ${q.short_id}${n.why ? `. ${n.why}` : ""}`}>{waitsOn(q, now)}</span>}
      {/* the store's card (agents #280): what it is, why you, what was checked, the pick; else the board's own line */}
      {n.card ? <CardParts card={n.card} what={!same(n.card.what, title) && !(q && same(n.card.what, q.scope))} />
        : !q && (n.plain || n.why) && <span className="small gx-why">{n.plain || n.why}</span>}
      {d && (
        <span className="ov-draft" title="The job VECTOR drafted: when it runs, what it reads, what it may write and which model, before anyone says yes">
          <span><b>{d.title || "A new job"}</b> · {d.when}{d.next_run ? ` · first run ${dayName(Date.parse(d.next_run))} ${clock(d.next_run)}` : ""}</span>
          <span className="small">reads {reads(d.tools)} · {writes(d.may_file, d.auto_start)}{d.model_tier ? ` · ${TIER_WORD[d.model_tier]}` : ""}</span>
          {d.pr_url && <a className="small" href={d.pr_url} target="_blank" rel="noreferrer noopener" title="The pull request with the job's file: open it on GitHub">the pull request ↗</a>}
        </span>
      )}
      {needChoices(n) && <Choices ask={needChoices(n)!} canAct={canAct} pick={n.card?.pick?.choice} question={!n.card}
        onChoose={(c, note) => sendChoice(q ? { company: n.company, request: q.short_id } : { company: n.company, need: { kind: n.kind, ref: n.ref || n.short_id } }, c, note)} />}
      {q && q.options.length > 0 && !needChoices(n) && <span className="small muted" title="The options offered">options: {q.options.join(" · ")}</span>}
      {/* the phone and command-line ways to answer: folded, so they never compete with the choices */}
      {q && (
        <details className="rq-more">
          <summary className="gx-ib" aria-label={`Details: other ways to answer ${q.short_id}`} title={`Details: other ways to answer ${q.short_id} (BRODEC on your phone, or a terminal)`}>
            <Icon id="i-phone" size={16} />
          </summary>
          <span className="rq-fold small">
            {needChoices(n) && (
              <span className="rq-answer" title={canAct ? `Your pick is sent to the store as your answer to ${q.short_id}, under your own sign-in` : `Pick an answer: the card gives you the words to send VECTOR. BRODEC on your phone answers ${q.short_id} too`}>
                <Icon id="i-voice" size={16} />
                {canAct ? "Your pick is sent as your answer" : "Pick one: the card gives you the words for VECTOR"}
              </span>
            )}
            <span className="rq-answer" title={`Or: ${where}`}>
              <Icon id="i-phone" size={16} />
              Answer on phone or CLI
            </span>
            <Cmd text={`bromigos ghosts answer ${q.short_id}`} what={`the command that answers ${q.short_id}`}
              hint={`Answer ${q.short_id} at a terminal with this, adding --choice ID; or in BRODEC on your phone`} />
          </span>
        </details>
      )}
    </li>
  );
}

function NowLine({ n, co, now }: { n: OvNow; co: OvCompany | undefined; now: number }) {
  const link = n.open ? routeHash(n.open) : null;
  const who = callsign(n.ghost) ?? ghostName(null, "fleet_task");
  const body = (
    <span className="gx-row">
      <Face ghost={n.ghost} tone="accent" size={32} />
      <span className="gx-text">
        <span className="rm-title">{n.title}</span>
        <span className="rm-phrase gx-tone-accent">
          {n.phrase || n.lane}
          {n.attempt?.mode && n.attempt.mode !== "new" ? <span className="muted"> · {n.attempt.mode}{n.attempt.number ? ` ${n.attempt.number}` : ""}</span> : null}
        </span>
        <Co c={co} />
      </span>
      <span className="rm-when" title={n.since ? `For ${ago(n.since, now)}, since ${new Date(n.since).toLocaleTimeString()}` : ""}>{ago(n.since, now)}</span>
    </span>
  );
  const hint = `${who} on ${n.title}: ${n.phrase || n.lane}${n.since ? `, for ${ago(n.since, now)}` : ""}. ${link ? "Opens it in its company's room" : ""}`;
  return link ? <a className="gx-card ov-now" href={link} title={hint}>{body}</a> : <div className="gx-card ov-now" title={hint}>{body}</div>;
}

const CAL_STATE: Record<string, string> = { planned: "", paused: "paused", running: "running", filed: "filed", failed: "failed", missed: "missed", due: "due",
  overdue: "overdue" };
/** The company's tracker in the calendar: a ticket's due date, a cycle's start and end. */
const TRACKED = (i: OvCalItem) => i.kind === "due" || i.kind === "cycle_start" || i.kind === "cycle_end";
const progress = (i: OvCalItem) => (i.total ? `${i.done ?? 0} of ${i.total} done (${Math.round((100 * (i.done ?? 0)) / i.total)}%)` : "");

function CalLine({ i, co, compact }: { i: OvCalItem; co: OvCompany | undefined; compact?: boolean }) {
  const link = i.open ? routeHash(i.open) : null;
  const tracked = TRACKED(i);
  const state = i.kind === "cycle_start" || i.kind === "cycle_end" ? "" : (CAL_STATE[i.state] ?? i.state);
  const title = i.kind === "due" && i.ref && !i.folded ? `${i.yours ? "Yours: " : ""}${i.ref} due: ${i.title}` : i.title;
  const refs = i.folded && i.refs.length ? `${i.refs.join(", ")}${(i.count ?? 0) > i.refs.length ? ", …" : ""}` : "";
  const when = tracked ? `${i.date ?? new Date(i.at).toLocaleDateString()}, all day` : new Date(i.at).toLocaleString();
  const hint = `${co?.name ?? i.company} · ${title} · ${when}${i.every ? ` · ${i.every}${i.count ? `, ${i.count} runs that day` : ""}` : ""}` +
    `${state ? ` · ${state}` : ""}${progress(i) ? ` · ${progress(i)}` : ""}` +
    `${!tracked && i.kind !== "deadline" ? ` · reads ${reads(i.tools)} · ${writes(i.may_file, false)}${i.model_tier ? ` · ${TIER_WORD[i.model_tier]}` : ""}` : ""}` +
    `${refs ? ` · ${refs}` : ""}${tracked ? " · from the company's tracker" : ""}`;
  const inner = (
    <>
      <span className="ov-cal-time mono">{tracked || i.all_day ? "all day" : i.every ? "hourly" : clock(i.at)}</span>
      <span className="ov-co-dot" style={{ ["--co" as string]: `var(--co-${co?.color ?? 0})` }} aria-hidden="true" />
      <span className="ov-cal-title">{title}{i.count && i.every ? <span className="muted"> ×{i.count}</span> : null}{progress(i) ? <span className="muted"> · {progress(i)}</span> : null}{refs ? <span className="muted"> · {refs}</span> : null}</span>
      {state && <span className={`ov-state ov-st-${i.state}`}>{state}</span>}
      {!compact && i.model_tier && i.kind !== "deadline" && !tracked && <span className={`ov-tier ov-t-${i.model_tier}`} title={TIER_HINT[i.model_tier]} aria-label={TIER_WORD[i.model_tier]} />}
    </>
  );
  // the signed-in person's own ticket: apart from the day's fold, and red while it is due
  const cls = `ov-cal ov-k-${i.kind}${i.kind === "ran" ? " past" : ""}${i.yours ? " ov-yours" : ""}`;
  // a ticket's due date opens the ticket itself, in its tracker (Plane, Linear), in a new tab
  if (i.kind === "due" && !i.folded && i.url)
    return <a className={cls} href={i.url} target="_blank" rel="noreferrer noopener" title={`${hint}. Opens ${i.ref ?? "the ticket"} in the company's tracker`}>{inner}</a>;
  return link ? <a className={cls} href={link} title={`${hint}. Opens it in its company's room`}>{inner}</a> : <span className={cls} title={hint}>{inner}</span>;
}

/** Done, most important first: failures and merged changes before findings, routine digests last;
 *  newest first within each. A scheduled job's digests, and its failed runs, fold into one line per
 *  job per day, so an hourly job is a line, not twenty-four. */
const DONE_RANK: Record<OvDone["kind"], number> = { failed: 0, merged: 1, closed: 2, finding: 3, digest: 4 };
type DoneLine = OvDone & { runs: number };
export function doneLines(done: OvDone[]): DoneLine[] {
  const lines: DoneLine[] = [];
  const folded = new Map<string, DoneLine>();
  for (const d of done) {
    if ((d.kind === "digest" || d.kind === "failed") && d.schedule_id && d.at) {
      const key = `${d.kind}/${d.company}/${d.schedule_id}/${new Date(d.at).toDateString()}`;
      const had = folded.get(key);
      if (had) {
        had.runs++;
        if (Date.parse(d.at) > Date.parse(had.at ?? "")) Object.assign(had, d, { runs: had.runs });
        continue;
      }
      const line = { ...d, runs: 1 };
      folded.set(key, line);
      lines.push(line);
    } else lines.push({ ...d, runs: 1 });
  }
  return lines.sort((a, b) => DONE_RANK[a.kind] - DONE_RANK[b.kind] || Date.parse(b.at ?? "") - Date.parse(a.at ?? ""));
}

const dayWord = (iso: string | null, now: number): string => {
  if (!iso) return "";
  const days = Math.round((dayStart(now) - dayStart(Date.parse(iso))) / 86_400_000);
  return days <= 0 ? "today" : days === 1 ? "yesterday" : new Date(iso).toLocaleDateString([], { weekday: "long" });
};

function DoneCard({ d, co, now }: { d: DoneLine; co: OvCompany | undefined; now: number }) {
  const word = d.kind === "digest" && d.runs > 1 ? `${d.runs} digests filed ${dayWord(d.at, now)}`
    : d.kind === "failed" && d.runs > 1 ? `Failed ${d.runs} times ${dayWord(d.at, now)}`
    : { merged: "Merged", closed: "Closed", digest: "Digest filed", finding: "Finding", failed: "Failed" }[d.kind];
  const link = d.open ? routeHash(d.open) : null;
  return (
    <li className={`gx-card ov-done ov-d-${d.kind}`} title={d.runs > 1 ? `${d.title}: ${d.kind === "failed" ? `failed ${d.runs} times` : `ran ${d.runs} times, a digest each time,`} ${dayWord(d.at, now)}. The newest opens` : undefined}>
      <span className="gx-row">
        <Face ghost={d.ghost} tone={d.kind === "failed" ? "amber" : "done"} size={28} />
        <span className="gx-text">
          {link ? <a className="rm-title" href={link} title={`${d.title}: open it in its company's room`}>{d.title}</a> : <b className="rm-title">{d.title}</b>}
          <span className="small">
            <span className={`ov-done-word ov-d-${d.kind}`}>{word}</span>
            {d.url && <> · <a href={d.url} target="_blank" rel="noreferrer noopener" title={`${word}: open its source`}>source ↗</a></>}
          </span>
          <Co c={co} />
        </span>
        <span className="rm-when">{ago(d.at, now)}</span>
      </span>
    </li>
  );
}

/** A day in a line: how many, and the first that isn't an hourly job (those run all day). */
const dayLine = (rows: OvCalItem[]): string => {
  if (!rows.length) return "nothing scheduled";
  const first = rows.find((r) => !r.every);
  return `${rows.length} · ${first ? `first ${clock(first.at)} ${first.title}` : rows[0].title}`;
};

/** Coming up: what's left of today, then the next six days, a line each. */
function ComingUp({ doc, items, cos, now }: { doc: OverviewDoc; items: OvCalItem[]; cos: Map<string, OvCompany>; now: number }) {
  const today = dayStart(now);
  const left = items.filter((i) => Date.parse(i.at) >= now && Date.parse(i.at) < addDays(today, 1));
  const days = Array.from({ length: 6 }, (_, k) => addDays(today, k + 1)).map((t) => ({ t, rows: items.filter((i) => Date.parse(i.at) >= t && Date.parse(i.at) < addDays(t, 1)) }));
  return (
    <section className="gx-col" aria-label="Coming up" title="Coming up: today's and this week's scheduled jobs and deadlines, every company. The week calendar has them all">
      <ColHead icon="i-snooze" tone="idle" title="Coming up" count={left.length} hint="What runs later today, and this week" />
      <div className="gx-card ov-today">
        <span className="ov-day-head">Today · {dayName(today, true)}</span>
        {left.length === 0 ? <span className="small muted">Nothing more today.</span> : left.slice(0, 10).map((i, k) => <CalLine key={k} i={i} co={cos.get(i.company)} compact />)}
        {left.length > 10 && <span className="small muted">and {left.length - 10} more</span>}
      </div>
      <ul className="ov-week-strip">
        {days.map(({ t, rows }) => (
          <li key={t} className="gx-card ov-strip-day" title={`${dayName(t, true)}: ${rows.length} item${rows.length === 1 ? "" : "s"}${rows.length ? `: ${rows.slice(0, 6).map((r) => `${clock(r.at)} ${r.title}`).join(", ")}` : ""}`}>
            <span className="ov-day-head">{dayName(t)}</span>
            <span className="ov-strip-dots" aria-hidden="true">
              {rows.slice(0, 14).map((r, k) => <span key={k} className="ov-co-dot" style={{ ["--co" as string]: `var(--co-${cos.get(r.company)?.color ?? 0})` }} />)}
            </span>
            <span className="small muted">{dayLine(rows)}</span>
          </li>
        ))}
      </ul>
      <PillLink className="ov-more" kind="line" small icon="i-snooze" href="#room/calendar" hint="The week calendar: every company's jobs, runs and deadlines, day by day">The week calendar</PillLink>
      {doc.truncated && <span className="small muted">The store sent its first items only.</span>}
    </section>
  );
}

/** Needs you without what is snoozed, and what is snoozed, at the browser's clock. */
function splitNeeds(needs: OvNeed[], snooze: Snoozes): { awake: OvNeed[]; asleep: OvNeed[] } {
  const asleep = needs.filter((n) => (snooze.until[needKey(n)] ?? 0) > snooze.clock);
  return { awake: needs.filter((n) => !asleep.includes(n)), asleep };
}

// How many a column shows before "Show N more", so the Command Center fits one screen
const CAP = { needs: 2, now: 5, done: 5 };

function Command({ doc, view, cos, now, snooze }: { doc: OverviewDoc; view: Narrowed; cos: Map<string, OvCompany>; now: number; snooze: Snoozes }) {
  const done = doneLines(view.done);
  const [showAsleep, setShowAsleep] = useState(false);
  const { awake, asleep } = splitNeeds(view.needs, snooze);
  return (
    <ActWhy.Provider value={doc.act_why}>
    <div className="ov-cols gx-cols">
      <section className="gx-col rq" aria-label="Needs you" title="Needs you: decisions, stuck work, failed jobs and proposals, every company, the most urgent first. A choice is sent from here when you're the owner, signed in with your account; otherwise it gives the words to tell VECTOR">
        <ColHead icon="i-ask" tone="amber" title="Needs you" count={awake.length} hint={`What only a person can move on, the most urgent first${asleep.length ? `; ${asleep.length} more snoozed` : ""}`} />
        {awake.length === 0 ? <p className="small muted gx-empty">{asleep.length ? "Nothing else needs you now." : "Nothing needs you."}</p> : (
          <Capped className="rq-list" cap={CAP.needs} what="things that need you" items={awake.map((n, k) => <NeedCard key={k} n={n} co={cos.get(n.company)} now={now}
            canAct={doc.can_act && doc.act_companies.includes(n.company)} wall={snooze.clock} onSnooze={(t) => snooze.set(needKey(n), t)} />)} />
        )}
        {asleep.length > 0 && (
          <>
            <button type="button" className={`gx-ib ov-snoozed${showAsleep ? " on" : ""}`} aria-expanded={showAsleep} onClick={() => setShowAsleep((o) => !o)}
              title={showAsleep ? "Hide the snoozed items again" : `Show the ${asleep.length} snoozed: each comes back by itself at its time, never past its expiry`}>
              <Icon id="i-snooze" size={16} />
              <span>{asleep.length} snoozed</span>
            </button>
            {showAsleep && (
              <ul className="rq-list ov-asleep-list" aria-label={`${asleep.length} snoozed`}>
                {asleep.map((n, k) => <SnoozedLine key={k} n={n} co={cos.get(n.company)} until={snooze.until[needKey(n)]} wall={snooze.clock} onWake={() => snooze.wake(needKey(n))} />)}
              </ul>
            )}
          </>
        )}
      </section>
      <section className="gx-col" aria-label="Going on now" title="Going on now: the ghosts at work and the jobs running, one line each">
        <ColHead icon="i-ghost" tone="accent" title="Going on now" count={view.now.length} hint="Who is at work, on what, for how long" />
        {view.now.length === 0 ? <p className="small muted gx-empty">No ghost is at work.</p> : (
          <Capped cap={CAP.now} what="ghosts and jobs at work" items={view.now.map((n, k) => <li key={k}><NowLine n={n} co={cos.get(n.company)} now={now} /></li>)} />
        )}
      </section>
      <ComingUp doc={doc} items={view.calendar.filter((i) => i.kind !== "ran")} cos={cos} now={now} />
      <section className="gx-col" aria-label="Done" title="Done: failures and merged changes first, then findings, then the scheduled digests, one line per job a day. The board has no person, so it has no read place: the last seven days">
        <ColHead icon="i-shares" tone="done" title="Done" count={done.length} hint="Failures and merges first, then findings and digests (one line per job a day)" />
        {done.length === 0 ? <p className="small muted gx-empty">Nothing finished lately.</p> : (
          <Capped cap={CAP.done} what="finished items" items={done.map((d, k) => <DoneCard key={k} d={d} co={cos.get(d.company)} now={now} />)} />
        )}
      </section>
    </div>
    </ActWhy.Provider>
  );
}

// ---------------------------------------------------------------- the week

function Week({ doc, view, cos, now }: { doc: OverviewDoc; view: Narrowed; cos: Map<string, OvCompany>; now: number }) {
  const first = weekStart(now);
  const from = doc.calendar_from ? Date.parse(doc.calendar_from) : first;
  const to = doc.calendar_to ? Date.parse(doc.calendar_to) : addDays(first, 7);
  const [shift, setShift] = useState(0);
  const start = addDays(first, shift * 7);
  const days = Array.from({ length: 7 }, (_, k) => addDays(start, k));
  const today = dayStart(now);
  const canBack = addDays(start, -1) >= dayStart(from);
  const canOn = addDays(start, 7) < to;
  return (
    <>
      <div className="ov-weekbar">
        <h3 className="ov-weektitle">{dayName(start, true)} – {dayName(addDays(start, 6), true)}</h3>
        <button type="button" className="chip" onClick={() => setShift((s) => s - 1)} disabled={!canBack} aria-label="The week before"
          title={canBack ? "The week before" : "The follower reads one week back: there is nothing earlier here"}>←</button>
        <button type="button" className="chip" onClick={() => setShift(0)} disabled={shift === 0} aria-label="This week" title="Back to this week">This week</button>
        <button type="button" className="chip" onClick={() => setShift((s) => s + 1)} disabled={!canOn} aria-label="The week after"
          title={canOn ? "The week after" : "The follower reads about a week ahead: there is nothing later here"}>→</button>
        <span className="small muted ov-legend" title="Each job's model: local is free, frontier is metered, plan tokens use the company's own Claude accounts">
          <span className="ov-tier ov-t-local" aria-hidden="true" /> local <span className="ov-tier ov-t-frontier" aria-hidden="true" /> frontier <span className="ov-tier ov-t-subscription" aria-hidden="true" /> plan tokens
        </span>
      </div>
      <div className="ov-week" role="list" aria-label="The week, day by day">
        {days.map((t) => {
          const rows = view.calendar.filter((i) => Date.parse(i.at) >= t && Date.parse(i.at) < addDays(t, 1));
          const isToday = t === today;
          const before = isToday ? rows.filter((i) => Date.parse(i.at) < now) : [];
          const after = isToday ? rows.filter((i) => Date.parse(i.at) >= now) : rows;
          return (
            <div key={t} role="listitem" className={`ov-wday gx-card${isToday ? " today" : ""}${t < today ? " past" : ""}`} aria-label={dayName(t, true)}
              title={`${dayName(t, true)}: ${rows.length} item${rows.length === 1 ? "" : "s"}`}>
              <h4 className="ov-day-head">{dayName(t)}{isToday && <span className="ov-today-word">today</span>}</h4>
              {rows.length === 0 && <span className="small muted">Nothing.</span>}
              {before.map((i, k) => <CalLine key={`b${k}`} i={i} co={cos.get(i.company)} />)}
              {isToday && <span className="ov-nowline" title={`Now: ${clock(new Date(now).toISOString())}, as of the last read`}><span>now {clock(new Date(now).toISOString())}</span></span>}
              {after.map((i, k) => <CalLine key={`a${k}`} i={i} co={cos.get(i.company)} />)}
            </div>
          );
        })}
      </div>
      <Jobs rows={view.schedules} cos={cos} now={now} />
    </>
  );
}

function Jobs({ rows, cos, now }: { rows: OvSchedule[]; cos: Map<string, OvCompany>; now: number }) {
  if (!rows.length) return null;
  return (
    <section className="gx-card ov-jobs" aria-label="Every job" title="Every scheduled job of every company: when it runs, what it reads, what it may write, its model, and what its last run did. Metadata only: never a job's prompt or a digest's text">
      <ColHead icon="i-snooze" tone="idle" title="Every job" count={rows.length} hint="Each company's scheduled jobs" />
      <table className="ov-table">
        <thead>
          <tr><th>Job</th><th>When</th><th>Next</th><th>Last run</th><th>Reads</th><th>May write</th><th>Model</th></tr>
        </thead>
        <tbody>
          {rows.map((s) => (
            <tr key={`${s.company}/${s.id}`} className={s.enabled ? "" : "off"}>
              <td><span className="ov-co-dot" style={{ ["--co" as string]: `var(--co-${cos.get(s.company)?.color ?? 0})` }} aria-hidden="true" /> <b>{s.title}</b> <span className="muted small">{cos.get(s.company)?.name}</span></td>
              <td className="mono small">{s.when}{s.enabled ? "" : " · paused"}</td>
              <td className="small">{s.next_run ? ahead(s.next_run, now) : "—"}</td>
              <td className="small">{s.last.url ? <a href={s.last.url} target="_blank" rel="noreferrer noopener" title={`What the last run of ${s.title} did: open its run`}>{s.last.words || s.last.result || "a run"}</a> : s.last.words || s.last.result || "never ran"}{s.last.at ? <span className="muted"> · {ago(s.last.at, now)}</span> : null}</td>
              <td className="small">{reads(s.tools)}</td>
              <td className="small">{writes(s.may_file, s.auto_start)}</td>
              <td className="small">{s.model_tier ? <span title={TIER_HINT[s.model_tier]}><span className={`ov-tier ov-t-${s.model_tier}`} aria-hidden="true" /> {TIER_WORD[s.model_tier]}</span> : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

// ---------------------------------------------------------------- the crew

function CrewCard({ g, co, jobs }: { g: OvCrew; co: OvCompany | undefined; jobs: Map<string, string> }) {
  const name = callsign(g.ghost);
  const rate = g.success_rate;
  const w = g.week;
  const work = [w.sessions && `${w.sessions} session${w.sessions === 1 ? "" : "s"}`, w.merged && `${w.merged} merged`, w.reviews && `${w.reviews} reviews`,
    w.runs && `${w.runs} run${w.runs === 1 ? "" : "s"}${w.runs_failed ? ` (${w.runs_failed} failed)` : ""}`].filter(Boolean).join(" · ") || "no work this week";
  const known = castGhost(g.ghost) ?? castGhost(CAST_GHOSTS.find((c) => g.roles.includes(c.role))?.id);
  const shown = name ?? known?.callsign ?? ghostName(null);
  const roles = g.roles.length ? g.roles.map(roleWords).join(", ") : known?.job ?? "";
  return (
    <li className="gx-card ov-crew" title={`${shown}${known ? ` (${known.handle})` : ""}, ${roles}, at ${co?.name ?? g.company}: ${work}`}>
      <span className="gx-row">
        <Face ghost={known?.id ?? g.ghost} tone={g.now ? "accent" : "idle"} size={52} />
        <span className="gx-text">
          <span className="gh-name">{shown}{g.now ? <span className="ov-on"> · on {g.now} now</span> : null}</span>
          <span className="gh-role">{roles}</span>
          <Co c={co} />
        </span>
      </span>
      {g.schedules.length > 0 && <span className="small" title="The scheduled jobs this ghost wears">owns {g.schedules.map((s) => jobs.get(`${g.company}/${s}`) ?? s).join(", ")}</span>}
      <span className="small muted">{work}</span>
      <span className="ov-rate" title={rate !== null ? `Success: ${Math.round(rate * 100)}% (${g.success_basis || "the store's count"})` : "No success rate yet: nothing finished to count"}>
        <span className="ov-bar" aria-hidden="true"><span style={{ width: `${Math.round((rate ?? 0) * 100)}%` }} /></span>
        <span className="small mono">{rate !== null ? `${Math.round(rate * 100)}%` : "—"}</span>
      </span>
      {g.success_basis && <span className="small muted">{g.success_basis}</span>}
      {g.cost_tier && <span className="small" title={TIER_HINT[g.cost_tier]}><span className={`ov-tier ov-t-${g.cost_tier}`} aria-hidden="true" /> {TIER_WORD[g.cost_tier]}</span>}
      {g.plate.open > 0 && (
        <span className="small ov-plate" title={`On ${name ?? "this ghost"}'s plate in the company's tracker: ${g.plate.items.map((p) => `${p.ref} ${p.title}${p.due ? ` (due ${p.due})` : ""}`).join("; ")}`}>
          on its plate: {g.plate.open} ticket{g.plate.open === 1 ? "" : "s"}{g.plate.started ? `, ${g.plate.started} started` : ""}{g.plate.due_soon ? `, ${g.plate.due_soon} due soon` : ""}
          {g.plate.items.length > 0 && <span className="muted"> · {g.plate.items.slice(0, 3).map((p) => p.ref).join(", ")}</span>}
        </span>
      )}
    </li>
  );
}

/** The tickets on the shared "any ghost" account: no ghost's card shows them, so a card of their own. */
function AnyGhostCard({ p, co }: { p: OverviewDoc["any_ghost"][number]; co: OvCompany | undefined }) {
  return (
    <li className="gx-card ov-crew ov-anyghost" title={`Tickets assigned to "any ghost" at ${co?.name ?? p.company}, not to one ghost yet: ${p.items.map((i) => `${i.ref} ${i.title}${i.due ? ` (due ${i.due})` : ""}`).join("; ")}`}>
      <span className="gx-row">
        <Face ghost="◇" tone="idle" size={52} />
        <span className="gx-text">
          <span className="gh-name">Any ghost</span>
          <span className="gh-role">Not assigned to one ghost yet</span>
          <Co c={co} />
        </span>
      </span>
      <span className="small ov-plate">
        {p.open} ticket{p.open === 1 ? "" : "s"}{p.started ? `, ${p.started} started` : ""}{p.due_soon ? `, ${p.due_soon} due soon` : ""}
        {p.items.length > 0 && <span className="muted"> · {p.items.slice(0, 3).map((i) => i.ref).join(", ")}</span>}
      </span>
    </li>
  );
}

function Crew({ view, cos }: { view: Narrowed; cos: Map<string, OvCompany> }) {
  const jobs = new Map(view.schedules.map((s) => [`${s.company}/${s.id}`, s.title]));
  const groups = [...cos.values()].map((c) => ({ c, rows: view.crew.filter((g) => g.company === c.slug), pool: view.anyGhost.find((p) => p.company === c.slug) }))
    .filter((x) => x.rows.length || x.pool);
  if (!groups.length) return <p className="small muted">No ghost has worked a shift in the last 30 days.</p>;
  return (
    <>
      {groups.map(({ c, rows, pool }) => (
        <section key={c.slug} className="ov-crewgroup" aria-label={`${c.name}'s crew`}>
          <h3 className="gx-colhead"><Co c={c} /><span className="gx-count">{rows.length} ghost{rows.length === 1 ? "" : "s"}</span></h3>
          <ul className="ov-crewgrid">{rows.map((g) => <CrewCard key={g.ghost} g={g} co={c} jobs={jobs} />)}{pool && <AnyGhostCard p={pool} co={c} />}</ul>
        </section>
      ))}
    </>
  );
}

/** The crew by face, along the top of the Command Center: who is on, with the company's dot. */
function CrewStrip({ view, cos }: { view: Narrowed; cos: Map<string, OvCompany> }) {
  const on = [...view.crew].sort((a, b) => b.now - a.now || (b.last_seen_at ?? "").localeCompare(a.last_seen_at ?? "")).slice(0, 16);
  if (!on.length) return null;
  return (
    <section className="gx-crew" aria-label="The crew" title="Every company's crew by face: who is at work now first. The Crew tab has their week">
      <ul className="gh-list" tabIndex={0} aria-label="The crew" title="The crew: scroll sideways on a narrow screen">
        {on.map((g) => {
          const name = callsign(g.ghost) ?? ghostName(CAST_GHOSTS.find((c) => g.roles.includes(c.role))?.id);
          const co = cos.get(g.company);
          return (
            <li key={`${g.company}/${g.ghost}`} className="gh-card" title={`${name} at ${co?.name}: ${g.now ? `on ${g.now} now` : "not at work now"}`}>
              <span className="ov-facewrap">
                <Face ghost={castGhost(name)?.id ?? g.ghost} tone={g.now ? "accent" : "idle"} size={44} />
                <span className="ov-co-dot ov-co-badge" style={{ ["--co" as string]: `var(--co-${co?.color ?? 0})` }} aria-hidden="true" />
              </span>
              <span className="gh-name">{name}</span>
              <span className="gh-role">{co?.name}</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

// ---------------------------------------------------------------- the store, never read

/** A plain banner when the board has never read a company's session store: nothing of that
 * company can show, and the board says so in words rather than looking calm and empty. */
function NeverRead({ doc }: { doc: OverviewDoc }) {
  const never = doc.health.filter((h) => !h.ever_read && h.state !== "absent");
  if (!never.length) return null;
  const names = never.map((h) => h.company).join(", ");
  const why = never.find((h) => h.words)?.words ?? "";
  return (
    <p className="warn ov-never" role="alert" title="The board reads each company's session store through the lab's follower. Its health is at /api/health">
      The board has never read the session store for {names}, so nothing of {never.length === 1 ? "it" : "them"} can show here.
      {why ? ` The follower says: ${why}.` : ""}
      {never.some((h) => h.failing) ? ` ${STILL_TRYING}` : ""}
    </p>
  );
}

const STILL_TRYING = "It keeps trying by itself, at least once a minute.";

/** A line for each company whose store was read before and doesn't answer now: since when, how old
 * what is shown is, and why. Old data never passes for new. */
function CantRead({ doc, cos }: { doc: OverviewDoc; cos: Map<string, OvCompany> }) {
  const now = Date.now();
  return (
    <>
      {doc.health.filter((h) => h.failing && h.ever_read && h.state !== "absent").map((h) => (
        <p key={h.company} className="small warn ov-cantread" role="status"
          title="The lab's follower reads each company's session store. While one doesn't answer, the board shows what it last said, with its age">
          {cos.get(h.company)?.name ?? h.company}: its session store hasn&apos;t answered{h.down_since ? ` since ${when(h.down_since, now)}` : ""}.
          {h.last_ok_at ? ` What you see is from ${when(h.last_ok_at, now)}, ${agoMs(h.last_ok_at, now)}.` : ""} {STILL_TRYING}
          {h.words ? ` (${h.words})` : ""}
        </p>
      ))}
    </>
  );
}

// ---------------------------------------------------------------- the projects strip

const CI_WORD: Record<string, string> = { green: "CI green", red: "CI red", none: "no CI runs", running: "CI running" };
const CHECK_WORD: Record<string, string> = { ci_green: "CI green", bugs_triaged: "bugs triaged", deps_current: "dependencies current",
  docs_match: "docs match the code", release_cadence: "released on time" };

/** One project's hover hint: every number and check, in words. */
export function projectHint(p: OvProject, co: OvCompany | undefined, now: number): string {
  const parts = [
    `${p.project} at ${co?.name ?? p.company}: ${p.overall === "healthy" ? "healthy" : p.overall === "attention" ? "needs attention" : "health unknown"}`,
    p.ci ? CI_WORD[p.ci] : "CI not read",
    p.open_bugs === null ? "bugs not read" : `${p.open_bugs} open bug${p.open_bugs === 1 ? "" : "s"}${p.untriaged_bugs ? `, ${p.untriaged_bugs} untriaged` : ""}`,
    p.days_since_release === null ? "no release yet" : `last release ${p.days_since_release} day${p.days_since_release === 1 ? "" : "s"} ago${p.unreleased_commits ? `, ${p.unreleased_commits} commits waiting` : ""}`,
    `${p.docs_gaps} docs gap${p.docs_gaps === 1 ? "" : "s"} proposed`,
  ];
  const checks = Object.entries(p.checks).map(([k, v]) => `${CHECK_WORD[k] ?? k}: ${v}`).join(", ");
  return `${parts.join(" · ")}${checks ? `. Checks: ${checks}` : ""}. Checked ${ago(p.checked_at, now)} ago by the project keeper. `
    + (p.url ? "Click to open the company's projects view in its tracker." : "No projects view is set for this company on the board.");
}

function ProjectChip({ p, co, now }: { p: OvProject; co: OvCompany | undefined; now: number }) {
  const hint = projectHint(p, co, now);
  const body = (
    <>
      <span className="ov-co-dot" style={{ ["--co" as string]: `var(--co-${co?.color ?? 0})` }} aria-hidden="true" />
      <b className="ov-proj-name">{p.project}</b>
      <span className={`ov-proj-ci ov-ci-${p.ci ?? "none"}`} title={p.ci ? CI_WORD[p.ci] : "CI not read"}><Icon id="i-run" size={16} /></span>
      <span className={`ov-proj-n${p.untriaged_bugs ? " warn" : ""}`} title={p.open_bugs === null ? "Bugs not read" : `${p.open_bugs} open bugs, ${p.untriaged_bugs ?? 0} untriaged`}>
        <Icon id="i-alert" size={16} />{p.open_bugs ?? "?"}
      </span>
      <span className={`ov-proj-n${p.checks.release_cadence === "attention" ? " warn" : ""}`}
        title={p.days_since_release === null ? "No release yet" : `Last release ${p.days_since_release} days ago`}>
        <Icon id="i-update" size={16} />{p.days_since_release === null ? "–" : `${p.days_since_release}d`}
      </span>
      <span className={`ov-proj-n${p.docs_gaps ? " warn" : ""}`} title={`${p.docs_gaps} docs gaps proposed`}>
        <Icon id="i-books" size={16} />{p.docs_gaps}
      </span>
    </>
  );
  const cls = `gx-card ov-proj ov-proj-${p.overall}`;
  return (
    <li>
      {p.url ? <a className={cls} href={p.url} target="_blank" rel="noreferrer noopener" title={hint}>{body}</a>
        : <span className={cls} title={hint} tabIndex={0}>{body}</span>}
    </li>
  );
}

/** Every company's active projects, one chip each: CI, open bugs, days since the release, docs gaps. */
function ProjectsStrip({ view, cos, now }: { view: Narrowed; cos: Map<string, OvCompany>; now: number }) {
  if (!view.projects.length) return null;
  const order = { attention: 0, unknown: 1, healthy: 2 } as const;
  const rows = [...view.projects].sort((a, b) => order[a.overall] - order[b.overall] || a.project.localeCompare(b.project));
  const attention = rows.filter((p) => p.overall === "attention").length;
  return (
    <section className="ov-projects" aria-label="Projects"
      title="Projects: each active project's health as the project keeper last checked it (CI, open bugs, days since the release, docs gaps). Those needing attention first">
      <h3 className="ov-proj-head"><Icon id="i-layers" size={16} /> Projects <span className="muted small">{attention ? `${attention} need attention` : "all healthy"}</span></h3>
      <ul className="ov-proj-list" tabIndex={0} aria-label="Projects" title="Projects: scroll sideways on a narrow screen">
        {rows.map((p) => <ProjectChip key={`${p.company}/${p.project}`} p={p} co={cos.get(p.company)} now={now} />)}
      </ul>
    </section>
  );
}

// ---------------------------------------------------------------- the place

interface Narrowed {
  needs: OvNeed[];
  now: OvNow[];
  done: OvDone[];
  calendar: OvCalItem[];
  schedules: OvSchedule[];
  crew: OvCrew[];
  anyGhost: OverviewDoc["any_ghost"];
  projects: OvProject[];
  connections: NonNullable<OverviewDoc["connections"]>;
}

const TABS = [
  { id: "", label: "Command Center", hint: "Command Center: what needs you, what's going on, what's coming up and what's done, every company" },
  { id: "calendar", label: "Calendar", hint: "Calendar: every company's week, its scheduled jobs, the runs that happened and deadlines" },
  { id: "crew", label: "Crew", hint: "Crew: each company's ghosts, their role, owned jobs, this week's work, success rate and cost tier" },
  { id: "connections", label: "Accounts", hint: "Accounts: what each company's agents are connected to (Google, the tracker, GitHub, the model accounts, its own tools, budgets), and what isn't connected yet" },
  { id: "mail", label: "Mail", hint: "Mail: every company's mailboxes at once, what needs you there, what the mail keeper did, what was decided, and the work each mail led to" },
  { id: "station", label: "Station", hint: "Station: every company's ghosts at their work, drawn live on a deck per company, and today played back" },
  { id: "flow", label: "Flow", hint: "Flow: every piece of work moving down its company's line, from picked up to live, with its GitHub Actions jobs running, the week's bursts and the runner queue" },
];

export function Overview({ route }: { route: Route }) {
  const doc = useOverview();
  const [only, flip] = useFilter();
  const snooze = useSnoozes();
  const ok = doc && doc !== "error" && doc.available ? doc : null;
  const cos = useMemo(() => new Map((ok?.companies ?? []).map((c) => [c.slug, c])), [ok]);
  const view = useMemo<Narrowed>(() => {
    const keep = <T extends { company: string }>(rows: T[]) => (only.size ? rows.filter((r) => only.has(r.company)) : rows);
    return { needs: keep(ok?.needs_you ?? []), now: keep(ok?.now ?? []), done: keep(ok?.done ?? []), calendar: keep(ok?.calendar ?? []),
      schedules: keep(ok?.schedules ?? []), crew: keep(ok?.crew ?? []), anyGhost: keep(ok?.any_ghost ?? []),
      projects: keep(ok?.projects ?? []), connections: keep(ok?.connections ?? []) };
  }, [ok, only]);
  const tab = TABS.some((t) => t.id === route.tab) ? route.tab : "";
  // no store with a Command Center (an older store, none set up, none answered yet): each company's room
  if (tab !== "mail" && doc && doc !== "error" && !doc.available) return <>{<NeverRead doc={doc} />}<Room route={route} /></>;
  const now = ok?.generated_at ? Date.parse(ok.generated_at) : ok?.read_at ?? Date.now();
  const needsOf = (slug: string) => (ok?.needs_you ?? []).filter((n) => n.company === slug).length;
  const { awake, asleep } = splitNeeds(view.needs, snooze);
  return (
    <section className="page room gx ov" aria-label="Shift">
      <header className="gx-head" title="Every company at once: what each company's ghosts are doing, read from its session store by the lab's follower (docs/shift.md)">
        <h2 className="gx-title">{only.size === 1 ? `${cos.get([...only][0])?.name ?? [...only][0]}` : only.size ? "Some companies" : "All companies"}</h2>
        <nav className="sh-tabs ov-tabs" aria-label="Command Center, Calendar, Crew, Accounts, Mail, Station, Flow">
          {TABS.map((t) => (
            <a key={t.id} className={`sh-tab${tab === t.id ? " on" : ""}`} href={t.id ? `#room/${t.id}` : "#room"} title={t.hint} aria-current={tab === t.id ? "page" : undefined}>{t.label}</a>
          ))}
        </nav>
        <span className="gx-pills" role="group" aria-label="Narrow to companies">
          <button type="button" className={`chip${only.size === 0 ? " on" : ""}`} onClick={() => flip(null)} aria-pressed={only.size === 0}
            title="Every company: nothing narrowed">All</button>
          {(ok?.companies ?? []).map((c) => (
            <button key={c.slug} type="button" className={`chip ov-cochip${only.has(c.slug) ? " on" : ""}`} onClick={() => flip(c.slug)} aria-pressed={only.has(c.slug)}
              style={{ ["--co" as string]: `var(--co-${c.color})` }}
              title={`${c.name}: ${only.has(c.slug) ? "narrowed to it; click to stop" : "click to narrow the view to it; All shows every company again"}`}>
              <span className="ov-co-dot" aria-hidden="true" />
              {c.name}
              {needsOf(c.slug) > 0 && <span className="gx-bubble" title={`${needsOf(c.slug)} need you at ${c.name}`}>{needsOf(c.slug)}</span>}
            </button>
          ))}
          {(ok?.companies ?? []).map((c) => (
            <a key={`room-${c.slug}`} className="chip ov-roomlink" href={`#c/${c.slug}`} title={`${c.name}'s room: its sessions by who moves next, the proof shelf and who answered what`}>
              {c.name}&apos;s room
            </a>
          ))}
        </span>
        {ok && (
          <p className="gx-sub" title="When the lab's follower last read the stores">
            {awake.length ? `${awake.length} need${awake.length === 1 ? "s" : ""} you` : "Nothing needs you"}{asleep.length ? ` · ${asleep.length} snoozed` : ""} · {view.now.length} at work
            <span className="muted">
              {" "}· read {ok.read_at ? ago(new Date(ok.read_at).toISOString(), Date.now()) : "never"}
              {!ok.following ? " · the follower isn't running" : ""}
            </span>
            {Object.entries(ok.stale).map(([slug, writers]) => (
              <span key={slug} className="warn" title="A writer that feeds the store stopped reporting, so this company's items may be old"> · {cos.get(slug)?.name ?? slug}: {writers.join(", ")} stopped reporting</span>
            ))}
            {ok.stale_tickets.map((t) => (
              <span key={`tickets-${t.company}`} className="warn ov-old-tickets" title={`The list of ${cos.get(t.company)?.name ?? t.company}'s tickets (${t.project}) last came from its tracker then. A ticket made, moved or closed since isn't here yet`}>
                {" "}· {cos.size > 1 ? `${cos.get(t.company)?.name ?? t.company}: tickets` : "Tickets"} as of {when(Date.parse(t.synced_at), now)}, {t.age} old
              </span>
            ))}
          </p>
        )}
      </header>
      {doc === null && <p className="muted">Reading every company…</p>}
      {doc === "error" && <p className="muted">The board couldn&apos;t read the Command Center this time. It tries again every 30 seconds.</p>}
      {ok && <NeverRead doc={ok} />}
      {ok && <CantRead doc={ok} cos={cos} />}
      {/* a service from before `failing`: its own words, by the store's address */}
      {doc && doc !== "error" && !doc.health.some((h) => h.failing) && Object.entries(doc.errors).map(([k, v]) => (
        <p key={k} className="small warn" role="status">{k}: {v}</p>
      ))}
      {ok && tab === "" && (
        <>
          <CrewStrip view={view} cos={cos} />
          <ProjectsStrip view={view} cos={cos} now={now} />
          <Command doc={ok} view={view} cos={cos} now={now} snooze={snooze} />
        </>
      )}
      {ok && tab === "calendar" && <Week doc={ok} view={view} cos={cos} now={now} />}
      {ok && tab === "crew" && <Crew view={view} cos={cos} />}
      {ok && tab === "connections" && <Connections rows={view.connections} cos={cos} now={now} canAct={ok.can_act} actWhy={ok.act_why}
        actCompanies={ok.act_companies} />}
      {doc !== null && tab === "mail" && <Mail mail={ok?.mail ?? { state: "absent", companies: [] }} cos={cos} only={only} now={now} />}
      {ok && tab === "station" && <Station only={only} cos={cos} />}
      {ok && tab === "flow" && <Flow fl={ok.flow_line} repos={ok.merge_line} cos={cos} only={only} now={Date.now()} />}
    </section>
  );
}

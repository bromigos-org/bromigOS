// The station on the Lab board (#room/station): every company's ghosts at their work, live, one
// deck per company. The decks are drawn by lib/station/ from the same answer as the Command
// Center (GET /api/overview: each company's store, read by the lab follower), by one table
// (lib/station/phases.ts). Pressing a ghost opens its session's own page; pressing a room lists
// what is going on there and the jobs that run there. Nothing here acts: a card's choices are on
// the session's page, through the board's own routes.
//
// When the answer can't be read, the decks say so and stand still with what they last showed: no
// loop plays that the store didn't say. "Show me today" plays the day back from the store's own
// events (lib/station/replay.ts).
import { useEffect, useMemo, useRef, useState } from "react";
import { Icon } from "@/components/ui";
import { CAST_GHOSTS, castGhost, ghostName, monogram } from "@/lib/ghosts";
import roster from "@/lib/ghost-roster.gen.json";
import { api } from "@/lib/api/client";
import type { OverviewDoc, OvCompany, ShiftDoc } from "@/lib/api/types";
import { useLab } from "@/lib/lab";
import type { DeckView as DeckViewT, Deck, PlaceId, Replay, StationData, StationPack, Work } from "@/lib/station";
import type { PostPack } from "@/lib/post/types";
import { PLACE, RULES } from "@/lib/station/phases";
import { bestFor } from "@/lib/station/model";

const POLL_MS = 15_000;
const BASE = "/post/", FACES = "/ghosts/";
// every id a record may carry (a cast id, or an old lore callsign: the new ghost of its old role) -> its cast ghost
const IDS = [...CAST_GHOSTS.map((g) => g.id), ...Object.keys((roster as { legacy?: Record<string, string> }).legacy ?? {})];
const NAMES: Record<string, string> = Object.fromEntries(IDS.map((id) => [id, castGhost(id)!.callsign]));
const FACE_IDS: Record<string, string> = Object.fromEntries(IDS.map((id) => [id, castGhost(id)!.id]));
/** A portrait-less ghost's job mark ("B"), by any id it may come as. */
const MARKS: Record<string, string> = Object.fromEntries(IDS.filter((id) => !castGhost(id)!.portrait).map((id) => [id, monogram(castGhost(id)!)]));
const ID_OF: Record<string, string> = Object.fromEntries(CAST_GHOSTS.map((g) => [g.callsign, g.id]));
/** A ghost's small face: its portrait, else its job's mark, else the plain mark. */
const Badge = ({ id, size }: { id: string; size: number }) =>
  MARKS[id] ? <span className="gx-job" title={NAMES[id]}>{MARKS[id]}</span>
    : NAMES[id] ? <img src={`${FACES}${FACE_IDS[id]}-128.webp`} alt="" width={size} height={size} /> : <span className="gx-mark">◇</span>;
const SAMPLE = process.env.NEXT_PUBLIC_BOARD_FIXTURES === "1";
/** A day played back in this long, at the start. */
const REPLAY_MS = 90_000;

const ago = (t: number | null) => {
  if (!t) return "never";
  const s = Math.max(0, Math.round((Date.now() - t) / 1000));
  return s < 60 ? "just now" : s < 3600 ? `${Math.floor(s / 60)}m ago` : `${Math.floor(s / 3600)}h ago`;
};
const clock = (t: number) => new Date(t).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });

/** The answer, read every POLL_MS, with whether the last read failed and since when: a failed read never clears what was last read. */
function useFeed(): { doc: OverviewDoc | null; failed: number | null; tried: boolean } {
  const { session } = useLab();
  const signedIn = session.state === "ok" && session.doc.signed_in;
  const [s, set] = useState<{ doc: OverviewDoc | null; failed: number | null; tried: boolean }>({ doc: null, failed: null, tried: false });
  useEffect(() => {
    if (!signedIn) return;
    let over = false;
    const read = () => !document.hidden && api().overview().then(
      (d) => !over && set({ doc: d, failed: null, tried: true }),
      () => !over && set((x) => ({ ...x, failed: x.failed ?? Date.now(), tried: true })),
    );
    read();
    const t = window.setInterval(read, POLL_MS);
    return () => { over = true; window.clearInterval(t); };
  }, [signedIn]);
  return s;
}

type Art = { post: PostPack; pack: StationPack; mod: typeof import("@/lib/station") };

function useArt(): Art | "error" | null {
  const [art, setArt] = useState<Art | "error" | null>(null);
  useEffect(() => {
    let gone = false;
    import("@/lib/station").then(async (mod) => { const a = await mod.loadArt(BASE); if (!gone) setArt({ ...a, mod }); }).catch(() => !gone && setArt("error"));
    return () => { gone = true; };
  }, []);
  return art;
}

/** One deck's picture: a DeckView mounted once, handed each new deck. */
function DeckMount({ art, deck, views, onRoom }: { art: Art; deck: Deck; views: Map<string, DeckViewT>; onRoom: (r: { slug: string; name: string; places: PlaceId[] }) => void }) {
  const el = useRef<HTMLDivElement>(null);
  const view = useRef<DeckViewT | null>(null);
  useEffect(() => {
    if (!el.current) return;
    const v = (view.current = new art.mod.DeckView(el.current, {
      deck, post: art.post, pack: art.pack, base: BASE, faces: FACES, names: NAMES, marks: MARKS, faceIds: FACE_IDS,
      onOpen: (route) => { window.location.hash = route; },
      onRoom: (r) => onRoom({ slug: deck.slug, ...r }),
    }));
    views.set(deck.slug, v);
    if (SAMPLE) (window as unknown as { __station?: Record<string, DeckViewT> }).__station = { ...(window as unknown as { __station?: Record<string, DeckViewT> }).__station, [deck.slug]: v };
    return () => { v.unmount(); views.delete(deck.slug); view.current = null; };
    // the view is made once per company; new decks go through update()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [art, deck.slug]);
  useEffect(() => { view.current?.update(deck); }, [deck]);
  return <div ref={el} className="stn-mount" />;
}

/** Who is where, in words: every ghost on the deck, with its face, its name and its place. */
function Strip({ deck }: { deck: Deck }) {
  const best = bestFor(deck);
  const rows = deck.crew.map((g) => ({ g, w: best.get(g) ?? null })).sort((a, b) => (a.w ? 0 : 1) - (b.w ? 0 : 1) || a.g.localeCompare(b.g));
  const machines = deck.work.filter((w) => w.rule.look === "machine" || w.word === "failed_run" || (!w.ghost && w.rule.place));
  return (
    <ul className="stn-strip" aria-label={`${deck.name}: who is where`}>
      {rows.map(({ g, w }) => {
        const name = NAMES[g] ?? ghostName(null);
        const where = w ? (w.rule.place ? `${verb(w)} the ${PLACE[w.rule.place].name}` : w.rule.look === "off" ? "on someone's own computer" : "resting") : "resting";
        const body = (
          <>
            <span className={`gx-face gx-${w?.rule.look === "ask" ? "amber" : w?.rule.look === "run" ? "accent" : "idle"}`} style={{ width: 34, height: 34 }} aria-hidden="true">
              <Badge id={g} size={34} />
            </span>
            <span><b>{name}</b><span className="w">{where}{w ? ` · ${w.title}` : ""}</span></span>
          </>
        );
        const hint = `${name}: ${where}.${w ? ` “${w.title}”${w.short ? ` (${w.short})` : ""}. ${w.rule.says}` : ` ${RULES.rest}`}`;
        return (
          <li key={g}>
            {w?.open ? <a className={`stn-who ${w.rule.look}`} href={`#${w.open}`} title={`${hint} Open it.`}>{body}</a>
              : <span className={`stn-who ${w?.rule.look ?? "rest"}`} title={hint} tabIndex={0}>{body}</span>}
          </li>
        );
      })}
      {machines.map((w) => (
        <li key={w.key}>
          <a className={`stn-who ${w.rule.look}`} href={w.open ? `#${w.open}` : undefined} title={`${w.title}: ${w.rule.says}`}>
            <span className="gx-face gx-idle" style={{ width: 34, height: 34 }} aria-hidden="true"><Icon id="i-job" size={16} /></span>
            <span><b>{w.title}</b><span className="w">{w.word === "failed_run" ? "its last run failed: the press is stopped" : w.rule.look === "machine" ? "running the press by itself" : `${verb(w)} the ${w.rule.place ? PLACE[w.rule.place].name : "station"}`}</span></span>
          </a>
        </li>
      ))}
    </ul>
  );
}

const verb = (w: Work) => ({ run: "working at", stand: "standing by at", ask: "waiting for you at", stuck: "stuck at", machine: "at", unknown: "at", rest: "near", off: "away from" })[w.rule.look];

/** A room's panel: the work going on there (each opens its session) and the jobs that run there with their next run. */
function Panel({ room, deck, view, onClose }: { room: { slug: string; name: string; places: PlaceId[] }; deck: Deck; view: DeckViewT | undefined; onClose: () => void }) {
  const here = view ? room.places.flatMap((p) => view.model.at(p)) : [];
  const jobs = room.places.includes("press") ? deck.jobs : [];
  return (
    <section className="stn-panel" aria-label={`${room.name} at ${deck.name}`}>
      <h4>{room.name} <span className="muted">· {deck.name}</span>
        <button type="button" className="chip stn-close" onClick={onClose} title="Close this room's list">Close</button></h4>
      <p className="muted">{room.places.map((p) => `The ${PLACE[p].name}`).join(", ") || "This room"}{room.places.length ? "." : ""} {room.places.length === 0 ? RULES.rest : ""}</p>
      {here.length ? (
        <ul>
          {here.map((w) => {
            const name = w.ghost ? NAMES[w.ghost] ?? ghostName(null) : "Nobody";
            const inner = (
              <>
                <span className="gx-face gx-idle" style={{ width: 26, height: 26 }} aria-hidden="true">{w.ghost ? <Badge id={w.ghost} size={26} /> : <span className="gx-mark">◇</span>}</span>
                <span><b>{w.title}</b> <span className="muted">{name} · {w.plain || w.word}</span></span>
                <span className="muted">{w.short}</span>
              </>
            );
            return <li key={w.key}>{w.open ? <a href={`#${w.open}`} title={`Open ${w.short || "it"}: ${w.rule.says}`}>{inner}</a> : <span className="l" title={w.rule.says}>{inner}</span>}</li>;
          })}
        </ul>
      ) : <p className="muted">Nothing is going on here now.</p>}
      {jobs.length > 0 && (
        <>
          <h4>Jobs that run here</h4>
          <ul>
            {jobs.map((j) => (
              <li key={j.id}><span className="l" title={`${j.title}: next run ${j.next_run ? new Date(j.next_run).toLocaleString() : "not set"}; last run ${j.last || "not yet"}`}>
                <span className="gx-face gx-idle" style={{ width: 26, height: 26 }} aria-hidden="true">{j.ghost && NAMES[j.ghost] ? <Badge id={j.ghost} size={26} /> : <Icon id="i-job" size={16} />}</span>
                <span><b>{j.title}</b> <span className="muted">{j.running ? "running now" : `last: ${j.last || "not yet"}`}</span></span>
                <span className="muted">{j.next_run ? `next ${clock(Date.parse(j.next_run))}` : "no next run"}</span>
              </span></li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

export function Station({ only, cos }: { only: Set<string>; cos: Map<string, OvCompany> }) {
  const feed = useFeed();
  const art = useArt();
  const views = useRef(new Map<string, DeckViewT>()).current;
  const [room, setRoom] = useState<{ slug: string; name: string; places: PlaceId[] } | null>(null);
  const [zoom, setZoom] = useState<Set<string>>(new Set());
  // the replay: the day's decks, and the moment shown
  const [replay, setReplay] = useState<Replay | "loading" | "error" | null>(null);
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);

  const live: StationData | null = useMemo(() => {
    if (!art || art === "error") return null;
    const d = art.mod.fromOverview(feed.doc, SAMPLE);
    // the read failed: every deck keeps what it last showed and stands still, and says so
    return feed.failed ? { ...d, decks: d.decks.map((k) => ({ ...k, state: k.state === "never" ? k.state : "down", words: k.words || "the board couldn't read the stores" })) } : d;
  }, [art, feed.doc, feed.failed]);
  // a replay of sample data is sample data too
  const shown = useMemo(() => (replay && typeof replay === "object" ? { ...replay.at(t), sample: SAMPLE } : live), [replay, t, live]);
  const decks = (shown?.decks ?? []).filter((d) => !only.size || only.has(d.slug));

  // play the replay: the day in REPLAY_MS, a step every quarter of a second (the decks walk between the steps themselves)
  useEffect(() => {
    if (!playing || !replay || typeof replay !== "object") return;
    const STEP = 250, by = ((replay.to - replay.from) / REPLAY_MS) * STEP;
    const timer = window.setInterval(() => setT((x) => { const next = Math.min(replay.to, x + by); if (next >= replay.to) setPlaying(false); return next; }), STEP);
    return () => window.clearInterval(timer);
  }, [playing, replay]);

  const showToday = () => {
    if (!feed.doc || !art || art === "error") return;
    setReplay("loading");
    api().shift().then((shift: ShiftDoc) => {
      const from = new Date(); from.setHours(0, 0, 0, 0);
      const r = art.mod.buildReplay(feed.doc!, shift, from.getTime(), Date.now(), (c) => ID_OF[c] ?? null);
      setReplay(r); setT(r.from); setPlaying(true);
    }, () => setReplay("error"));
  };

  if (art === "error") return <p className="muted" role="status">The station&apos;s drawing didn&apos;t arrive, so it can&apos;t be shown. The Command Center says the same in words.</p>;
  if (!art || !feed.tried) return <p className="muted" role="status">Reading every company…</p>;
  if (!shown?.known) return <p className="muted" role="status">{feed.failed ? "The board couldn't read the stores, and has nothing earlier to show. It tries again every 15 seconds." : "No company's store has been read yet, so the station has nobody to show."}</p>;
  const replaying = replay && typeof replay === "object";
  return (
    <section className="stn" aria-label="Station">
      <div className="stn-bar">
        {shown.sample && <span className="stn-sample" title={RULES.sample}>Sample data</span>}
        <span className={`stn-state${feed.failed ? " warn" : ""}`} title="When the lab's follower last read the stores, and whether this page could read it since">
          {replaying ? `Replay of today: ${clock(t)}` : feed.failed ? `Frozen: the board couldn't read the stores since ${clock(feed.failed)}. ${RULES.frozen}` : `Live · read ${ago(shown.read_at)} · updates every 15 seconds`}
        </span>
        {!replaying && <button type="button" className="chip" onClick={showToday} disabled={replay === "loading" || !!feed.failed}
          title="Show me today: the same picture, played back through today from the store's own events">{replay === "loading" ? "Reading today…" : "Show me today"}</button>}
        {replaying && <button type="button" className="chip" onClick={() => { setReplay(null); setPlaying(false); }} title="Back to the live station">Back to live</button>}
        {replay === "error" && <span className="stn-state warn">Today couldn&apos;t be read from the rooms.</span>}
      </div>
      {replaying && (
        <div className="stn-replay">
          <button type="button" className="chip" onClick={() => { if (t >= replay.to) setT(replay.from); setPlaying(!playing); }} title={playing ? "Pause the replay" : "Play the day"}>{playing ? "Pause" : "Play"}</button>
          <input type="range" min={replay.from} max={replay.to} step={60_000} value={t} onChange={(e) => { setPlaying(false); setT(Number(e.target.value)); }}
            aria-label="The moment of today shown" title="Drag through the day" list="stn-marks" />
          <datalist id="stn-marks">{replay.marks.map((m) => <option key={m} value={m} />)}</datalist>
          <span className="stn-time">{clock(t)}</span>
          <p>Played back from {replay.sessions} session{replay.sessions === 1 ? "" : "s"} and {replay.runs} scheduled run{replay.runs === 1 ? "" : "s"} today, as the store recorded them. A scheduled run shows for four minutes: the store keeps when it ran, not how long. Only the newest 30 sessions of each company are read.</p>
        </div>
      )}
      <div className={`stn-decks${decks.length > 1 ? " two" : ""}`}>
        {decks.map((deck) => {
          const co = cos.get(deck.slug);
          const view = views.get(deck.slug);
          return (
            <div key={deck.slug} className="stn-deck" style={{ ["--co" as string]: `var(--co-${co?.color ?? deck.color})` }}>
              <header className="stn-plate">
                <h3><span className="ov-co-dot" aria-hidden="true" />{deck.name}</h3>
                <span className={`stn-live${deck.state === "down" ? " down" : ""}`}>
                  {deck.state === "down" ? `Frozen: ${deck.words}` : deck.state === "never" ? "Its store hasn't been read yet" : `${deck.work.filter((w) => w.rule.look === "run").length} at work · ${deck.work.filter((w) => w.rule.look === "ask").length} waiting for you · ${deck.crew.length} ghosts`}
                </span>
                <button type="button" className="chip stn-zoom" aria-pressed={zoom.has(deck.slug)}
                  onClick={() => setZoom((z) => { const n = new Set(z); n.has(deck.slug) ? n.delete(deck.slug) : n.add(deck.slug); return n; })}
                  title={zoom.has(deck.slug) ? "Show the whole deck" : "Zoom in on this deck: scroll it sideways on a narrow screen"}>{zoom.has(deck.slug) ? "Whole deck" : "Zoom"}</button>
              </header>
              <div className={`stn-view${zoom.has(deck.slug) ? " zoom" : ""}`}>
                <DeckMount art={art} deck={deck} views={views} onRoom={setRoom} />
                {deck.state === "down" && <p className="stn-frozen" role="status">{deck.name}&apos;s store isn&apos;t answering: this deck stands still as it last was. {deck.words}</p>}
                {shown.sample && <span className="stn-sample stn-sampletag" title={RULES.sample}>Sample data</span>}
              </div>
              {room?.slug === deck.slug && <Panel room={room} deck={deck} view={view} onClose={() => setRoom(null)} />}
              <Strip deck={deck} />
            </div>
          );
        })}
      </div>
    </section>
  );
}

// One ticket's page (the approved direction A): its own address, #c/<company>/s/<session>, that every
// bromigOS surface uses for it. It replaces the room instead of sitting over it, so nothing busy
// is behind it, and it can be linked, reloaded and shared. In order: the summary (what this is, what
// changed, why it matters, where it stands, what we need; first its purpose line with the stage, when the
// store words it), the decision with its choices (the store's card: why you, what was checked and
// the ghost's pick, marked on its button), what it looks like
// (renders, when the run stored any), the change, the checks, the reviewer's notes rewritten as
// points, what happened; beside them the ghost, the attachments, the facts and the raw details.
// Every text is the follower's person-facing reading (shift.story); none is the ledger's phrase.
import { Fragment, useState } from "react";
import { CardParts, PurposeFull } from "@/components/AskCard";
import { Choices } from "@/components/Choices";
import { sendChoice } from "@/lib/act";
import { Icon } from "@/components/ui";
import type { ShiftRoom, ShiftRow } from "@/lib/api/types";
import { CoChip, Face, proofOnce, roleOf } from "./Room";

type Point = ShiftRow["points"][number];
const POINT_WORD: Record<Point["status"], string> = { fixed: "Fixed", new: "New", still_open: "Still open", passed: "Passed", open: "Open" };
const POINT_HINT: Record<Point["status"], string> = {
  fixed: "Fixed: the reviewer says this is now right",
  new: "New: found in this review, still to fix",
  still_open: "Still open: found in an earlier review and not fixed yet",
  passed: "Passed: the reviewer checked this and it holds",
  open: "Open: the reviewer asks for this",
};
const SEV_WORD: Record<Exclude<Point["severity"], "">, string> = { blocking: "Blocking", should: "Should", nit: "Nit" };
const SEV_HINT: Record<Exclude<Point["severity"], "">, string> = {
  blocking: "Blocking: how serious it is. The change can't merge until this is fixed",
  should: "Should: how serious it is. Worth fixing, but it doesn't hold the change back",
  nit: "Nit: how serious it is. A small thing, take it or leave it",
};
const DONE_POINT: Point["status"][] = ["fixed", "passed"];
const clock = (iso: string | null) => (iso ? new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false }) : "");
const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit", hour12: false }) : "");
const size = (b: number | null) => (b === null ? "" : b < 1024 ? `${b} B` : b < 1048576 ? `${Math.round(b / 1024)} KB` : `${(b / 1048576).toFixed(1)} MB`);
/** Stop is usable when the store offers it (available here or elsewhere) and names where it is done,
 *  on a ticket that is still going. Decided from the store's control state and destination only: a
 *  ticket's issue link says nothing about whether it can be stopped. */
export const stopOffered = (row: ShiftRow) =>
  row.lane !== "finished" && (row.stop.state === "available" || row.stop.state === "elsewhere") && !!row.stop.place;
const LANE_CHIP: Record<ShiftRow["lane"], [string, string]> = {
  needs_you: ["Needs you", "amb"], working: ["At work", "ok"], waiting: ["Waiting", ""], finished: ["Finished", "ok"],
};

function Section({ title, count, hint, children, label }: { title: string; count?: string; hint: string; children: React.ReactNode; label?: string }) {
  return (
    <section className="gx-card tp-sec" aria-label={label ?? title} title={hint}>
      <h3 className="tp-h">
        <span>{title}</span>
        {count && <span className="tp-n mono">{count}</span>}
      </h3>
      {children}
    </section>
  );
}

export function SessionPage({ room, row, canAct, seq }: { room: ShiftRoom; row: ShiftRow; canAct: boolean; seq: string }) {
  const [copied, setCopied] = useState(false);
  const title = row.plain_title || row.title;
  const ref = (row.change.issue ?? row.change.pr)?.display ?? "";
  const repo = ref.includes("#") ? ref.split("#")[0] : "";
  const asked = row.timeline[0]?.at ?? null;
  const address = `#c/${room.tenant}/s/${row.short || row.id}`;
  const [chip, tone] = LANE_CHIP[row.lane];
  const c = row.counts;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(`${location.origin}${location.pathname}${address}`);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };
  const openPoints = row.points.filter((p) => !DONE_POINT.includes(p.status));
  const changed = row.change.what ? `${row.change.what.replace(/\.$/, "")}.${row.change.why ? ` ${row.change.why.replace(/\.$/, "")}.` : ""}` : "";
  return (
    <section className="page room gx tp" aria-label={title}>
      <nav className="tp-crumbs">
        <a href={`#c/${room.tenant}`} title="Back to the company room (Esc)">
          ← {room.tenant} · the room
        </a>
        <span className="mono muted" title="This ticket's address: the same on every bromigOS surface">{address.slice(1)}{seq ? `/event/${seq}` : ""}</span>
        <button type="button" className={`gx-ib tp-copy${copied ? " on" : ""}`} onClick={() => void copy()} aria-label={copied ? "Link copied" : "Copy link"}
          title={copied ? "Copied: this page's address is on your clipboard" : "Copy link: this page's address, to send it to someone on the lab's network"}>
          <Icon id="i-copy" size={16} />
        </button>
        {copied && <span className="small tp-copied" role="status">Copied</span>}
      </nav>
      <header className="tp-hero">
        <Face ghost={row.ghost} lane={row.lane} size={56} />
        <div className="tp-hero-text">
          <h2 className="tp-title">{title}</h2>
          <p className="small muted tp-meta">
            {row.ghost ? <span title={roleOf(row.ghost) ? `${row.ghost}, ${roleOf(row.ghost)}` : row.ghost}>{row.ghost}{roleOf(row.ghost) ? `, ${roleOf(row.ghost)}` : ""}</span> : <span>Your session</span>}
            <CoChip co={room.tenant} />
            {repo && <span title="The repository the work is in">{repo}</span>}
            {asked && <span title={new Date(asked).toLocaleString()}>asked {when(asked)}</span>}
            <span className={`tp-chip tp-${tone}`} title={`Where it is: ${chip}`}>{chip}</span>
          </p>
        </div>
      </header>
      <div className="tp-layout">
        <div className="tp-main">
          <Section title="Summary" label="Summary" hint="What this is, what changed, why it matters, where it stands and what's needed, in plain words">
            <dl className="tp-sum">
              {row.purpose && (<><dt title="What it's for, where it is and how far it got, in the store's few words">Purpose</dt><dd><PurposeFull p={row.purpose} /></dd></>)}
              {row.what && (<><dt>What this is</dt><dd>{row.what}</dd></>)}
              {changed && (<><dt>What changed</dt><dd>{changed}</dd></>)}
              {row.why && (<><dt>Why it matters</dt><dd>{row.why}</dd></>)}
              <dt>Where it stands</dt>
              <dd>{row.plain || row.phrase || "No word yet."}</dd>
              <dt>What we need</dt>
              <dd>{row.ask ? "Your call on how to go on: the choices are below." : row.lane === "needs_you" ? "An answer to the ghost's question." : "Nothing from you."}</dd>
              {row.change.done_means && (<><dt>Done means</dt><dd>{row.change.done_means}</dd></>)}
            </dl>
            {!row.what && !changed && <p className="small muted">This ticket has no “what this is” of its own yet: the title says it.</p>}
          </Section>
          {row.ask && (
            <section className="gx-card gx-decision tp-ask" aria-label="Your decision">
              {/* the store's card under the question: Where it stands above already says what it is */}
              {row.card && row.ask.question && <p className="ch-q tp-q">{row.ask.question}</p>}
              {row.card && <CardParts card={row.card} what={false} />}
              <Choices ask={row.ask} canAct={canAct} big chose={row.choice} pick={row.card?.pick?.choice} question={!row.card}
                onChoose={(c, note) => sendChoice({ company: room.tenant, session: row.id }, c, note)} />
            </section>
          )}
          {row.files.some((f) => f.kind === "render" || f.kind === "screenshot") && (
            <Section title="What it looks like" hint="The renders and screenshots the ghost's run stored">
              <ul className="tp-files">
                {row.files.filter((f) => f.kind === "render" || f.kind === "screenshot").map((f) => (
                  <li key={f.name} className="tp-file" title={`${f.name}: a ${f.kind} the run stored`}>
                    <Icon id="i-photos" size={16} /> {f.name}
                  </li>
                ))}
              </ul>
            </Section>
          )}
          <Section title="The change" hint="What changed, in plain words, with a link to the change itself: its pull request, or its branch until one opens">
            {row.change.decisions.length > 0 ? (
              <ul className="tp-list">
                {row.change.decisions.map((d, i) => (
                  <li key={i} title={d.why ? `Why: ${d.why}` : d.what}>
                    {d.what}{d.why && <span className="muted"> Why: {d.why}</span>}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="small muted">The ghost recorded no decisions of its own for this change.</p>
            )}
            <p className="small tp-links">
              {row.change.pr ? (
                row.change.pr.url ? <a href={row.change.pr.url} target="_blank" rel="noreferrer noopener" title={`The pull request ${row.change.pr.display}: open it`}>Pull request {row.change.pr.display} ↗</a>
                  : <span>Pull request {row.change.pr.display}</span>
              ) : (
                <>
                  {row.change.branch?.url && (
                    <a href={row.change.branch.url} target="_blank" rel="noreferrer noopener" title={`The change on its branch ${row.change.branch.display}: compare it with the main line`}>
                      The change on its branch ↗
                    </a>
                  )}
                  <span className="muted">No pull request yet: it opens once a review passes.</span>
                </>
              )}
              {row.change.issue?.url && <a href={row.change.issue.url} target="_blank" rel="noreferrer noopener" title={`The ticket ${row.change.issue.display}: open it`}>Ticket {row.change.issue.display} ↗</a>}
            </p>
          </Section>
          <Section title="Checks" count={row.checks.length ? `${row.checks.filter((x) => x.ok).length} of ${row.checks.length} passed` : undefined}
            hint="The checks the run's receipt recorded: what failed first">
            {row.checks.length ? (
              <ul className="tp-checks">
                {row.checks.map((x, i) => (
                  <li key={i}>
                    <span className={`tp-mark ${x.ok ? "ok" : "bad"}`} aria-label={x.ok ? "passed" : "failed"}>{x.ok ? "✓" : "✕"}</span>
                    {x.name}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="small muted">No checks recorded for this run yet.</p>
            )}
          </Section>
          {row.points.length > 0 && (
            <Section title="The reviewer's notes" count={row.verdict ? `review ${row.verdict.round ?? ""} · ${row.verdict.word}` : undefined}
              hint="The last review's points, rewritten from the reviewer's notes: still open first">
              <ul className="tp-points">
                {[...openPoints, ...row.points.filter((p) => DONE_POINT.includes(p.status))].map((p, i) => (
                  <li key={i}>
                    <span className="tp-chips">
                      <span className={`tp-st tp-${p.status}`} title={POINT_HINT[p.status]}>{POINT_WORD[p.status]}</span>
                      {p.severity && <span className={`tp-sev tp-sev-${p.severity}`} title={SEV_HINT[p.severity]}>{SEV_WORD[p.severity]}</span>}
                    </span>
                    <span>{p.text}{p.where && <span className="mono muted tp-where" title="Where in the change"> {p.where}</span>}</span>
                  </li>
                ))}
              </ul>
              {row.verdict?.url && <a className="small" href={row.verdict.url} target="_blank" rel="noreferrer noopener" title="The reviewer's own words, in its run">The reviewer's own words ↗</a>}
            </Section>
          )}
          <Section title="What happened" count={c.tries ? `${c.tries} tr${c.tries === 1 ? "y" : "ies"} · ${c.reviews} review${c.reviews === 1 ? "" : "s"}` : undefined}
            hint="What happened, oldest first, in plain words">
            {row.timeline.length ? (
              <ol className="tp-tl">
                {row.timeline.map((t, i) => (
                  <li key={i}>
                    <span className="mono muted" title={t.at ? new Date(t.at).toLocaleString() : ""}>{clock(t.at)}</span>
                    <span className={`tp-dot tp-${t.tone || "plain"}`} aria-hidden="true" />
                    <span>{t.text}</span>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="small muted">Nothing recorded yet.</p>
            )}
          </Section>
        </div>
        <div className="tp-side" role="group" aria-label="The ghost, attachments and facts">
          <Section title={row.ghost ? `Talk to ${row.ghost}` : "Talk to the ghost"} hint="Ask the ghost a question, or steer its next try">
            <p className="small muted">
              Asking and steering from the board come with acting sign-in. Until then, tell VECTOR on your phone or desktop: he passes it on.
            </p>
            {row.places.filter((p) => p.open).length > 0 && (
              <p className="chips">
                {row.places.filter((p) => p.open).map((p) => (
                  <a key={p.label} className="chip" href={p.open!} target="_blank" rel="noreferrer noopener" title={`Open it in ${p.label}`}>{p.label} ↗</a>
                ))}
              </p>
            )}
          </Section>
          {stopOffered(row) && (
            <Section title="Stop" label="Stop" hint={`What Stop does, and where you do it: ${row.stop.place}`}>
              <p className="small tp-stop">
                Stop ends {row.ghost || "the ghost"}'s run now. Its work goes to the checks and the reviewer, and the ticket doesn't start again by itself.
              </p>
              {row.stop.say && <p className="small muted">{row.stop.say}</p>}
              {row.stop.open && (
                <p className="chips">
                  <a className="chip" href={row.stop.open} target="_blank" rel="noreferrer noopener" title={`Stop it in ${row.stop.place}: open where it stops`}>
                    Stop it in {row.stop.place} ↗
                  </a>
                </p>
              )}
            </Section>
          )}
          <Section title="Attachments" count={row.files.length ? String(row.files.length) : undefined} hint="Files the ghost's runs stored: renders, logs and others">
            {row.files.length ? (
              <ul className="tp-files">
                {row.files.map((f) => (
                  <li key={f.name} className="tp-file" title={`${f.name}: ${f.kind || "a file"}${f.bytes !== null ? `, ${size(f.bytes)}` : ""}`}>
                    <Icon id={f.kind === "log" ? "i-logs" : f.kind === "render" || f.kind === "screenshot" ? "i-photos" : "i-documents"} size={16} />
                    <span>{f.name}</span>
                    <span className="muted small">{[f.kind, size(f.bytes)].filter(Boolean).join(" · ")}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="small muted">No files stored for this ticket.</p>
            )}
          </Section>
          <Section title="Facts" hint="The ticket's numbers">
            <dl className="tp-facts small">
              {row.change.issue && (<><dt>Ticket</dt><dd>{row.change.issue.display}</dd></>)}
              <dt>Tries</dt><dd>{c.tries}</dd>
              <dt>Reviews</dt><dd title="The same count, in the same words, as the card and the summary">{row.said || "None yet"}</dd>
              {proofOnce(row.proof).length > 0 && (<><dt>Proof</dt><dd>{proofOnce(row.proof).map((p) => p.label).join(" · ")}</dd></>)}
              {row.editions.map((e, i) => (
                <Fragment key={i}>
                  <dt>{i === 0 ? "Editions" : ""}</dt>
                  <dd title="A sealed proof edition: its items go only to the people it was cut for. The board sees what it is, never its items, its audience or a link">
                    Edition {e.number ?? "?"} · {e.items} item{e.items === 1 ? "" : "s"}{e.sealed_at ? ` · sealed ${when(e.sealed_at)}` : ""}
                    {e.published ? " · a read-only copy is out" : ""}{e.note ? ` · ${e.note}` : ""}
                  </dd>
                </Fragment>
              ))}
              <dt>Id</dt><dd className="mono">{row.short}</dd>
            </dl>
          </Section>
          <details className="gx-card tp-details">
            <summary title="The store's own record: attempts, links, the last event and the top finding">Details</summary>
            {row.finding && <p className="small"><b>{row.finding.verb}</b>{row.finding.who ? ` · ${row.finding.who}` : ""}: {row.finding.text}</p>}
            {row.attempts.map((a, i) => (
              <p key={i} className="small muted">attempt {i + 1}: {a.mode || "run"}{a.engine ? ` · ${a.engine}` : ""}{a.outcome ? ` · ${a.outcome.replace(/_/g, " ")}` : " · running"}</p>
            ))}
            <p className="small muted">On a desktop: <code>bromigos shift open {row.route}{seq ? `/event/${seq}` : ""}</code></p>
          </details>
        </div>
      </div>
    </section>
  );
}

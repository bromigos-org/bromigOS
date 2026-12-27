// The chain: how a mail led to work (docs/shift.md, "Mail"). One row of steps, left to right, in
// the store's order: the mail itself, then the ticket it was filed as, the session a ghost worked
// it in, its pull request and how it ended. Each step is a link where the store gave an address:
// the ticket in the company's tracker, the session's own page on the board, the pull request on
// GitHub. A mail that led to no work yet shows the mail alone, and says so.
import type { OvChainStep } from "@/lib/api/types";
import { Icon } from "@/components/ui";
import { routeHash } from "@/lib/routes";

const ENDS: Record<Extract<OvChainStep, { kind: "result" }>["state"], { words: string; tone: string }> = {
  open: { words: "Open", tone: "" },
  started: { words: "Started", tone: "" },
  merged: { words: "Merged", tone: "lit" },
  live: { words: "Live", tone: "lit" },
  closed: { words: "Closed", tone: "" },
  dropped: { words: "Dropped", tone: "amber" },
  failed: { words: "Failed", tone: "red" },
};

function Step({ s, company }: { s: OvChainStep; company: string }) {
  if (s.kind === "ticket") {
    const hint = `The ticket this mail was filed as: ${s.ref}${s.title ? `, ${s.title}` : ""}${s.url ? ". Opens it in the company's tracker" : ""}`;
    const body = <><Icon id="i-job" size={16} /> <b>{s.ref}</b>{s.title && <span className="ch-title">{s.title}</span>}</>;
    return s.url ? <a className="ch-step ch-ticket" href={s.url} target="_blank" rel="noreferrer" title={hint}>{body}</a>
      : <span className="ch-step ch-ticket" title={hint}>{body}</span>;
  }
  if (s.kind === "session") {
    const hint = `The ghost's session on it: ${s.short_id ?? "a session"}${s.title ? `, ${s.title}` : ""}${s.open ? ". Opens its page" : ""}`;
    const body = <><Icon id="i-run" size={16} /> <b>{s.short_id ?? "Session"}</b>{s.title && <span className="ch-title">{s.title}</span>}</>;
    const href = s.open && s.open.startsWith(`/c/${company}/`) ? routeHash(s.open) : null;
    return href ? <a className="ch-step ch-session" href={href} title={hint}>{body}</a> : <span className="ch-step ch-session" title={hint}>{body}</span>;
  }
  if (s.kind === "pull") {
    const hint = `Its pull request: ${s.repo}#${s.number}${s.title ? `, ${s.title}` : ""}${s.url ? ". Opens it on GitHub" : ""}`;
    const body = <><Icon id="i-chip" size={16} /> <b>{s.repo}#{s.number}</b></>;
    return s.url ? <a className="ch-step ch-pull" href={s.url} target="_blank" rel="noreferrer" title={hint}>{body}</a>
      : <span className="ch-step ch-pull" title={hint}>{body}</span>;
  }
  const end = ENDS[s.state];
  return <span className={`ch-step ch-result chip ${end.tone}`} title={`How the work ended up: ${end.words.toLowerCase()}`}>{end.words}</span>;
}

/** The mail, then every step of the work it led to. `link` is the mail's Gmail address, when the store gave one. */
export function Chain({ steps, company, link }: { steps: OvChainStep[]; company: string; link?: string | null }) {
  const mail = <><Icon id="i-channel" size={16} /> <b>Mail</b></>;
  return (
    <ol className="ch" aria-label={steps.length ? "From this mail to the work it led to" : "This mail led to no work yet"}>
      <li>
        {link ? <a className="ch-step ch-mail" href={link} target="_blank" rel="noreferrer" title="The mail's thread: opens it in Gmail">{mail}</a>
          : <span className="ch-step ch-mail" title="The mail's thread, in the company's mailbox">{mail}</span>}
      </li>
      {steps.map((s, i) => (
        <li key={i}><span className="ch-arrow" aria-hidden="true">→</span><Step s={s} company={company} /></li>
      ))}
      {!steps.length && <li className="muted small ch-none">no work from it yet</li>}
    </ol>
  );
}

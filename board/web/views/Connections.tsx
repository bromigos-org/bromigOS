// What each company has connected for its agents, and how each stands (#room/connections, the
// Shift place's Accounts tab): from the same answer of the lab follower (GET /api/overview, its
// `connections`, read from each session store's service port). One section a company, with what
// needs the owner first; one card for everything its agents can use, connected or not. A card
// that needs the owner carries its action: Google's Connect (or Sign in again) starts the sign-in
// at the lab's connections receiver under the owner's own sign-in (POST /api/shift/connect); a
// card the board can't act on yet opens what it takes.
import { useState } from "react";
import type { OvCompany, OvConnection, OvConnections } from "@/lib/api/types";
import { Capped } from "@/components/More";
import { Icon } from "@/components/ui";
import { Pill, PillLink } from "@/components/ghost";
import { startConnect } from "@/lib/connect";
import { sendChoice } from "@/lib/act";

const MIN = 60_000, HOUR = 60 * MIN, DAY = 24 * HOUR;
/** Cards shown before "Show N more", per company: what needs the owner always comes first. */
const CAP = 6;

/** One icon a group (DESIGN.md §5: one icon by job), and the words its hover hint opens with. */
const GROUP: Record<OvConnection["group"], { icon: string; words: string }> = {
  workspace: { icon: "i-documents", words: "Workspace: calendar, documents and calls' notes" },
  mail: { icon: "i-channel", words: "Mail" },
  tracker: { icon: "i-job", words: "The tracker: tickets" },
  code: { icon: "i-chip", words: "Code: repositories" },
  models: { icon: "i-models", words: "Models: the accounts the ghosts think with" },
  tools: { icon: "i-module", words: "The business's own tools" },
  budgets: { icon: "i-gauge", words: "Making things: budgets and switches" },
  social: { icon: "i-cast", words: "Social and publishing" },
};

/** A state in plain words, its chip's tone, and its icon. */
const STATE: Record<OvConnection["state"], { words: string; tone: "lit" | "amber" | "red" | ""; icon: string }> = {
  connected: { words: "Connected", tone: "lit", icon: "i-signin" },
  not_connected: { words: "Not connected", tone: "amber", icon: "i-offline" },
  needs_signin: { words: "Needs signing in again", tone: "red", icon: "i-signin" },
  refused: { words: "Refused", tone: "red", icon: "i-alert" },
  expiring: { words: "Expires soon", tone: "amber", icon: "i-snooze" },
  not_available: { words: "Not available yet", tone: "", icon: "i-pin" },
  on: { words: "On", tone: "lit", icon: "i-run" },
  off: { words: "Off", tone: "", icon: "i-pause" },
  stopped: { words: "Stopped", tone: "red", icon: "i-stop" },
  benched: { words: "Benched", tone: "amber", icon: "i-snooze" },
};

const HOW: Record<OvConnection["connect"], string> = {
  oauth: "Connected by a founder signing in once",
  token: "Connected by storing its key or token once",
  settings: "A founder's setting",
  lab: "Made by the lab",
  later: "Not available yet: it needs a decision or a change first",
};

/** What each permission means, for its chip's hover hint. */
const MAY: Record<string, { word: string; hint: string }> = {
  read: { word: "read", hint: "The agents may read from it" },
  write: { word: "write", hint: "The agents may write to it: create and change things inside the business" },
  act: { word: "act", hint: "The agents may make things through it, within the business's budget and switches" },
};

/** What needs the owner, so it comes first and carries its action. */
const NEEDS: OvConnection["state"][] = ["needs_signin", "refused", "not_connected", "expiring"];

/** The one rule for a card that needs the owner: counted in the company's chip, first in its list,
 *  outlined, and carrying its action. Email needs a decision first (what the lab may read). */
export const needsYou = (e: OvConnection): boolean => NEEDS.includes(e.state) || (e.id === "mail" && e.state === "not_available");

/** Email's decision, as choices on its card: the owner's direction to VECTOR, in fixed words (no
 *  engine route records it yet; the lead files it). */
const MAIL: { id: string; label: string; does: string }[] = [
  { id: "mail_everything", label: "Read everything", does: "The agents may read everything in the company inbox; sending only while the outward switch is on" },
  { id: "mail_labels", label: "Only labels I pick", does: "The agents may read only the Gmail labels you pick; VECTOR asks you which" },
  { id: "mail_not_now", label: "Not now", does: "Leave the company inbox unconnected; VECTOR asks again later" },
];

export function ago(iso: string | null, now: number): string {
  if (!iso) return "never";
  const d = Math.max(0, now - Date.parse(iso));
  if (d < HOUR) return `${Math.max(1, Math.round(d / MIN))} min ago`;
  if (d < DAY) return `${Math.round(d / HOUR)} h ago`;
  return `${Math.round(d / DAY)} days ago`;
}

export function until(iso: string | null, now: number): string {
  if (!iso) return "";
  const d = Date.parse(iso) - now;
  if (d <= 0) return "now";
  if (d < HOUR) return `in ${Math.max(1, Math.round(d / MIN))} min`;
  if (d < DAY) return `in ${Math.round(d / HOUR)} h`;
  return `in ${Math.round(d / DAY)} days`;
}

/** A sentence's first sentence: the rest is in the hover hint. */
const first = (text: string) => text.match(/^.*?\.(?=\s|$)/)?.[0] ?? text;

/** The one useful fact under the name, never the state again: as whom, use, budget, what it takes. */
export function line(e: OvConnection, now: number, nameOf: (slug: string) => string = (s) => s): string {
  if (e.state === "benched" && e.usage) return `Back ${until(e.usage.until ?? e.usage.resets_at, now)} · ${e.usage.used_pct ?? "?"}% used`;
  if (e.budget) return `${e.budget.spent ?? "?"} of ${e.budget.budget ?? "?"} ${e.budget.unit ?? ""} this ${e.budget.period ?? "period"}`;
  if (e.switches) return `Making things ${e.switches.acts} · posting outside ${e.switches.outward}${e.switches.stop ? " · everything stopped" : ""}`;
  if (e.state === "needs_signin" || e.state === "refused")
    return `Refused ${ago(e.last_refused, now)}${e.refused_reason ? ` (${e.refused_reason.replace(/_/g, " ")})` : ""}${e.as_whom ? ` · was ${e.as_whom}` : ""}`;
  if (e.borrowed_from) return `Borrowed from ${nameOf(e.borrowed_from)}`;
  const bits = [e.as_whom && `As ${e.as_whom}`, e.usage?.used_pct != null && `${e.usage.used_pct}% used this window`,
    e.last_ok && `Used ${ago(e.last_ok, now)}`, e.expires_at && e.state === "expiring" && `Expires ${until(e.expires_at, now)}`].filter(Boolean);
  if (bits.length) return bits.join(" · ");
  // what it takes: in the line where nothing else can be pressed (mail, social, Google); behind
  // "What it takes" where it can
  if (e.needs && (e.connect === "later" || e.id === "google") && e.state !== "connected" && e.state !== "on") return first(e.needs);
  return e.state === "connected" ? "" : first(e.about ?? "");
}

/** The card's hover hint: every fact, in words. */
export function hint(e: OvConnection, co: string, now: number): string {
  const parts = [
    `${e.name} at ${co}: ${STATE[e.state].words.toLowerCase()}`,
    e.as_whom && `as ${e.as_whom}`,
    e.since && `since ${new Date(e.since).toLocaleDateString()}`,
    e.may.length ? `may ${e.may.map((m) => MAY[m].word).join(", ")}${e.outward ? ", and post outside the business" : ""}` : "",
    e.last_ok && `last worked ${ago(e.last_ok, now)}`,
    e.last_refused && `last refused ${ago(e.last_refused, now)}${e.refused_reason ? ` (${e.refused_reason.replace(/_/g, " ")})` : ""}`,
    e.expires_at && `expires ${until(e.expires_at, now)}`,
    e.customer_data === "not_marked" && "what holds customers' material isn't named yet",
    e.host && `at ${e.host}`,
    HOW[e.connect],
  ].filter(Boolean);
  return `${parts.join(" · ")}.${e.about ? ` ${e.about}` : ""}${e.needs && e.state !== "connected" ? ` What it takes: ${e.needs}` : ""}`;
}

type Step = { kind: "ask" } | { kind: "busy"; words: string } | { kind: "open"; url: string; words: string } | { kind: "failed"; words: string };

/** Google's Connect on its card: the customer-data question first (never skipped), then the lab's
 *  receiver starts the sign-in under the owner's own sign-in and answers Google's page to open. */
function GoogleConnect({ e, slug, co, canAct, actWhy }: { e: OvConnection; slug: string; co: string; canAct: boolean; actWhy: string }) {
  const [step, setStep] = useState<Step | null>(null);
  const [ids, setIds] = useState("");
  const label = e.state === "needs_signin" || e.state === "refused" ? "Sign in again" : "Connect";
  const go = async (customer: Record<string, unknown>) => {
    setStep({ kind: "busy", words: "Asking the lab to start Google's sign-in…" });
    try {
      const got = await startConnect(slug, customer);
      setStep({ kind: "open", url: got.url, words: got.words });
    } catch (err) {
      setStep({ kind: "failed", words: err instanceof Error ? err.message : "The lab didn't start it." });
    }
  };
  if (!canAct) {
    return (
      <p className="small cn-how" title={actWhy || "The board can't act for this company"}>
        <Icon id="i-signin" size={16} /> {label} from a computer on your lab&apos;s network: <code>bromigos connect google --company {slug}</code>
      </p>
    );
  }
  if (step === null) {
    return (
      <Pill kind="primary" small icon="i-signin" className="cn-act" onClick={() => setStep({ kind: "ask" })}
        hint={`${label}: sign in once with ${co}'s Google account; the lab keeps the sign-in, and every screen shows it`}>
        {label}
      </Pill>
    );
  }
  if (step.kind === "ask") {
    const list = ids.split(/[\s,]+/).filter(Boolean);
    return (
      <div className="cn-ask" role="group" aria-label="Customers' material">
        <p className="small">Which folders, drives or calendars hold customers&apos; material? They will not be read.</p>
        <Pill small className="cn-act" onClick={() => go({ none: true })} hint="Nothing in this Workspace holds customers' material">
          None of them
        </Pill>
        <label className="small cn-ids" title="Folder ids from their Drive addresses, one or more, separated by spaces">
          Folder ids
          <input value={ids} onChange={(ev) => setIds(ev.target.value)} placeholder="1AbC… 1DeF…" />
        </label>
        <Pill small className="cn-act" disabled={!list.length} onClick={() => go({ folders: list })}
          hint="These folders hold customers' material: the lab will never read them">
          These hold it
        </Pill>
        <Pill small kind="quiet" className="cn-act" onClick={() => setStep(null)} hint="Don't connect now">Cancel</Pill>
      </div>
    );
  }
  if (step.kind === "busy") return <p className="small muted" role="status">{step.words}</p>;
  if (step.kind === "failed") {
    return (
      <p className="small warn" role="alert">
        {step.words}{" "}
        <Pill small kind="quiet" className="cn-act" onClick={() => setStep(null)} hint="Start the Connect again">Try again</Pill>
      </p>
    );
  }
  return (
    <div className="cn-ask" role="status">
      <p className="small">{step.words}</p>
      <PillLink kind="primary" small icon="i-open" className="cn-act" href={step.url} target="_blank" rel="noreferrer noopener"
        hint="Google's own page: choose the company's account and allow every permission. It sends you back to your lab, which keeps the sign-in">
        Open Google&apos;s sign-in
      </PillLink>
    </div>
  );
}

/** Email's decision on its card: three choices, sent under the owner's own sign-in. */
function MailDecision({ slug, canAct, actWhy }: { slug: string; canAct: boolean; actWhy: string }) {
  const [said, setSaid] = useState<{ ok: boolean; words: string } | null>(null);
  const [busy, setBusy] = useState(false);
  if (!canAct) return <p className="small muted" title={actWhy || "The board can't act for this company"}>Decide it in BRODEC: tell VECTOR what the agents may read from the inbox.</p>;
  if (said?.ok) return <p className="small" role="status">Recorded: {said.words}</p>;
  const pick = async (c: (typeof MAIL)[number]) => {
    setBusy(true);
    try {
      const words = await sendChoice({ company: slug, account: "mail" }, { id: c.id, kind: "answer", label: c.label, does: c.does, direction: c.label }, "");
      setSaid({ ok: true, words });
    } catch (err) {
      setSaid({ ok: false, words: err instanceof Error ? err.message : "It wasn't sent." });
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="cn-ask" role="group" aria-label="What the agents may read from the inbox">
      <p className="small">What may the agents read from the company inbox?</p>
      <span className="cn-choices">
        {MAIL.map((c) => (
          <Pill key={c.id} small className="cn-act" disabled={busy} onClick={() => pick(c)} hint={`${c.label}: ${c.does}. It goes to VECTOR as your decision`}>
            {c.label}
          </Pill>
        ))}
      </span>
      {said && !said.ok && <p className="small warn" role="alert">{said.words}</p>}
    </div>
  );
}

/** A card the board can't act on yet: one plain button that opens what it takes. */
function WhatItTakes({ e }: { e: OvConnection }) {
  const [open, setOpen] = useState(false);
  if (!e.needs) return null;
  return (
    <>
      <Pill small icon="i-chev" className="cn-act" aria-expanded={open} onClick={() => setOpen((o) => !o)}
        hint={open ? "Hide what it takes" : `What it takes to connect ${e.name}, step by step`}>
        {open ? "Hide" : "What it takes"}
      </Pill>
      {open && <p className="small cn-needs">{e.needs}</p>}
    </>
  );
}

function Card({ e, co, slug, now, nameOf, canAct, actWhy }: {
  e: OvConnection; co: string; slug: string; now: number; nameOf: (slug: string) => string; canAct: boolean; actWhy: string;
}) {
  const st = STATE[e.state];
  const g = GROUP[e.group];
  const needs = needsYou(e);
  // Email's decision is its body: the question, not the fact again
  const fact = e.id === "mail" && needs ? null : line(e, now, nameOf);
  return (
    <li className={`gx-card cn-card cn-${e.state}${needs ? " cn-needs-you" : ""}`} title={hint(e, co, now)}>
      <span className="cn-head">
        <span className="cn-icon" title={g.words} aria-hidden="true"><Icon id={g.icon} size={20} /></span>
        <b className="cn-name">{e.name}</b>
      </span>
      <span className={`chip ${st.tone} cn-state`} title={`${st.words}. ${HOW[e.connect]}`}>
        <Icon id={st.icon} size={16} /> {e.id === "mail" ? "Needs your decision" : st.words}
      </span>
      {fact && <span className="small cn-line">{fact}</span>}
      {(e.may.length > 0 || e.outward || e.customer_data === "not_marked") && (
        <span className="cn-may" aria-label="What it may do">
          {e.may.map((m) => <span key={m} className="cn-tag" title={MAY[m].hint}>{MAY[m].word}</span>)}
          {e.outward && <span className="cn-tag amber" title="It can post publicly and reach people outside the business: it does so only while the outward switch is on">can post publicly</span>}
          {e.customer_data === "not_marked" && <span className="cn-tag amber" title="What holds customers' material isn't named yet: the Connect asks first, and the lab never reads it">customers&apos; data not named</span>}
        </span>
      )}
      {e.id === "google" && needs && <GoogleConnect e={e} slug={slug} co={co} canAct={canAct} actWhy={actWhy} />}
      {e.id === "mail" && needs && <MailDecision slug={slug} canAct={canAct} actWhy={actWhy} />}
      {e.id !== "google" && e.id !== "mail" && needs && e.connect !== "later" && <WhatItTakes e={e} />}
    </li>
  );
}

/** Every company's connections: a section each, what needs the owner first, capped as the room's lists are. */
export function Connections({ rows, cos, now, canAct, actWhy, actCompanies }: {
  rows: OvConnections[]; cos: Map<string, OvCompany>; now: number; canAct: boolean; actWhy: string; actCompanies: string[];
}) {
  if (!rows.length) {
    return (
      <p className="muted" role="status" title="The lab's session store answers each company's connections once its account broker reports them">
        No company&apos;s connections have reached the board yet. They appear once the lab&apos;s account broker reports them, within a few minutes.
      </p>
    );
  }
  const nameOf = (slug: string) => cos.get(slug)?.name ?? slug;
  const order = (e: OvConnection) => (needsYou(e) ? 0 : 1);
  return (
    <div className="cn" aria-label="Accounts">
      {rows.map((c) => {
        const co = cos.get(c.company);
        const name = co?.name ?? c.company;
        const sorted = [...c.entries].sort((a, b) => order(a) - order(b));
        const gaps = c.entries.filter(needsYou).length;
        return (
          <section key={c.company} className="cn-company" aria-label={`${name}'s connections`}>
            <h3 className="gx-colhead cn-co" title={`${name}: everything its agents can use, connected or not. Read ${ago(c.heard_at, now)} from the lab`}>
              <span className="ov-co" style={{ ["--co" as string]: `var(--co-${co?.color ?? 0})` }}>
                <span className="ov-co-dot" aria-hidden="true" />
                {name}
              </span>
              {gaps > 0 && <span className="chip amber cn-gaps" title={`${gaps} of ${name}'s accounts need you: they come first`}>{gaps} need{gaps === 1 ? "s" : ""} you</span>}
              {c.stale && <span className="warn small" title="The lab's account broker hasn't reported in over half an hour: this list may be old">may be old</span>}
              <span className="gx-count">{c.entries.length} accounts</span>
            </h3>
            {c.says && <p className="muted small">{c.says}</p>}
            <Capped cap={Math.max(CAP, gaps)} what="accounts" className="cn-grid"
              hint={`Show ${Math.max(0, c.entries.length - Math.max(CAP, gaps))} more of ${name}'s accounts, all connected or not needing you`}
              items={sorted.map((e) => (
                <Card key={e.id} e={e} co={name} slug={c.company} now={now} nameOf={nameOf}
                  canAct={canAct && actCompanies.includes(c.company)} actWhy={actWhy} />
              ))} />
          </section>
        );
      })}
    </div>
  );
}

// What each company has connected for its agents, and how each stands (#room/connections): the
// Shift place's fourth tab, from the same answer of the lab follower (GET /api/overview, its
// `connections`, read from each session store's service port). One group of cards a company,
// one card for everything its agents can use, connected or not: a gap is a card too, never a
// missing line. Read-only here: a row says how it is connected and, when it isn't, what it takes.
import type { OvCompany, OvConnection, OvConnections } from "@/lib/api/types";
import { Icon } from "@/components/ui";

const MIN = 60_000, HOUR = 60 * MIN, DAY = 24 * HOUR;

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
  not_connected: { words: "Not connected", tone: "", icon: "i-offline" },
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

const MAY: Record<string, string> = { read: "read", write: "write", act: "act" };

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

/** What the card says under its name: the one line that answers "is it working, and as whom". */
export function line(e: OvConnection, now: number, nameOf: (slug: string) => string = (s) => s): string {
  if (e.state === "benched" && e.usage) return `Benched · back ${until(e.usage.until ?? e.usage.resets_at, now)} · ${e.usage.used_pct ?? "?"}% used`;
  if (e.budget) return `${e.budget.spent ?? "?"} of ${e.budget.budget ?? "?"} ${e.budget.unit ?? ""} this ${e.budget.period ?? "period"}`;
  if (e.switches) return `Acts ${e.switches.acts} · outward ${e.switches.outward}${e.switches.stop ? " · stopped" : ""}`;
  if (e.state === "needs_signin") return `Refused ${ago(e.last_refused, now)}${e.refused_reason ? ` (${e.refused_reason.replace(/_/g, " ")})` : ""}`;
  if (e.borrowed_from) return `Borrowed from ${nameOf(e.borrowed_from)}`;
  if (e.as_whom) return `As ${e.as_whom}`;
  if (e.state === "connected" && e.usage?.used_pct != null) return `${e.usage.used_pct}% used this window`;
  if (e.state === "connected") return e.last_ok ? `Used ${ago(e.last_ok, now)}` : "Connected";
  return STATE[e.state].words;
}

/** The card's hover hint: every fact, in words. */
export function hint(e: OvConnection, co: string, now: number): string {
  const parts = [
    `${e.name} at ${co}: ${STATE[e.state].words.toLowerCase()}`,
    e.as_whom && `as ${e.as_whom}`,
    e.since && `since ${new Date(e.since).toLocaleDateString()}`,
    e.may.length ? `may ${e.may.map((m) => MAY[m]).join(", ")}${e.outward ? ", outside the business too" : ""}` : "",
    e.last_ok && `last worked ${ago(e.last_ok, now)}`,
    e.last_refused && `last refused ${ago(e.last_refused, now)}${e.refused_reason ? ` (${e.refused_reason.replace(/_/g, " ")})` : ""}`,
    e.expires_at && `expires ${until(e.expires_at, now)}`,
    e.customer_data === "not_marked" && "what holds customers' material isn't marked yet",
    e.host && `at ${e.host}`,
    HOW[e.connect],
  ].filter(Boolean);
  return `${parts.join(" · ")}.${e.about ? ` ${e.about}` : ""}${e.needs ? ` What it takes: ${e.needs}` : ""}`;
}

function Card({ e, co, now, nameOf }: { e: OvConnection; co: string; now: number; nameOf: (slug: string) => string }) {
  const st = STATE[e.state];
  const g = GROUP[e.group];
  return (
    <li className={`gx-card cn-card cn-${e.state}`} title={hint(e, co, now)} tabIndex={0}>
      <span className="gx-row cn-head">
        <span className="cn-icon" title={g.words} aria-hidden="true"><Icon id={g.icon} size={20} /></span>
        <b className="cn-name">{e.name}</b>
        <span className={`chip ${st.tone}`} title={`${st.words}. ${HOW[e.connect]}`}>
          <Icon id={st.icon} size={16} /> {st.words}
        </span>
      </span>
      <span className="small cn-line">{line(e, now, nameOf)}</span>
      {(e.may.length > 0 || e.outward) && (
        <span className="cn-may" aria-label="What it may do">
          {e.may.map((m) => <span key={m} className="cn-tag" title={`It may ${MAY[m]}`}>{MAY[m]}</span>)}
          {e.outward && <span className="cn-tag amber" title="It reaches outside the business: it runs only while the outward switch is on">outward</span>}
          {e.customer_data === "not_marked" && <span className="cn-tag amber" title="What holds customers' material isn't marked yet: the lab won't read it once it is">customers' data unmarked</span>}
        </span>
      )}
      {e.needs && e.state !== "connected" && e.state !== "on" && <span className="small muted cn-needs" title={`What it takes: ${e.needs}`}>{e.needs}</span>}
    </li>
  );
}

const GROUP_ORDER = Object.keys(GROUP) as OvConnection["group"][];

/** Every company's connections, one group a company, cards in the catalogue's order. */
export function Connections({ rows, cos, now }: { rows: OvConnections[]; cos: Map<string, OvCompany>; now: number }) {
  if (!rows.length) {
    return (
      <p className="muted" role="status" title="The lab's session store answers each company's connections once its account broker reports them">
        No company&apos;s connections have reached the board yet. They appear once the lab&apos;s account broker reports them, within a few minutes.
      </p>
    );
  }
  const nameOf = (slug: string) => cos.get(slug)?.name ?? slug;
  return (
    <div className="cn" aria-label="Connections">
      {rows.map((c) => {
        const co = cos.get(c.company);
        const name = co?.name ?? c.company;
        const sorted = [...c.entries].sort((a, b) => GROUP_ORDER.indexOf(a.group) - GROUP_ORDER.indexOf(b.group));
        const gaps = c.entries.filter((e) => ["not_connected", "needs_signin", "refused", "expiring"].includes(e.state)).length;
        return (
          <section key={c.company} className="ov-crewgroup cn-company" aria-label={`${name}'s connections`}>
            <h3 className="cn-co" title={`${name}: everything its agents can use, connected or not. Read ${ago(c.heard_at, now)} from the lab`}>
              <span className="ov-co-dot" style={{ ["--co" as string]: `var(--co-${co?.color ?? 0})` }} aria-hidden="true" />
              {name}
              <span className="muted small">{gaps ? ` · ${gaps} need${gaps === 1 ? "s" : ""} you` : " · all connected"}</span>
              {c.stale && <span className="warn small" title="The lab's account broker hasn't reported in over half an hour: this list may be old"> · may be old</span>}
            </h3>
            {c.says && <p className="muted small">{c.says}</p>}
            <ul className="ov-crewgrid cn-grid">
              {sorted.map((e) => <Card key={e.id} e={e} co={name} now={now} nameOf={nameOf} />)}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

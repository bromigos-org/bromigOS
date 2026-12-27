// Every company's mailboxes at once (#room/mail, the Shift place's Mail tab): from the lab
// follower's answer (GET /api/overview, its `mail`, read from each session store's service port).
// Three lists, every company in each, each item with its company's chip:
//   Inbox           what needs the owner: sends that wait for their Send, "make this a filter?"
//   Action history  what the mail keeper did in the mailboxes, newest first, with why and undo
//   Decision log    what was decided: each send and filter answered, and how it ended
// and under every item its chain: the mail, then the ticket, session and pull request it led to.
// Read-only: a send is answered in BRODEC or with `bromigos mail send`; the page shows that command.
// Never an address, a subject or a word of a mail: the store holds none.
import type { ReactNode } from "react";
import type { OvChainStep, OvCompany, OvMail, OvMailAct, OvMailAsk, OvMailProposal } from "@/lib/api/types";
import { Capped } from "@/components/More";
import { Chain } from "@/components/Chain";
import { Command } from "@/components/ghost";
import { Icon } from "@/components/ui";
import { ago, when } from "@/lib/time";

const CAP = 8;

/** What the keeper did, in words (as `bromigos mail triage` says it: lib/bromigos_mail.py). */
export const OP_WORDS: Record<string, string> = {
  label_create: "Made a label", filter_create: "Made a filter", label_add: "Labelled", label_remove: "Took a label off",
  label_delete: "Took a label back", filter_delete: "Took a filter back", archive: "Archived", unarchive: "Put back in the inbox",
  mark_read: "Marked read", mark_unread: "Marked unread", star: "Starred", unstar: "Unstarred", draft_create: "Drafted a reply",
  draft_delete: "Deleted a draft", trash: "Moved to Trash", untrash: "Took out of Trash",
};

const CHOICE: Record<string, string> = { send: "Send", not_now: "Not now", accept: "Make the filter", decline: "No filter" };

type Row<T> = T & { company: string };

function Co({ co, slug }: { co: OvCompany | undefined; slug: string }) {
  return (
    <span className="ov-co" style={{ ["--co" as string]: `var(--co-${co?.color ?? 0})` }} title={`${co?.name ?? slug}'s mailboxes`}>
      <span className="ov-co-dot" aria-hidden="true" />
      {co?.name ?? slug}
    </span>
  );
}

const box = (account: string | null) => (account && account !== "default" ? `${account}'s mailbox` : "the company mailbox");
const at = (iso: string | null, now: number) => (iso ? <time dateTime={iso} title={iso}>{when(Date.parse(iso), now)}</time> : null);
const byNewest = <T extends { at: string | null }>(a: T, b: T) => (b.at ?? "").localeCompare(a.at ?? "");

function SendItem({ a, co, now }: { a: Row<OvMailAsk>; co: OvCompany | undefined; now: number }) {
  const what = a.kind === "follow_up" ? "A follow-up to send" : "A reply to send";
  const who = a.recipients == null ? "" : ` · ${a.recipients} recipient${a.recipients === 1 ? "" : "s"}`;
  return (
    <li className="gx-card ml-item ml-needs" aria-label={`${co?.name ?? a.company}: ${what}`}>
      <span className="ml-head"><Co co={co} slug={a.company} /><b>{what}</b>{at(a.at, now)}</span>
      <span className="small ml-line">{box(a.account)}{who}{a.why ? ` · why asked: ${a.why}` : ""}</span>
      {a.draft && <Command text={`bromigos mail send ${a.draft} --company ${a.company}`} what="the send command"
        hint="Send it from a terminal; add --not-now to keep it a draft. BRODEC sends it too" />}
      <Chain steps={a.chain} company={a.company} link={a.link} />
    </li>
  );
}

function FilterItem({ p, co, now }: { p: Row<OvMailProposal>; co: OvCompany | undefined; now: number }) {
  const cases = p.cases == null ? "" : ` (${p.cases} case${p.cases === 1 ? "" : "s"})`;
  return (
    <li className="gx-card ml-item ml-needs" aria-label={`${co?.name ?? p.company}: make this a filter?`}>
      <span className="ml-head"><Co co={co} slug={p.company} /><b>Make this a filter?</b>{at(p.at, now)}</span>
      <span className="small ml-line">Label {p.label || "(no label)"}{p.archive ? ", and archive" : ""}{cases} · {box(p.account)}</span>
      {p.why && <span className="small muted ml-line">Why: {p.why}</span>}
      <Chain steps={p.chain} company={p.company} />
    </li>
  );
}

function ActItem({ a, co, now }: { a: Row<OvMailAct>; co: OvCompany | undefined; now: number }) {
  const did = OP_WORDS[a.op] ?? a.op;
  const undo = a.undo === "done" ? "undone" : a.can_undo ? "can be undone" : "";
  return (
    <li className="gx-card ml-item" aria-label={`${co?.name ?? a.company}: ${did}`}>
      <span className="ml-head">
        <Co co={co} slug={a.company} />
        <b>{a.dry_run ? `Would have: ${did.toLowerCase()}` : did}</b>
        {a.dry_run && <span className="chip" title="The lab has the keeper only say what it would do: nothing changed in Gmail">dry run</span>}
        {undo && <span className={`chip${a.undo === "done" ? "" : " lit"}`} title={a.undo === "done" ? "This was undone" : "Undo it on the mailbox page in BRODEC"}>{undo}</span>}
        {at(a.at, now)}
      </span>
      <span className="small ml-line">{box(a.account)}{a.why ? ` · why: ${a.why}` : ""}</span>
      <Chain steps={a.chain} company={a.company} />
    </li>
  );
}

type Decision = { company: string; at: string | null; what: string; choice: string; result: string | null; why: string | null;
  chain: OvChainStep[]; link: string | null; id: string };

function decisions(asks: Row<OvMailAsk>[], proposals: Row<OvMailProposal>[]): Decision[] {
  const out: Decision[] = [];
  for (const a of asks) {
    if (!a.answer && !a.sent) continue;
    out.push({ company: a.company, at: a.answer?.at ?? a.at, id: a.ask_id, link: a.link, chain: a.chain,
      what: a.kind === "follow_up" ? "A follow-up" : "A reply", choice: a.answer ? CHOICE[a.answer.choice] : "Sent by itself",
      result: a.sent ? "sent" : a.answer?.result ?? null, why: a.answer?.why ?? null });
  }
  for (const p of proposals) {
    if (!p.answer) continue;
    out.push({ company: p.company, at: p.answer.at ?? p.at, id: p.proposal_id, link: null, chain: p.chain,
      what: `A filter: label ${p.label || "(no label)"}`, choice: CHOICE[p.answer.choice], result: p.answer.result, why: p.answer.why });
  }
  return out.sort(byNewest);
}

function DecisionItem({ d, co, now }: { d: Decision; co: OvCompany | undefined; now: number }) {
  return (
    <li className="gx-card ml-item" aria-label={`${co?.name ?? d.company}: ${d.what}, ${d.choice}`}>
      <span className="ml-head"><Co co={co} slug={d.company} /><b>{d.what}</b>{at(d.at, now)}</span>
      <span className="small ml-line">Decided: {d.choice}{d.result ? ` · ${d.result.replace(/_/g, " ")}` : ""}{d.why ? ` (${d.why})` : ""}</span>
      <Chain steps={d.chain} company={d.company} link={d.link} />
    </li>
  );
}

function List({ title, hint, empty, items }: { title: string; hint: string; empty: string; items: ReactNode[] }) {
  return (
    <section className="ml-list" aria-label={title}>
      <h3 className="gx-colhead" title={hint}>{title}<span className="gx-count">{items.length}</span></h3>
      {items.length ? <Capped cap={CAP} what={title.toLowerCase()} className="ml-items" hint={`Show the rest of ${title.toLowerCase()}`} items={items} />
        : <p className="muted small">{empty}</p>}
    </section>
  );
}

/** The Mail tab: the unified inbox, the action history and the decision log of every company shown. */
export function Mail({ mail, cos, only, now }: { mail: OvMail; cos: Map<string, OvCompany>; only: Set<string>; now: number }) {
  if (mail.state === "owners") {
    return <p className="muted" role="status" title="The mailboxes are the owners'">The mailboxes are the lab owner&apos;s: sign in with the owner&apos;s Bromigos account to see them.</p>;
  }
  if (mail.state === "absent") {
    return (
      <p className="muted" role="status" title="The board reads each company's mail from its session store's service port (GET /v1/svc/mail)">
        No company&apos;s mail has reached the board yet: its session store doesn&apos;t report it. In a terminal, <code>bromigos mail triage --company NAME</code> shows the same.
      </p>
    );
  }
  const shown = mail.companies.filter((c) => !only.size || only.has(c.company));
  const asks = shown.flatMap((c) => c.asks.map((a) => ({ ...a, company: c.company })));
  const proposals = shown.flatMap((c) => c.proposals.map((p) => ({ ...p, company: c.company })));
  const acts = shown.flatMap((c) => c.acts.map((a) => ({ ...a, company: c.company }))).sort(byNewest);
  const inbox = [...asks.filter((a) => a.can_send).map((a) => ({ at: a.at, el: <SendItem key={a.ask_id} a={a} co={cos.get(a.company)} now={now} /> })),
    ...proposals.filter((p) => p.can_decide).map((p) => ({ at: p.at, el: <FilterItem key={p.proposal_id} p={p} co={cos.get(p.company)} now={now} /> }))]
    .sort(byNewest).map((x) => x.el);
  const log = decisions(asks, proposals);
  const boxes = shown.flatMap((c) => c.mailboxes.map((b) => ({ ...b, company: c.company })));
  return (
    <div className="ml" aria-label="Mail">
      <p className="gx-sub ml-boxes" title="Each mailbox's last pass by the lab's mail keeper">
        <Icon id="i-channel" size={16} />{" "}
        {boxes.length ? boxes.map((b, i) => (
          <span key={`${b.company}/${b.account}`}>
            {i > 0 && " · "}{cos.get(b.company)?.name ?? b.company}, {box(b.account)}: last pass {b.at ? ago(Date.parse(b.at), now) : "never"}
            {b.seen != null && `, ${b.seen} seen`}{b.acted != null && `, ${b.acted} acted on`}{b.dry_run && " (dry run: nothing changed in Gmail)"}
          </span>
        )) : "No mailbox has been worked yet"}
      </p>
      <List title="Inbox" hint="What needs you in every company's mailboxes: sends that wait for your Send, and filters the keeper proposes"
        empty="Nothing in the mailboxes needs you." items={inbox} />
      <List title="Action history" hint="What the lab's mail keeper did in the mailboxes, newest first, with why and whether it can be undone"
        empty="The keeper hasn't done anything in the mailboxes yet."
        items={acts.map((a) => <ActItem key={a.act_id} a={a} co={cos.get(a.company)} now={now} />)} />
      <List title="Decision log" hint="What was decided about the mail: each send and each filter answered, and how it ended"
        empty="Nothing has been decided about the mail yet."
        items={log.map((d) => <DecisionItem key={d.id} d={d} co={cos.get(d.company)} now={now} />)} />
    </div>
  );
}

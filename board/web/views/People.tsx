// People (IA.md §2). Ways in: "Where am I signed in, and how does another browser get in?"
// The signed-in browsers are the service's own list (GET /api/session): each with the Bromigos
// account it signed in with, or the one-time code, and its role. The owner sees and can end every
// one; a member, their own account's. Ending one is the service's DELETE /api/session/ID. A browser
// gets in with a Bromigos account the owner listed, or a one-time code (made at the server, or in a
// cluster with kubectl: the door's own words for it). Settings › Sign-in shows the same.
import { useEffect, useState } from "react";
import { Chip, Command, Face } from "@/components/ghost";
import { Icon, IconButton, State } from "@/components/ui";
import { ApiError } from "@/lib/api/errors";
import type { Browser, Session } from "@/lib/api/types";
import { useLab } from "@/lib/lab";
import { ago, when } from "@/lib/time";
import { shownUrl } from "@/lib/url";
import { Tabs } from "@/shell/Shell";
import type { Place } from "@/lib/routes";

const day = (ms: number) => new Date(ms).toLocaleDateString("en-GB", { day: "numeric", month: "short" });

function BrowserRow({ b, now, onSaid }: { b: Browser; now: number; onSaid: (words: string, bad: boolean) => void }) {
  const { signOut, signOutBrowser, rereadSession } = useLab();
  const [busy, setBusy] = useState(false);
  const facts = [
    b.current ? "this browser" : null,
    b.signed_in_at !== null ? `signed in ${when(b.signed_in_at, now)}` : null,
    !b.current && b.last_seen_at !== null ? `last used ${ago(b.last_seen_at, now)}` : null,
    b.expires_at !== null ? `until ${day(b.expires_at)}` : null,
  ].filter(Boolean);
  const who = b.account ? b.account.callsign || b.account.name : null;
  const how = b.via === "account" ? `with the Bromigos account ${who}` : "with a one-time code";
  return (
    <li className={`pp-b${b.current ? " here" : ""}`} title={`${b.name}${b.current ? ": the browser you are using" : ""}, signed in ${how} as the lab's ${b.role}. ${facts.join(", ")}`}>
      {b.account ? <Face person={b.account} size={32} role={b.role} /> : <span className="gt pp-ic" aria-hidden="true"><Icon id="i-browser" size={16} /></span>}
      <span className="grow">
        <b>{who ?? b.name}</b>
        <span className="pp-tags">
          <Chip tone={b.role === "owner" ? "ok" : "info"} hint={b.role === "owner" ? "The lab's owner: sees and changes everything" : "A member: sees the board, changes nothing"}>
            {b.role === "owner" ? "Owner" : "Member"}
          </Chip>
          <Chip icon={b.via === "account" ? "i-person" : "i-rack"} hint={b.via === "account" ? "Signed in with a Bromigos account" : "Signed in with a one-time code"}>
            {b.via === "account" ? "Account" : "Code"}
          </Chip>
        </span>
        <span className="small muted">{[who ? b.name : null, ...facts].filter(Boolean).join(" · ")}</span>
      </span>
      <IconButton
        icon="i-signout"
        move="slide"
        label={b.current ? "Sign this browser out" : `Sign out ${b.name}`}
        hint={b.current ? "Sign this browser out: it goes back to the door, and signs in again with the account or a new code" : `Sign out ${b.name}: it goes back to the door at its next request, and signs in again with the account or a new code`}
        aria-disabled={busy}
        onClick={() => {
          if (busy) return;
          setBusy(true);
          (b.current ? signOut() : signOutBrowser(b.id)).then(
            () => {
              setBusy(false);
              if (!b.current) onSaid(`${b.name} is signed out.`, false);
            },
            (e) => {
              setBusy(false);
              onSaid(e instanceof ApiError ? e.words : "The server couldn't do that.", true);
              rereadSession(); // it may have signed out by itself meanwhile: show the server's list
            },
          );
        }}
      />
    </li>
  );
}

function Browsers({ s, now, cmd }: { s: Session; now: number; cmd: string }) {
  const [said, setSaid] = useState<{ words: string; bad: boolean } | null>(null);
  const list = [...s.browsers].sort((a, b) => Number(b.current) - Number(a.current) || (b.last_seen_at ?? 0) - (a.last_seen_at ?? 0));
  const owner = s.role === "owner";
  const cluster = cmd.startsWith("kubectl");
  const at = cluster ? cmd.replace(/ code$/, " sessions") : "sudo bromigos server board sessions";
  return (
    <section className="gcard pp-list" title={owner ? "Every browser signed in to this board. A code's stays 30 days from its sign-in; an account's stays while it's used at least every 30 days, and only while the lab still lists the account" : "Your own browsers signed in to this board. A member sees only their own"}>
      <header className="gcard-head">
        <span className="gt" aria-hidden="true"><Icon id="i-browser" size={20} /></span>
        <span className="gcard-tt">
          <h2>Signed-in browsers <span className="gcount mono">{list.length}</span></h2>
          <span className="gsub">{owner ? "Everyone signed in to this lab's board." : "Your own browsers. The owner sees everyone's."}</span>
        </span>
        <Chip icon="i-snooze" hint="Signed in with a code: 30 days from the sign-in. With an account: 30 days from the last use, so a screen in use stays signed in; it is signed out as soon as the lab stops listing the account">30 days</Chip>
      </header>
      {list.length ? (
        <ul className="rows wide pp-browsers">
          {list.map((b) => (
            <BrowserRow key={b.id} b={b} now={now} onSaid={(words, bad) => setSaid({ words, bad })} />
          ))}
        </ul>
      ) : (
        <p className="small muted">The server lists no signed-in browser.</p>
      )}
      {said && (
        <p className={said.bad ? "signin-err" : "small"} role="status">
          {said.words}
        </p>
      )}
      {owner && <Command text={at} what="the command that lists them" hint={cluster ? "The same list, from the cluster; add --end-all to sign every browser out at once" : "The same list, at the server; add --end-all to sign every browser out at once"} />}
    </section>
  );
}

function NewCode({ address, account, cmd, where }: { address: string | null; account: boolean; cmd: string; where: string }) {
  return (
    <section className="gcard pp-new" title="How another browser gets in: with a Bromigos account the lab lists, or a one-time code. No password is ever typed into this page">
      <header className="gcard-head">
        <span className="gt" aria-hidden="true"><Icon id="i-signin" size={20} /></span>
        <span className="gcard-tt">
          <h2>Sign another browser in</h2>
          <span className="gsub">Open the lab there{address ? <> (<span className="mono">{shownUrl(address)}</span>)</> : null}, then pick a way in.</span>
        </span>
      </header>
      <ol className="gflow">
        <li title={account ? "With a Bromigos account the lab lists: the door shows a code and a QR code; approve it on any device where you're signed in" : "Signing in with a Bromigos account isn't set up on this lab: its owner lists who may ([board] members)"}>
          <span className="gnum">1</span>
          <span className="gflow-t">
            <b>With your Bromigos account</b>
            <span className="gsub">{account ? "Press Sign in with Bromigos at the door, and approve on your phone or any signed-in browser." : "Not set up here: the lab's owner lists the accounts that may sign in ([board] members)."}</span>
          </span>
        </li>
        <li title={`With a one-time code: made ${where}, good for ten minutes and one use. It works with no internet`}>
          <span className="gnum">2</span>
          <span className="gflow-t">
            <b>With a one-time code</b>
            <span className="gsub">Make one {where}, then press Type a code at the door.</span>
            <Command text={cmd} what="the command" hint={`Run this ${where}: it prints a one-time code`} />
          </span>
        </li>
      </ol>
      <span className="gchips">
        <Chip tone="ok" icon="i-offline" hint="The code works with no internet and with the account system unreachable">Code works offline</Chip>
        <Chip icon="i-phone" tone="planned" hint="Planned: approving a browser from BRODEC isn't built yet. Scanning the account sign-in's QR code with the phone's camera works today">Approve in BRODEC: planned</Chip>
      </span>
    </section>
  );
}

/** People › Ways in, and Settings › Sign-in: the same sessions, the same ways in. */
export function Ways({ place = "people" }: { place?: Place }) {
  const { session, board, door, now: clock, rereadSession } = useLab();
  const now = clock();
  // the list is the server's: read it again whenever this tab is opened
  useEffect(() => rereadSession(), [rereadSession]);
  const s = session.state === "ok" ? session.doc : null;
  const address = board.state === "ok" ? board.doc.lab.address : null;
  const d = door.state === "ok" ? door.doc : null;
  const cmd = d?.signin.code_command ?? "sudo bromigos server board code";
  const where = d?.signin.code_where ?? "at the server";
  const who = s?.account ? s.account.callsign || s.account.name : null;
  return (
    <>
      <Tabs place={place} label={place === "settings" ? "Settings" : "People"} />
      {!s ? (
        <p className="small muted" role="status">
          {session.state === "error" ? "The signed-in browsers couldn't be read: the server isn't answering." : "Reading the signed-in browsers…"}
        </p>
      ) : (
        <div className="stack">
          <section className="gcard pp-me" title="How you are signed in here">
            <div className="pp-me-row">
              <Face person={s.account} size={56} role={s.role} />
              <span className="gcard-tt">
                <h2>{who ?? "This browser"}</h2>
                <span className="gsub">
                  {s.via === "account" ? `Signed in with your Bromigos account${s.account?.name && s.account.name !== who ? ` (${s.account.name})` : ""}` : "Signed in with a one-time code"}
                  {s.browser ? ` on ${s.browser.name}` : ""}.
                </span>
              </span>
              <span className="pp-me-facts">
                <span title="What this browser may do: the owner sees and changes everything; a member sees the board and changes nothing">
                  <State shape="ok" word={s.role === "member" ? "Member" : "Owner"} />
                </span>
                <span className="small muted" title={s.via === "account" ? "When this browser's sign-in ends by itself if it isn't used: 30 days after its last use" : "When this browser's sign-in ends by itself: 30 days after it signed in"}>
                  until <span className="mono">{s.expires_at !== null ? day(s.expires_at) : "·"}</span>
                </span>
              </span>
            </div>
          </section>
          <div className="two">
            <Browsers s={s} now={now} cmd={cmd} />
            <NewCode address={address} account={!!d?.signin.account} cmd={cmd} where={where} />
          </div>
        </div>
      )}
    </>
  );
}

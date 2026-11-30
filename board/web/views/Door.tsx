// The door (DESIGN.md §1, IA.md §2): what anyone on the home network sees before signing in, in the
// Ghost UI (brodec docs/GHOST_UI.md). The lab's name, the ways in, and the household's apps to open.
// No state, no readings, no versions, no addresses beyond the app links.
//
// The ways in:
// - a Bromigos account, first: the same account and device flow as `bromigos login`. The board
//   shows a short code, the account site's address and a QR code; the person approves on any
//   device where they're signed in (a phone, a desktop, a browser). The board asks the account
//   system, outbound, until it was approved; it then lets the account in when it is the lab's
//   owner or a member;
// - a one-time code, always, as the way in that works offline: made at the server's console, or in
//   a cluster inside the board's pod with kubectl (the door says the one that works here);
// - approving on the phone from BRODEC: planned.
import { useCallback, useEffect, useRef, useState } from "react";
import { Chip, Command, CopyButton, IconTile, Pill, PillLink, Qr } from "@/components/ghost";
import { Icon } from "@/components/ui";
import { ApiError } from "@/lib/api/errors";
import type { AccountFlow, Door as DoorDoc } from "@/lib/api/types";
import { holoIcon } from "@/lib/icons";
import { useLab } from "@/lib/lab";
import { shownUrl } from "@/lib/url";
import { Sheet } from "@/shell/Shell";

type Step =
  | { at: "idle" }
  | { at: "starting" }
  | { at: "waiting"; flow: AccountFlow; words: string; until: number }
  | { at: "trouble"; code: string; words: string };

const plainCode = (c: string) => (c.length === 8 ? `${c.slice(0, 4)}-${c.slice(4)}` : c);
const left = (ms: number) => {
  const s = Math.max(0, Math.round(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

/** Signing in with a Bromigos account: the button, then the code to approve, then in. */
function Account({ door }: { door: DoorDoc }) {
  const { accountStart, accountPoll, accountCancel } = useLab();
  const [step, setStep] = useState<Step>({ at: "idle" });
  const [now, setNow] = useState(() => Date.now());
  const timer = useRef(0);
  const live = useRef(true);
  useEffect(() => () => {
    live.current = false;
    window.clearTimeout(timer.current);
  }, []);

  const ask = useCallback((flow: AccountFlow, until: number, wait: number) => {
    timer.current = window.setTimeout(() => {
      accountPoll(flow.flow).then(
        (got) => {
          if (!live.current) return;
          if (got.state === "approved") {
            window.location.hash = "#home";
            return;
          }
          setStep({ at: "waiting", flow, words: got.words, until });
          ask(flow, until, got.wait_s);
        },
        (e) => live.current && setStep({ at: "trouble", code: e instanceof ApiError ? e.code : "unreachable",
          words: e instanceof ApiError ? e.words : "The board didn't answer. Start again." }),
      );
    }, wait * 1000);
  }, [accountPoll]);

  useEffect(() => {
    if (step.at !== "waiting") return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [step.at]);

  const start = () => {
    window.clearTimeout(timer.current);
    setStep({ at: "starting" });
    accountStart().then(
      (flow) => {
        if (!live.current) return;
        const until = Date.now() + flow.expires_in * 1000;
        setNow(Date.now());
        setStep({ at: "waiting", flow, words: "Waiting for you to approve the code.", until });
        ask(flow, until, flow.interval);
      },
      (e) => live.current && setStep({ at: "trouble", code: e instanceof ApiError ? e.code : "unreachable",
        words: e instanceof ApiError ? e.words : "The board didn't answer. Try again." }),
    );
  };
  const stop = () => {
    window.clearTimeout(timer.current);
    if (step.at === "waiting") accountCancel(step.flow.flow);
    setStep({ at: "idle" });
  };

  const on = door.signin.account;
  if (step.at === "waiting") {
    const f = step.flow, site = shownUrl(f.verification_uri);
    const gone = step.until - now <= 0;
    return (
      <section className="gcard gcard-lg gacct acct-wait" aria-label="Approve this sign-in" title="Approve this sign-in on any device where you're signed in to your Bromigos account">
        <header className="gcard-head">
          <IconTile icon="i-qr" tone="accent" size={48} />
          <span className="gcard-tt">
            <h2>Approve on your account</h2>
            <span className="gsub">On your phone, a desktop or any browser where you're signed in.</span>
          </span>
        </header>
        <div className="acct-body">
          <div className="acct-qr" title="Scan with your phone's camera: it opens your account's page with this code filled in">
            <Qr text={f.verification_uri_complete} label={`QR code: opens ${site} with the code ${plainCode(f.user_code)} filled in`} />
            <span className="small muted">Scan with your phone</span>
          </div>
          <ol className="acct-steps">
            <li title={`Step 1: open ${site}, or scan the QR code`}>
              <span className="gnum">1</span>
              <span>
                Open <b className="mono">{site}</b>
                <CopyButton text={f.verification_uri} what="the account page's address" />
              </span>
            </li>
            <li title="Step 2: check the code there is this one, and approve. Your account asks you to confirm every device sign-in.">
              <span className="gnum">2</span>
              <span>
                Check the code and approve
                <span className="acct-code mono" aria-label={`The code: ${f.user_code.split("").join(" ")}`}>{plainCode(f.user_code)}</span>
              </span>
            </li>
          </ol>
        </div>
        <p className="acct-status" role="status" title="The board asks your account, from the lab, whether you approved. Nothing reaches the lab from outside.">
          {gone ? (
            <>
              <Icon id="s-warn" size={16} /> The code ran out. Start again for a new one.
            </>
          ) : (
            <>
              <span className="gpulse" aria-hidden="true" />
              {step.words}
              <span className="mono muted" title="How long this code still works">{left(step.until - now)}</span>
            </>
          )}
        </p>
        <div className="gacts">
          <PillLink icon="i-open" kind="primary" href={f.verification_uri_complete} target="_blank" rel="noreferrer"
            hint={`Open ${site} in a new tab, with the code filled in`}>
            Open the account page
          </PillLink>
          {gone && <Pill icon="i-restart" hint="Ask the account system for a new code" onClick={start}>Start again</Pill>}
          <Pill kind="quiet" hint="Stop waiting for this sign-in" onClick={stop}>Cancel</Pill>
        </div>
      </section>
    );
  }
  return (
    <section className={`gcard gcard-lg gacct${on ? " acct-on" : ""}`} aria-label="Sign in with your Bromigos account"
      title={on ? "Sign in with your Bromigos account: the same account as bromigos login and BRODEC" : "Signing in with a Bromigos account isn't set up on this lab: its owner lists who may, in the board's settings ([board] members)"}>
      <header className="gcard-head">
        <IconTile icon="i-user" tone={on ? "accent" : "neutral"} size={48} />
        <span className="gcard-tt">
          <h2>Sign in with your Bromigos account</h2>
          <span className="gsub">Approve on your phone, desktop or any browser where you're signed in. No password is typed here.</span>
        </span>
      </header>
      {step.at === "trouble" && (
        <p className={`acct-why${step.code === "not-shared" ? " acct-no" : ""}`} role="alert">
          <Icon id={step.code === "not-shared" ? "i-lock" : "s-warn"} size={16} />
          <span>{step.words}</span>
        </p>
      )}
      <div className="gacts">
        {on ? (
          <Pill icon="i-signin" kind="primary" hint="Sign in with your Bromigos account: the board shows a code and a QR code to approve" onClick={start}
            aria-disabled={step.at === "starting"} disabled={step.at === "starting"}>
            {step.at === "starting" ? "Asking for a code…" : step.at === "trouble" ? "Try again" : "Sign in with Bromigos"}
          </Pill>
        ) : (
          <Chip tone="planned" icon="i-lock" hint="The lab's owner turns this on by listing who may sign in ([board] members, the same people as the lab's company). Until then, use a one-time code.">
            Not set up on this lab
          </Chip>
        )}
        <span className="gchips">
          <Chip hint="The same account as bromigos login, BRODEC and bromigos.org" icon="i-person">Same account everywhere</Chip>
          <Chip hint="The board asks your account, from the lab. Nothing new reaches the lab from outside" icon="i-vpn">Nothing opened inbound</Chip>
        </span>
      </div>
    </section>
  );
}

/** The one-time code: the way in that works with no internet and no account. */
function Code({ door }: { door: DoorDoc }) {
  const s = door.signin;
  const cluster = s.deployment === "cluster";
  return (
    <section className="gcard code-way" aria-label="Sign in with a one-time code"
      title={`A one-time code: made ${s.code_where}, good for ten minutes and one use. It works with no internet and no account.`}>
      <header className="gcard-head">
        <IconTile icon={cluster ? "i-lab" : "i-rack"} />
        <span className="gcard-tt">
          <h2 className="gcard-h3">One-time code</h2>
          <span className="gsub">Make one {s.code_where}, then type it here.</span>
        </span>
        <Chip tone="ok" icon="i-offline" hint="The code works with no internet and with the account system unreachable, so an account is never the only way in">Works offline</Chip>
      </header>
      <Command text={s.code_command} what="the command" hint={cluster ? "Run this where you manage the cluster: it makes the code inside the board's pod" : "Run this at the server's console, or over SSH"} />
      <div className="gacts">
        {s.code ? (
          <PillLink icon="i-signin" href="#signin" hint="Type the one-time code the command printed">Type a code</PillLink>
        ) : (
          <Chip tone="planned" hint="Planned: this server doesn't offer the code yet">Planned</Chip>
        )}
        <span className="gchips">
          <Chip hint="A code nobody used stops working ten minutes after it was made" icon="i-snooze">10 minutes</Chip>
          <Chip hint="A code signs one browser in, once" icon="s-done">One use</Chip>
        </span>
      </div>
    </section>
  );
}

function Phone({ door }: { door: DoorDoc }) {
  return (
    <section className="gcard phone-way" aria-label="Approve on your phone (BRODEC)"
      title={door.signin.phone ? "Approve this browser from BRODEC on your phone" : "Planned: approving this browser from BRODEC isn't built yet. Today, scan the account sign-in's QR code with your phone's camera: it opens your account's page."}>
      <header className="gcard-head">
        <IconTile icon="i-phone" />
        <span className="gcard-tt">
          <h2 className="gcard-h3">Approve on your phone (BRODEC)</h2>
          <span className="gsub">{door.signin.phone ? "BRODEC shows the same code; approve with a fingerprint." : "Until then, scan the account QR code with your phone's camera."}</span>
        </span>
        {!door.signin.phone && <Chip tone="planned" hint="Planned: approving a browser from BRODEC isn't built yet">Planned</Chip>}
      </header>
    </section>
  );
}

function Apps({ door }: { door: DoorDoc }) {
  return (
    <section className="gsec" aria-label={`On ${door.server.name}`} title="What anyone on the home network sees without signing in: the apps to open, and nothing else">
      <h2 className="glane">
        <Icon id="i-supply" size={16} />
        <span>On {door.server.name}</span>
        <span
          className="glock"
          role="img"
          aria-label="What the door never shows"
          title="The door never shows: drives or backups; versions or updates; activity or logs; Supply or controls. Who sees what is set in People › Household."
        >
          <Icon id="i-lock" size={16} />
        </span>
        <span className="gcount mono" title="Apps to open">{door.tiles.length}</span>
      </h2>
      {door.tiles.length ? (
        <div className="door-tiles">
          {door.tiles.map((t) => {
            const ic = holoIcon(t.holo);
            return (
              <a key={t.id} className="gtile" href={t.open.url} title={`${t.job}: ${t.app}. Opens it at ${t.open.url}`} rel="noreferrer">
                <span className={`gt gt-48${ic.known ? " gt-accent" : ""}`} aria-hidden="true">
                  <Icon id={ic.id} />
                </span>
                <span className="gtile-t">
                  <b>{t.job}</b>
                  <span>{t.app}</span>
                </span>
                <Icon id="i-open" size={16} className="gtile-go" />
              </a>
            );
          })}
        </div>
      ) : (
        <p className="gempty" title={door.door ? "Apps appear here to open once the owner adds them" : "The owner turned the app list off for this door ([board] door in the server's settings)"}>
          <IconTile icon={door.door ? "i-supply" : "i-lock"} />
          <span>
            {door.door ? "Apps appear here to open once they're added." : "The app list is turned off here."}
            <span className="small muted"> No readings or controls show before sign-in.</span>
          </span>
        </p>
      )}
    </section>
  );
}

export function SignIn() {
  const { signIn, door } = useLab();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [why, setWhy] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => field.current?.focus(), []);
  const d = door.state === "ok" ? door.doc : null;
  const name = d?.server.name ?? "the server";
  const cmd = d?.signin.code_command ?? "sudo bromigos server board code";
  const where = d?.signin.code_where ?? "at the server";
  return (
    <Sheet title="Sign in with a code" close="#home" closeHint="Close: back to the door">
      <div className="pg">
        <div className="body stack">
          <section className="gcard" title="Sign in with a one-time code: proof that you can work at the server, or in the cluster">
            <ol className="gflow">
              <li title={`Step 1: run this ${where}. It prints a code.`}>
                <span className="gnum">1</span>
                <span className="gflow-t">
                  <b>Make a code {d?.signin.deployment === "cluster" ? "in the cluster" : `at ${name}`}</b>
                  <span className="gsub">Run this {where}.</span>
                  <Command text={cmd} what="the command" hint={`Run this ${where}: it prints a one-time code`} />
                </span>
              </li>
              <li title="Step 2: type it here. Spaces and case don't matter.">
                <span className="gnum">2</span>
                <span className="gflow-t">
                  <b>Type it here</b>
                  <span className="gsub">Good for ten minutes and one use. Spaces and case don't matter.</span>
                </span>
              </li>
            </ol>
            <form
              className="signin-form"
              onSubmit={(e) => {
                e.preventDefault();
                if (!code.trim() || busy) return;
                setBusy(true);
                setWhy(null);
                signIn(code).then(
                  () => {
                    window.location.hash = "#home";
                  },
                  (err) => {
                    setBusy(false);
                    setWhy(err instanceof ApiError ? err.words : "The server didn't answer.");
                    field.current?.select();
                  },
                );
              }}
            >
              <label className="fld">
                <span className="k">One-time code</span>
                <input
                  ref={field}
                  className="field"
                  name="code"
                  autoComplete="one-time-code"
                  autoCapitalize="characters"
                  spellCheck={false}
                  maxLength={64}
                  placeholder="ABCD-EFGH"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  title="The one-time code the command printed"
                  aria-invalid={!!why}
                  aria-describedby={why ? "signin-why" : undefined}
                />
              </label>
              <div className="row">
                <Pill type="submit" icon="i-signin" kind={code.trim() && !busy ? "primary" : "secondary"} hint="Sign in: this browser becomes the owner's for 30 days"
                  aria-disabled={!code.trim() || busy} aria-label="Sign in">
                  Sign in
                </Pill>
                {busy && (
                  <p className="small" role="status">
                    Checking the code…
                  </p>
                )}
                {why && (
                  <p className="signin-err" id="signin-why" role="alert">
                    {why}
                  </p>
                )}
              </div>
            </form>
          </section>
        </div>
      </div>
    </Sheet>
  );
}

export function Door({ withSignIn }: { withSignIn: boolean }) {
  const { door } = useLab();
  if (door.state === "loading") return null;
  if (door.state === "error")
    return (
      <div className="unreach" role="status" title="The page loaded, but the server's board service didn't answer">
        <Icon id="i-offline" size={40} />
        <p>{door.error.words} The board's service may be starting. The page asks again when you look at it again, or reload it.</p>
      </div>
    );
  const d = door.doc;
  return (
    <>
      <section className={`page door${withSignIn ? " sh-under" : ""}`} aria-label="The door" inert={withSignIn || undefined}>
        <header className="door-head">
          <h1 className="gdisplay">Sign in to {d.lab.name}</h1>
          <p className="gsub">
            This lab's board. Before you sign in it shows only the apps below.
            {d.lab.address && (
              <span className="door-addr mono" title="Where this board answers">
                {shownUrl(d.lab.address)}
              </span>
            )}
          </p>
        </header>
        {/* the account first where it can let someone in; else the code, and the account says how it's turned on */}
        <div className="door-ways">
          {d.signin.account ? <Account door={d} /> : <Code door={d} />}
          <div className="door-side">
            {d.signin.account ? <Code door={d} /> : <Account door={d} />}
            <Phone door={d} />
          </div>
        </div>
        <Apps door={d} />
      </section>
      {withSignIn && <SignIn />}
    </>
  );
}

"""`bromigos connect google setup`: a company's Google sign-in made from nothing, once.

Before a company's Google Workspace can be connected (`bromigos connect google`), the company
needs its own Google Cloud project with four APIs on, an Internal consent screen, and two
sign-in clients the lab holds: a Web application client (Google sends the browser back to the
lab) and a Desktop app client (back to this computer). This command does that with the
founder's gcloud sign-in on this computer:

  * every gcloud call names the account (`--account`), never this computer's default one, and
    the command says "Using A, project P" first, so it never acts as another company's account;
    signing gcloud in as the account puts back the account gcloud had active before;
  * a project the account can't open: another account made it, the company's or someone else's.
    gcloud says the same for an id nobody has, so it reads the project as the company's other
    accounts gcloud here holds, and says in plain words which one can, or what to do;
  * the project: found, or made under the account's organisation;
  * the APIs: Calendar, Drive, Docs and Meet (and Gmail with `--mail`), with the project itself
    billed for the call when gcloud's default quota project refuses it (`USER_PROJECT_DENIED`);
  * the consent screen and the two clients have no gcloud command, so it opens the console's own
    pages for the project and says what to choose on each;
  * the client files Google offered: found in the downloads folder by their project id, newest
    first, and handed to the lab (the lab keeps the secrets; this prints how each ends).

Everything is read first and printed as a plan; the project and the APIs change only on the
founder's yes. Run again, it changes only what is missing. Standard library only; gcloud is run
as a program, through a runner the tests replace.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import subprocess

from bromigos_gcloud_connect import Problem, run_program, said

APIS = ("calendar-json.googleapis.com", "drive.googleapis.com", "docs.googleapis.com", "meet.googleapis.com")
MAIL_APIS = ("gmail.googleapis.com",)
API_NAMES = {"calendar-json.googleapis.com": "Google Calendar API", "drive.googleapis.com": "Google Drive API",
             "docs.googleapis.com": "Google Docs API", "meet.googleapis.com": "Google Meet REST API",
             "gmail.googleapis.com": "Gmail API"}
PROJECT = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
ACCOUNT = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,63}")
CONSOLE = "https://console.cloud.google.com"
# The receiver's public address, where Google sends the browser back (homelab
# helm/session-store values.yaml `connect.publicBase`; the receiver builds its web redirect from
# it alone). Google takes a redirect only on a public top-level domain, so the lab's LAN name
# (a .local name), which this computer may have reached the store at, never serves. The
# receiver doesn't say its public base before a sign-in starts, so this is the fallback.
PUBLIC_BASE = "https://sessions.ts.bromigos.org"
PRIVATE_TLDS = {"local", "lan", "internal", "intranet", "corp", "home", "arpa", "localhost", "localdomain", "test",
                "example", "invalid", "private"}
MAIN_PREFIX = "the company's "
# A personal Google account (no Workspace): it has no organisation, so its project has no
# parent, and its consent screen can't be Internal. It is External, with the account itself as a
# test user, published In production (Testing ends every sign-in after 7 days), and its sign-in
# shows Google's "hasn't verified this app" screen, which is expected: the app is the person's own.
CONSUMER_DOMAINS = ("gmail.com", "googlemail.com")


def consumer(account: str) -> bool:
    """A personal Google account (@gmail.com), not a Workspace one."""
    return domain_of(account) in CONSUMER_DOMAINS


def default_project(company: str, account: str = "") -> str:
    """The project id this command makes for a company when --project names none. Google's ids are
    global across all of Google Cloud, so a plain `<company>-agents` is often someone else's
    already (`personal-agents` was, 2026-12-11). With `account`: `<company>-agents-<6 hex>`, the
    hex from the account's address, so the same account always gets the same id back and another
    account gets another. Without: the older plain id. Cut to Google's 30 characters, ending in a
    letter or digit."""
    if not account:
        return f"{company}-agents"[:30].rstrip("-")
    tag = hashlib.sha256(account.strip().lower().encode()).hexdigest()[:6]
    return f"{f'{company}-agents'[:23].rstrip('-')}-{tag}"


def choose_project(run, company: str, account: str, held=(), main: str = "") -> tuple:
    """(id, words) when --project names none, checked before anything is asked or made. A project
    one of the accounts here can already open wins: the older plain `<company>-agents` (a company
    set up before this change keeps its project), or the id this command gives the company's main
    Google account or `account`. Otherwise the new one: the main account's id when the lab knows
    that account, else `account`'s, so every run for the company lands on the same id."""
    plain = default_project(company)
    keyed = [default_project(company, a) for a in (main, account) if a]
    candidates = list(dict.fromkeys([plain, *keyed]))
    readers = list(dict.fromkeys([account, *[a for a in held if a]]))
    for project in candidates:
        for reader in readers:
            status, out, _err = run(gcloud(reader, "projects", "describe", project, "--format=json"))
            if status == 0 and out.strip():
                return project, f"{project} is there already ({reader} can open it)."
    new = keyed[0]
    return new, (f"{new}: the id for {company}'s new project, the same on every run for "
                 f"{main or account}. Google's project ids are shared by everyone, so the plain {plain} may be "
                 "someone else's. --project chooses another.")


def gcloud(account: str, *args: str, billing: str = "") -> list:
    """A gcloud call as `account`, always named: never this computer's default account. `--quiet`:
    gcloud asks nothing (the plan said what each step does and the founder said yes)."""
    argv = ["gcloud", *args, f"--account={account}", "--quiet"]
    if billing:
        argv.append(f"--billing-project={billing}")
    return argv


def signed_in(run) -> list:
    """The accounts this computer's gcloud holds a sign-in for, in its own order."""
    status, out, _err = run(["gcloud", "auth", "list", "--format=json"])
    if status == 127:
        raise Problem("gcloud isn't installed on this computer (the google-cloud-cli package): install it, then run this again", 3)
    try:
        rows = json.loads(out) if status == 0 and out.strip() else []
    except ValueError:
        rows = []
    return [r["account"] for r in rows if isinstance(r, dict) and isinstance(r.get("account"), str)]


def active_account(run) -> str:
    """The account gcloud here acts as by default (`gcloud config get-value account`), or ""."""
    status, out, _err = run(["gcloud", "config", "get-value", "account"])
    found = (out or "").strip()
    return found if status == 0 and ACCOUNT.fullmatch(found) else ""


def restore_account(run, previous: str) -> bool:
    """Put gcloud's active account back as it was before a sign-in: `gcloud auth login` makes the
    account it signed in the active one, and the person's own default must not change under them.
    Every call this command makes names its account, so nothing here needs the active one."""
    argv = ["gcloud", "config", "set", "account", previous] if previous else ["gcloud", "config", "unset", "account"]
    return run(argv)[0] == 0


def company_accounts(entries, but: str = "") -> list:
    """[(address, words)]: the Google accounts the lab's connection list shows for the company, the
    main one first (`google`, then `google.<name>`), leaving out `but`."""
    found: list = []
    for e in entries or []:
        if not isinstance(e, dict) or not isinstance(e.get("id"), str):
            continue
        address = str(e.get("as_whom") or "").strip()
        if not ACCOUNT.fullmatch(address) or address.lower() == (but or "").lower() or address in [a for a, _ in found]:
            continue
        if e["id"] == "google":
            found.insert(0, (address, "the company's main Google connection"))
        elif e["id"].startswith("google."):
            found.append((address, f"its {e['id'].removeprefix('google.')} connection"))
    return found


def unreadable(err: str) -> bool:
    """gcloud's words for a project this account can't open, which it also says of an id nobody
    has: "[a@b] does not have permission to access projects instance [p] (or it may not exist)"."""
    low = (err or "").lower()
    return any(w in low for w in ("does not have permission", "permission_denied", "may not exist", "does not exist",
                                  "not found"))


def not_yours_words(project: str, account: str, company=(), opener: str = "") -> str:
    """The plain words for a project id that exists but `account` can't open: who made it (when
    gcloud here could tell) or the company's accounts that may have, and the three ways on."""
    words = dict(company)
    if opener:
        head = f"The project {project} exists but {account} can't open it; {opener} can."
        who = f"--account {opener}" + (f", {words[opener]}" if opener in words else "")
    else:
        head = (f"The project {project} exists but {account} can't open it: another account made it, one of the "
                "company's or someone else's.")
        who = (f"--account {company[0][0]}, {company[0][1]}, if that's the one" if company else "--account and its address")
    tail = ""
    rest = [f"{a} ({w.removeprefix('its ').removeprefix(MAIN_PREFIX)})" for a, w in company if a != opener]
    if rest and (len(rest) > 1 or opener):
        tail = " The company's Google accounts the lab knows: " + ", ".join(rest) + "."
    return (f"{head} Run again with the account that made it ({who}), or have it give {account} Owner on the project, "
            f"or choose another id with --project.{tail}")


def domain_of(address: str) -> str:
    return address.rsplit("@", 1)[-1].lower() if "@" in (address or "") else ""


def check_account(account: str, company_domain: str) -> None:
    """Refuse an account outside the company's domain (when the lab knows the domain, from the
    account its Google connection is signed in as)."""
    if not ACCOUNT.fullmatch(account or ""):
        raise Problem("--account is the company's Google account, an address such as you@example.com", 2)
    if company_domain and domain_of(account) != company_domain:
        raise Problem(f"{account} isn't an account of the company's domain ({company_domain}): use one of "
                      f"@{company_domain}, so nothing is made in another company's Google", 3)


class Plan:
    """What is there and what would be made: the project, then each API."""

    def __init__(self, run, account: str, project: str, title: str, mail: bool, company=(), held=()):
        self.run, self.account, self.project, self.title = run, account, project, title
        self.apis = APIS + (MAIL_APIS if mail else ())
        self.company = list(company)            # [(address, words)]: the company's other Google accounts the lab knows
        self.held = [a for a in held if a != account and domain_of(a) == domain_of(account)]   # gcloud here holds these
        self.exists = False
        self.organisation = ""
        self.personal = consumer(account)       # External consent screen, no organisation
        self.missing: list = []
        self.steps: list = []                   # (words, argv)
        self.notes: list = []                   # said before the plan's yes

    def _json(self, argv: list):
        status, out, err = self.run(argv)
        if status != 0:
            return None, err or ""
        try:
            return (json.loads(out) if out.strip() else {}), ""
        except ValueError:
            return None, "gcloud's answer wasn't JSON"

    def read(self) -> "Plan":
        found, err = self._json(gcloud(self.account, "projects", "describe", self.project, "--format=json"))
        self.exists = found is not None
        if not self.exists and not unreadable(err):
            raise Problem(f"gcloud couldn't read the project {self.project} as {self.account}: {said(err)}", 4)
        if not self.exists:
            # gcloud says the same of an id nobody has and of a project another account made. Read it
            # as the company's other accounts gcloud here holds (same domain, named, read only).
            for other in self.held:
                if self._json(gcloud(other, "projects", "describe", self.project, "--format=json"))[0] is not None:
                    raise Problem(not_yours_words(self.project, self.account, self.company, opener=other), 3)
            if self.company:
                a, w = self.company[0]
                self.notes.append(f"{self.account} can't open a project {self.project}: either there is none yet, or another "
                                  f"account made it ({a}, {w}, may have). Making it tells: if the id is taken, nothing is "
                                  "made and this says what to do.")
        if self.exists and found.get("lifecycleState") not in (None, "ACTIVE"):
            raise Problem(f"the project {self.project} is {str(found.get('lifecycleState')).lower()}: restore it in the console, "
                          "or name another with --project", 3)
        if not self.personal and (not self.exists or not (found.get("parent") or {}).get("id")):
            # A Workspace account sees its organisation; a personal one (or one with no Workspace
            # at all) sees none, and a project of its has no organisation parent: no Internal there.
            orgs, _ = self._json(gcloud(self.account, "organizations", "list", "--format=json"))
            ids = [str(o.get("name", "")).removeprefix("organizations/") for o in orgs or [] if isinstance(o, dict)]
            self.organisation = ids[0] if len(ids) == 1 and not self.exists else ""
            self.personal = orgs is not None and not ids
        if not self.exists:
            create = ["projects", "create", self.project, f"--name={self.title}"]
            if self.organisation:
                create.append(f"--organization={self.organisation}")
            self.steps.append((f"make the project {self.project} (\"{self.title}\")"
                               + (f" under the organisation {self.organisation}" if self.organisation
                                  else " with no organisation (a personal Google account has none)" if self.personal else ""),
                               gcloud(self.account, *create)))
            self.missing = list(self.apis)
        else:
            on, err = self._json(gcloud(self.account, "services", "list", "--enabled", f"--project={self.project}",
                                        "--format=json", billing=self.project))
            if on is None:
                raise Problem(f"gcloud couldn't list the project's APIs: {said(err)}", 4)
            names = {str(s.get("config", {}).get("name") or str(s.get("name", "")).rsplit("/", 1)[-1])
                     for s in on if isinstance(s, dict)}
            self.missing = [a for a in self.apis if a not in names]
        if self.missing:
            self.steps.append(("turn on " + ", ".join(API_NAMES[a] for a in self.missing),
                               gcloud(self.account, "services", "enable", *self.missing, f"--project={self.project}")))
        return self


def apply(plan: Plan, say) -> None:
    """Each step in order; an API call billed to the project itself when gcloud's default quota
    project refuses it (never the person's other project). A failed step stops the rest."""
    for words, argv in plan.steps:
        status, _out, err = plan.run(argv)
        if status != 0 and "USER_PROJECT_DENIED" in (err or "") and "--billing-project" not in " ".join(argv):
            status, _out, err = plan.run([*argv, f"--billing-project={plan.project}"])
        if status != 0:
            if "already in use" in (err or "") or "ALREADY_EXISTS" in (err or ""):
                raise Problem(not_yours_words(plan.project, plan.account, plan.company), 3)
            raise Problem(f"couldn't {words}: {said(err)}. Nothing after it was done; run this again", 3)
        say(f"  done: {words}")


def public_base(store_url: str) -> str:
    """The receiver's public https address for Google's redirect: the store's own when this
    computer reached it at a public name over https, else PUBLIC_BASE. Never a .local (or other
    private) name, an address or plain http: Google refuses those ("must end with a public
    top-level domain")."""
    import ipaddress
    import urllib.parse

    u = urllib.parse.urlsplit(store_url or "")
    host = (u.hostname or "").lower().rstrip(".")
    try:
        ipaddress.ip_address(host)
        return PUBLIC_BASE
    except ValueError:
        pass
    if u.scheme != "https" or "." not in host or host.rsplit(".", 1)[-1] in PRIVATE_TLDS:
        return PUBLIC_BASE
    return f"https://{u.netloc.rsplit('@', 1)[-1]}"


def console_steps(project: str, store_url: str, company_title: str, personal: bool = False, account: str = "") -> list:
    """The consent screen and the two clients, which have no gcloud command: the console's pages
    for this project, and what to choose on each. The web client's redirect is the receiver's
    public address (public_base), never the LAN name the store was reached at. A personal account
    (`personal`) has no Workspace, so its consent screen is External, with the account itself as
    a test user, published In production."""
    callback = f"{public_base(store_url)}/v1/connect/google/callback"
    app = f"{company_title} agents"
    if personal:
        consent = [
            ("The consent screen", f"{CONSOLE}/auth/branding?project={project}",
             [f"Get Started. App name: \"{app}\"; support email: yours. Next.",
              "Audience: External (a personal Google account has no Internal). Next. Contact information: your address. Next.",
              "Agree to the User Data Policy, Continue, Create."]),
            ("Who may sign in, and for how long", f"{CONSOLE}/auth/audience?project={project}",
             [f"Under Test users, Add users: {account or 'your own address'}. Save.",
              "Under Publishing status, press Publish app, then Confirm: it says In production. "
              "Left in Testing, Google ends the lab's sign-in after 7 days.",
              "Don't press Prepare for verification: the app is yours alone, for your own mailbox."]),
        ]
    else:
        consent = [
            ("The consent screen", f"{CONSOLE}/auth/branding?project={project}",
             [f"Get Started. App name: \"{app}\"; support email: yours. Next.",
              "Audience: Internal. Next. Contact information: your address. Next.",
              "Agree to the User Data Policy, Continue, Create. An Internal app lists no scopes and needs no review."]),
        ]
    return consent + [
        ("The two clients", f"{CONSOLE}/auth/clients?project={project}",
         [f"Create Client: Web application, named \"lab sign-in\". Under Authorized redirect URIs add {callback}. "
          "Create, then Download JSON at once (Google may not show the secret again).",
          "Create Client again: Desktop app, named \"this computer's sign-in\". Leave \"Use this client for an AI-powered "
          "agent\" unticked. Create, then Download JSON."]),
    ]


def unverified_words(company_title: str) -> str:
    """What a personal account's sign-in shows, and the two clicks past it."""
    return (f"Google will show \"Google hasn't verified this app\" at the sign-in: that is your own app ({company_title} agents). "
            f"Click Advanced, then \"Go to {company_title} agents (unsafe)\", then tick every permission it lists and Continue.")


def downloads_dir(environ=os.environ) -> str:
    """The downloads folder: XDG's (~/.config/user-dirs.dirs) when set, else ~/Downloads."""
    home = environ.get("HOME") or os.path.expanduser("~")
    cfg = os.path.join(environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "user-dirs.dirs")
    try:
        with open(cfg, encoding="utf-8") as f:
            for line in f:
                m = re.match(r'\s*XDG_DOWNLOAD_DIR\s*=\s*"(.*)"\s*$', line)
                if m:
                    return m.group(1).replace("$HOME", home)
    except OSError:
        pass
    return os.path.join(home, "Downloads")


def client_files(project: str, folder: str) -> dict:
    """{"web": path, "desktop": path}: the newest `client_secret_*.json` of each kind in `folder`
    whose project is `project` (a file of another project is never picked)."""
    found: dict = {}
    paths = sorted(glob.glob(os.path.join(folder, "client_secret_*.json")), key=lambda p: os.path.getmtime(p), reverse=True)
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
        except (OSError, ValueError):
            continue
        for key, kind in (("web", "web"), ("installed", "desktop")):
            part = doc.get(key) if isinstance(doc, dict) else None
            if isinstance(part, dict) and part.get("project_id") == project and kind not in found:
                found[kind] = path
    return found


def login(account: str) -> int:
    """`gcloud auth login ACCOUNT` in this terminal: Google's page in the browser, for that account.
    The terminal is put back after, however it ends (lib/bromigos_term.py). gcloud opens the page
    through bromigos-open-url (BROWSER), so nothing from the browser lands in this terminal."""
    import bromigos_browser as B
    import bromigos_term as T

    try:
        with T.child_screen():
            return subprocess.run(["gcloud", "auth", "login", account], check=False, env=B.quiet_env()).returncode
    except FileNotFoundError:
        return 127


__all__ = ["APIS", "CONSUMER_DOMAINS", "MAIL_APIS", "Plan", "Problem", "active_account", "apply", "check_account", "client_files",
           "company_accounts", "console_steps", "consumer", "unverified_words", "public_base", "default_project", "choose_project", "domain_of", "downloads_dir", "gcloud", "login",
           "not_yours_words", "restore_account", "run_program", "signed_in", "unreadable"]

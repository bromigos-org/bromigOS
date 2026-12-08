"""`bromigos connect google setup`: a company's Google sign-in made from nothing, once.

Before a company's Google Workspace can be connected (`bromigos connect google`), the company
needs its own Google Cloud project with four APIs on, an Internal consent screen, and two
sign-in clients the lab holds: a Web application client (Google sends the browser back to the
lab) and a Desktop app client (back to this computer). This command does that with the
founder's gcloud sign-in on this computer:

  * every gcloud call names the account (`--account`), never this computer's default one, and
    the command says "Using A, project P" first, so it never acts as another company's account;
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


def default_project(company: str) -> str:
    """`<company>-agents`, cut to Google's 30 characters, ending in a letter or digit."""
    return f"{company}-agents"[:30].rstrip("-")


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

    def __init__(self, run, account: str, project: str, title: str, mail: bool):
        self.run, self.account, self.project, self.title = run, account, project, title
        self.apis = APIS + (MAIL_APIS if mail else ())
        self.exists = False
        self.organisation = ""
        self.missing: list = []
        self.steps: list = []                   # (words, argv)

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
        if not self.exists and "does not exist" not in err and "PERMISSION_DENIED" not in err and "not found" not in err.lower():
            raise Problem(f"gcloud couldn't read the project {self.project} as {self.account}: {said(err)}", 4)
        if self.exists and found.get("lifecycleState") not in (None, "ACTIVE"):
            raise Problem(f"the project {self.project} is {str(found.get('lifecycleState')).lower()}: restore it in the console, "
                          "or name another with --project", 3)
        if not self.exists:
            orgs, _ = self._json(gcloud(self.account, "organizations", "list", "--format=json"))
            ids = [str(o.get("name", "")).removeprefix("organizations/") for o in orgs or [] if isinstance(o, dict)]
            self.organisation = ids[0] if len(ids) == 1 else ""
            create = ["projects", "create", self.project, f"--name={self.title}"]
            if self.organisation:
                create.append(f"--organization={self.organisation}")
            self.steps.append((f"make the project {self.project} (\"{self.title}\")"
                               + (f" under the organisation {self.organisation}" if self.organisation else ""),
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
                raise Problem(f"the project id {plan.project} is taken by someone else's project: choose another with --project", 3)
            raise Problem(f"couldn't {words}: {said(err)}. Nothing after it was done; run this again", 3)
        say(f"  done: {words}")


def console_steps(project: str, store_url: str, company_title: str) -> list:
    """The consent screen and the two clients, which have no gcloud command: the console's pages
    for this project, and what to choose on each."""
    callback = f"{store_url.rstrip('/')}/v1/connect/google/callback"
    return [
        ("The consent screen", f"{CONSOLE}/auth/branding?project={project}",
         [f"Get Started. App name: \"{company_title} agents\"; support email: yours. Next.",
          "Audience: Internal. Next. Contact information: your address. Next.",
          "Agree to the User Data Policy, Continue, Create. An Internal app lists no scopes and needs no review."]),
        ("The two clients", f"{CONSOLE}/auth/clients?project={project}",
         [f"Create Client: Web application, named \"lab sign-in\". Under Authorized redirect URIs add {callback}. "
          "Create, then Download JSON at once (Google may not show the secret again).",
          "Create Client again: Desktop app, named \"this computer's sign-in\". Leave \"Use this client for an AI-powered "
          "agent\" unticked. Create, then Download JSON."]),
    ]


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
    The terminal is put back after, however it ends (lib/bromigos_term.py)."""
    import bromigos_term as T

    try:
        with T.child_screen():
            return subprocess.run(["gcloud", "auth", "login", account], check=False).returncode
    except FileNotFoundError:
        return 127


__all__ = ["APIS", "MAIL_APIS", "Plan", "Problem", "apply", "check_account", "client_files", "console_steps",
           "default_project", "domain_of", "downloads_dir", "gcloud", "login", "run_program", "signed_in"]

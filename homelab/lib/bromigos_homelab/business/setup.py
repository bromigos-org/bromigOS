"""`bromigos business setup FILE control-repo|runner-app|app-permission`: the GitHub steps only an owner of
the business's organisation can take, guided one at a time (docs/business.md, "Owner steps").

Each step checks first and says what it found; it opens GitHub's own page for what only a
person can do there, waits, then reads GitHub again to see that it was done. Nothing is
taken on trust:

  control-repo     the business's control repository (`github.control_repo`): made private on
                   GitHub's own new-repository page, filled in, then read back (a public one
                   is refused), and its id, its owner's id and its default branch added to
                   the manifest where it lacks them.
  runner-app       the App the business's runner lane registers with (`github.runner_app`):
                   made from GitHub's new-App page with exactly its two permissions
                   (self-hosted runners: write, metadata: read) and no webhook, installed on
                   the organisation, its private key read from the file GitHub offered and
                   written with its id and installation to the Vault path the manifest names
                   (`vault kv put`, the key as a file argument, never printed), checked there
                   as metadata, and its slug, id and installation added to the manifest.
  app-permission   an App of the organisation lacks a permission (by default the runner
                   App's self-hosted runners: write): GitHub's permissions page, then the
                   organisation's approval of the change, then GitHub's answer again.

Acts with your own `gh` login (an owner of the organisation) and your own Vault login, and says
which first. `--check` changes nothing. Standard library, PyYAML and the `gh` and `vault`
commands only.
"""
import argparse
import json
import os
from pathlib import Path
import re
import time
import urllib.parse

import yaml

from .. import guidedprovision as GP
from .. import secretstore
from . import engine as E, manifest as M, yamltext

RUNNER_PERMISSIONS = {"organization_self_hosted_runners": "write", "metadata": "read"}
LEVELS = {"read": 1, "write": 2, "admin": 3}
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,33}")
PERMISSION = re.compile(r"([a-z_]{2,60})=(read|write|admin)")
KEY_HEAD = "-----BEGIN RSA PRIVATE KEY-----"
REPO_NAME = re.compile(r"[A-Za-z0-9._-]{1,100}")


class Refused(Exception):
    """A step can't go on; `code` is the command's exit status (docs/business.md)."""

    def __init__(self, words, code=3):
        super().__init__(words)
        self.words = words
        self.code = code


class Terminal(GP.Terminal):
    """The guided terminal, and GitHub's pages opened in the browser. With --json the guided
    words go to stderr, so stdout holds the one JSON answer."""

    def __init__(self, to_stderr=False):
        self.to_stderr = to_stderr

    def say(self, text=""):
        import sys
        print(text, file=sys.stderr if self.to_stderr else sys.stdout, flush=True)

    def open(self, url):
        import webbrowser
        try:
            opened = webbrowser.open(url)
        except Exception:                       # noqa: BLE001 - no browser is a normal case
            opened = False
        self.say(("  Your browser opened: " if opened else "  Open this in your browser: ") + url)


def downloads_dir(environ=os.environ):
    home = environ.get("HOME") or str(Path.home())
    cfg = Path(environ.get("XDG_CONFIG_HOME") or Path(home) / ".config") / "user-dirs.dirs"
    try:
        for line in cfg.read_text(encoding="utf-8").splitlines():
            m = re.match(r'\s*XDG_DOWNLOAD_DIR\s*=\s*"(.*)"\s*$', line)
            if m:
                return Path(m.group(1).replace("$HOME", home))
    except OSError:
        pass
    return Path(home) / "Downloads"


def key_file(folder, slug, since=0.0):
    """The newest `<slug>.<date>.private-key.pem` GitHub offered, written after `since`."""
    found = []
    for path in Path(folder).glob(f"{slug}.*.private-key.pem"):
        try:
            st = path.stat()
            with path.open(encoding="ascii", errors="replace") as f:
                head = f.readline().strip()
        except OSError:
            continue
        if st.st_mtime >= since and head == KEY_HEAD:
            found.append((st.st_mtime, path))
    return max(found)[1] if found else None


def new_repo_url(org, name, description):
    """GitHub's new-repository page, filled in: the organisation as owner, the name, private."""
    q = {"owner": org, "name": name, "visibility": "private", "description": description}
    return "https://github.com/new?" + urllib.parse.urlencode(q)


def new_app_url(org, name, permissions):
    """GitHub's new-App page for the organisation, filled in: private, no webhook, exactly these
    permissions (GitHub's documented query parameters)."""
    q = {"name": name, "url": f"https://github.com/{org}", "public": "false", "webhook_active": "false",
         "description": "The lab's runner lane registers its runners with this App."}
    q.update(permissions)
    return f"https://github.com/organizations/{urllib.parse.quote(org)}/settings/apps/new?" + urllib.parse.urlencode(q)


class Setup:
    def __init__(self, doc, path, term=None, check=False, folder=None, wait_s=900):
        self.doc, self.path = doc, Path(path) if path else None
        self.answer = None
        self.term = term or Terminal()
        self.check = check
        self.folder = Path(folder) if folder else downloads_dir()
        self.wait_s = wait_s
        self.org = doc["github"]["org"]

    # ---- GitHub, with the person's own gh login
    def gh(self, *args):
        code, out, err = self.term.run(["gh", "api", *args])
        if code != 0:
            return None, (err or out or "").strip().splitlines()[-1:] or ["no answer"]
        try:
            return json.loads(out) if out.strip() else {}, None
        except ValueError:
            return None, ["gh's answer wasn't JSON"]

    def who(self, what="make and install its Apps"):
        me, err = self.gh("user")
        if me is None:
            raise Refused("gh isn't signed in here (`gh auth login`), or GitHub didn't answer: " + err[0], 3)
        member, _ = self.gh(f"user/memberships/orgs/{self.org}")
        if not member or member.get("role") != "admin" or member.get("state") != "active":
            raise Refused(f"{me.get('login')} isn't an owner of {self.org} on GitHub: only an owner can {what}", 3)
        self.term.say(f"Acting as {me.get('login')} (an owner of {self.org}) with your own gh login.")
        return me.get("login")

    def installations(self):
        doc, err = self.gh(f"orgs/{self.org}/installations?per_page=100")
        if doc is None:
            raise Refused(f"GitHub didn't list {self.org}'s installed Apps: {err[0]}", 4)
        rows = doc.get("installations", []) if isinstance(doc, dict) else []
        return {r.get("app_slug"): r for r in rows if isinstance(r, dict) and r.get("app_slug")}

    def lacks(self, inst, wanted):
        have = (inst or {}).get("permissions") or {}
        return {k: v for k, v in wanted.items() if LEVELS.get(have.get(k), 0) < LEVELS[v]}

    def wait_for(self, what, test):
        """Ask the person to do `what`, then read GitHub until `test()` holds, or they stop."""
        while True:
            self.term.wait("  " + what)
            got = test()
            if got:
                return got
            self.term.say("  GitHub doesn't show it yet. Check the page, then go on.")

    # ---- control-repo
    def repo(self, name):
        """The repository on GitHub, or None while GitHub says it isn't there (404)."""
        doc, err = self.gh(f"repos/{self.org}/{name}")
        if doc is None:
            if "404" in err[0] or "Not Found" in err[0]:
                return None
            raise Refused(f"GitHub didn't answer for {self.org}/{name}: {err[0]}", 4)
        return doc if isinstance(doc, dict) and doc.get("id") else None

    def control_repo(self):
        cr = self.doc["github"].get("control_repo") or {}
        name = cr.get("name") or ""
        if not REPO_NAME.fullmatch(name):
            raise Refused("github.control_repo.name names the control repository (letters, digits, dots, dashes, "
                          "underscores): add it to the manifest first", 2)
        self.who("make its repositories")
        full = f"{self.org}/{name}"
        self.term.say(f"The control repository {full}: private, its fleet's workflows and settings, nothing personal in it.")
        repo = self.repo(name)
        if repo is None:
            self.term.say(f"  ○ {full} isn't on GitHub yet.")
            if self.check:
                self.term.say("Checked only: nothing was changed. Without --check it opens GitHub's page to make it.")
                return 1
            self.term.say("  GitHub's new-repository page opens, filled in. On it:")
            self.term.say(f"  1. Owner: {self.org}. Repository name: {name}.")
            self.term.say("  2. Private.")
            self.term.say("  3. Leave \"Add a README file\", .gitignore and licence off (None): the engine fills it.")
            self.term.say("  4. Create repository.")
            self.term.open(new_repo_url(self.org, name, f"{self.doc.get('name') or self.doc['id']}'s ghosts: the control repository"))
            repo = self.wait_for("Make it.", lambda: self.repo(name))
        if repo.get("private") is not True:
            raise Refused(f"{full} is public. A control repository is private: on GitHub, {full} > Settings > "
                          "Danger Zone > Change visibility > Make private, then run this again", 3)
        owner = repo.get("owner") or {}
        if (owner.get("login") or "").lower() != self.org.lower() or not owner.get("id"):
            raise Refused(f"GitHub says {full} belongs to {owner.get('login')!r}, not {self.org}", 3)
        repo_id, owner_id, branch = str(repo["id"]), str(owner["id"]), repo.get("default_branch") or "main"
        self.term.say(f"  ● {full} is there and private: repository {repo_id}, owner {owner_id}, default branch {branch}.")
        self.answer = {"repository": full, "id": repo_id, "owner_id": owner_id, "default_branch": branch, "private": True}
        if self.path is None:
            # No manifest (the personal space has none): the ids, for the lab's pull request to name.
            self.term.say(f"  repositoryOwnerId: \"{owner_id}\"   repositoryId: \"{repo_id}\"   repository: {full}   defaultBranch: {branch}")
            self.term.say("Checked only: nothing was changed." if self.check else
                          f"Done. Next: the engine into {full} (`bromigos business engine take FILE --to REF`, or the lab's own take).")
            return 0
        if self.check:
            want = {"org_id": owner_id, "id": repo_id, "default_branch": branch}
            have = {"org_id": self.doc["github"].get("org_id"), "id": cr.get("id"), "default_branch": cr.get("default_branch")}
            missing = [k for k in want if have[k] is None]
            differ = [k for k in want if have[k] is not None and str(have[k]) != want[k]]
            if missing:
                self.term.say(f"  ○ {self.path.name} lacks " + ", ".join(missing) + ".")
            if differ:
                self.term.say(f"  ▲ {self.path.name} says otherwise for " + ", ".join(differ) + ".")
            self.term.say("Checked only: nothing was changed.")
            return 1 if missing or differ else 0
        return self.repo_manifest(name, repo_id, owner_id, branch)

    def repo_manifest(self, name, repo_id, owner_id, branch):
        """The organisation's id and the repository's id and default branch into the manifest, where
        it lacks them; a value it has that differs is said, not changed."""
        rendered = yaml.safe_dump({"github": {"org_id": owner_id, "control_repo": {"name": name, "id": repo_id, "default_branch": branch}}},
                                  sort_keys=False)
        text = self.path.read_text(encoding="utf-8")
        try:
            new, added, differs = E.add_settings(text, rendered, name=self.path.name)
        except OSError as e:
            raise Refused(f"{e} (github.org_id \"{owner_id}\", github.control_repo.id \"{repo_id}\", "
                          f"default_branch {branch})", 2) from None
        if new is not None:
            self.path.write_text(new, encoding="utf-8")
            self.term.say(f"  ● Added to {self.path.name}: {', '.join(added)}.")
        if differs:
            self.term.say(f"  ▲ {self.path.name} says otherwise for {', '.join(differs)}: GitHub says org {owner_id}, "
                          f"repository {repo_id}, default branch {branch}. Change them there.")
        self.term.say(f"Done. Next: `bromigos business engine take {self.path} --to REF`, which fills the repository "
                      "with the engine as a pull request.")
        return 0 if not differs else 1

    # ---- runner-app
    def runner_app(self):
        ra = self.doc["github"].get("runner_app") or {}
        if ra.get("shared_lab_app"):
            self.term.say(f"{self.doc['id']}'s lane uses the lab's own runner App (github.runner_app.shared_lab_app): "
                          "nothing to set up here.")
            return 0
        m = secretstore.REF.match(ra.get("secret") or "")
        if not m or m.group(1) != "vault" or "#" in m.group(2) or "/" not in m.group(2):
            raise Refused("github.runner_app.secret must be vault:<mount>/<path> (no #field): the lane reads the App's "
                          "three keys there", 2)
        vault_path = m.group(2)
        slug = ra.get("slug") or f"{self.doc['id']}-runners"[:34].rstrip("-")
        if not SLUG.fullmatch(slug):
            raise Refused(f"github.runner_app.slug {slug!r} isn't a GitHub App slug", 2)
        self.who()
        self.term.say(f"The runner App {slug} on {self.org}, its keys at {vault_path} in Vault.")
        inst = self.installations().get(slug)
        if inst is None:
            self.term.say(f"  ○ {slug} isn't installed on {self.org}.")
            if self.check:
                self.term.say("Checked only: nothing was changed. Without --check it opens GitHub's page to make it.")
                return 1
            self.term.say("  GitHub's page to make it opens, filled in: private, no webhook, self-hosted runners: write.")
            self.term.say("  1. Create GitHub App (keep the name, or note the one GitHub gives).")
            self.term.say("  2. On the App's page: Private keys > Generate a private key (your browser saves a .pem).")
            self.term.say(f"  3. Install App > {self.org} > All repositories (or the business's) > Install.")
            started = time.time() - 5
            self.term.open(new_app_url(self.org, slug, RUNNER_PERMISSIONS))
            inst = self.wait_for("Do all three.", lambda: self.installations().get(slug))
        else:
            started = 0.0
            self.term.say(f"  ● {slug} is installed (installation {inst.get('id')}).")
        missing = self.lacks(inst, RUNNER_PERMISSIONS)
        if missing:
            self.term.say("  ○ It lacks " + ", ".join(f"{k}: {v}" for k, v in missing.items()) + ".")
            if self.check:
                self.term.say("Checked only: nothing was changed. `bromigos business setup FILE app-permission` asks for it.")
                return 1
            inst = self.permission(slug, inst, missing)
        app_id, inst_id = inst.get("app_id"), inst.get("id")
        meta = self.metadata(vault_path)
        if meta and self.check:
            self.term.say(f"  ● Vault has {vault_path} (version {meta.get('current_version')}).")
        elif self.check:
            self.term.say(f"  ○ Vault has nothing at {vault_path} yet.")
        if self.check:
            self.term.say("Checked only: nothing was changed.")
            return 0 if meta else 1
        if meta:
            if not self.term.yes(f"  Vault already has {vault_path} (version {meta.get('current_version')}). Replace it with "
                                 f"this App's id, installation and a key from GitHub?"):
                self.term.say("  Kept what Vault has.")
                return self.manifest(slug, app_id, inst_id)
        key = key_file(self.folder, slug, started)
        while key is None:
            self.term.say(f"  No {slug}.*.private-key.pem in {self.folder}"
                          + (" written since this run started" if started else "") + ".")
            self.term.say(f"  On https://github.com/organizations/{self.org}/settings/apps/{slug}: Private keys > Generate a private key.")
            self.term.wait("  ")
            key = key_file(self.folder, slug, started)
        self.term.say(f"  Found the key GitHub offered: {key.name}.")
        before = time.time()
        code, _out, err = self.term.run(["vault", "kv", "put", vault_path, f"github_app_id={app_id}",
                                         f"github_app_installation_id={inst_id}", f"github_app_private_key=@{key}"])
        if code != 0:
            raise Refused(f"Vault refused the write to {vault_path}: {(err or '').strip().splitlines()[-1:] or ['no reason']}"
                          " (your own Vault login writes it)", 3)
        meta = self.metadata(vault_path)
        if not meta or (self.written(meta) or 0) < before - 60:
            raise Refused(f"Vault took the write, but its metadata at {vault_path} doesn't show it", 4)
        self.term.say(f"  ● Vault has {vault_path}: version {meta.get('current_version')}, with the App's id, installation and key.")
        if self.term.yes(f"  Delete {key.name} from this computer now (Vault keeps the key)?"):
            key.unlink(missing_ok=True)
            self.term.say("  Deleted.")
        return self.manifest(slug, app_id, inst_id)

    def metadata(self, path):
        code, out, _err = self.term.run(["vault", "kv", "metadata", "get", "-format=json", path])
        if code != 0:
            return None
        try:
            data = json.loads(out).get("data") or {}
        except (ValueError, AttributeError):
            return None
        version = data.get("current_version") or 0
        live = (data.get("versions") or {}).get(str(version)) or {}
        return data if version and not live.get("destroyed") and not live.get("deletion_time") else None

    @staticmethod
    def written(meta):
        import datetime as dt
        m = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d+)?Z", meta.get("updated_time") or "")
        if not m:
            return None
        return dt.datetime.fromisoformat(m.group(1) + (m.group(2) or ".0")[:7] + "+00:00").timestamp()

    def manifest(self, slug, app_id, inst_id):
        """The App's slug, id and installation into the manifest, where it lacks them; a value it
        has that differs is said, not changed."""
        rendered = yaml.safe_dump({"github": {"runner_app": {"slug": slug, "app_id": int(app_id), "installation_id": int(inst_id)}}},
                                  sort_keys=False)
        text = self.path.read_text(encoding="utf-8")
        new, added, differs = E.add_settings(text, rendered, name=self.path.name)
        if new is not None:
            self.path.write_text(new, encoding="utf-8")
            self.term.say(f"  ● Added to {self.path.name}: {', '.join(added)}.")
        if differs:
            self.term.say(f"  ▲ {self.path.name} says otherwise for {', '.join(differs)}: GitHub says {slug}, app {app_id}, "
                          f"installation {inst_id}. Change them there.")
        self.term.say(f"Done. Next: `bromigos business render {self.path} --target lab --diff`, then its pull request.")
        return 0 if not differs else 1

    # ---- app-permission
    def permission(self, slug, inst, missing):
        """Ask for `missing` on the App's permissions page, then the organisation's approval."""
        org = urllib.parse.quote(self.org)
        self.term.say(f"  The App's permissions page opens: set {', '.join(f'{k} to {v}' for k, v in missing.items())}, "
                      "then Save changes.")
        self.term.open(f"https://github.com/organizations/{org}/settings/apps/{slug}/permissions")
        self.term.say(f"  Then approve the change for {self.org}: Review request > Accept new permissions.")
        self.term.open(f"https://github.com/organizations/{org}/settings/installations/{inst.get('id')}")
        got = self.wait_for("Save, then accept.", lambda: (lambda i: i if i and not self.lacks(i, missing) else None)(
            self.installations().get(slug)))
        self.term.say(f"  ● GitHub says {slug} now has " + ", ".join(f"{k}: {got['permissions'][k]}" for k in missing) + ".")
        return got

    def app_permission(self, slug, wanted):
        self.who()
        inst = self.installations().get(slug)
        if inst is None:
            raise Refused(f"no App named {slug} is installed on {self.org}", 3)
        missing = self.lacks(inst, wanted)
        if not missing:
            self.term.say(f"  ● {slug} has " + ", ".join(f"{k}: {inst['permissions'].get(k)}" for k in wanted) + ".")
            return 0
        self.term.say(f"  ○ {slug} lacks " + ", ".join(f"{k}: {v}" for k, v in missing.items()) + ".")
        if self.check:
            self.term.say("Checked only: nothing was changed.")
            return 1
        self.permission(slug, inst, missing)
        return 0


UNSET = {"runner-app": {("github", "runner_app", "slug"), ("github", "runner_app", "app_id"), ("github", "runner_app", "installation_id")},
         "control-repo": {("github", "org_id"), ("github", "control_repo", "id")}}
UNSET["app-permission"] = UNSET["runner-app"]


def load_for_setup(path, load, step="runner-app"):
    """The manifest, valid but for what this step writes (the runner App's slug, id and
    installation; the control repository's id and its organisation's): a manifest for a business
    whose App or repository isn't made yet."""
    unset = UNSET.get(step, set())
    try:
        return M.load(path), None
    except M.ManifestError as e:
        if not e.problems or any(tuple(p.path) not in unset for p in e.problems):
            return load(path, False)
        doc, _lines = yamltext.load(Path(path).read_text(encoding="utf-8"))
        return M.with_defaults(doc), None


REPO_FULL = re.compile(r"([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9._-]{1,100})")


def main(args, load):
    """`bromigos business setup` (cli.py parses; `load` reads the manifest and says what's wrong).
    `setup control-repo --repo ORG/NAME` needs no manifest."""
    if args.step is None:
        args.file, args.step = None, args.file
    if args.file is None:
        m = REPO_FULL.fullmatch(args.repo or "")
        if args.step != "control-repo" or not m:
            print("bromigos business setup: without a manifest, only `control-repo --repo ORG/NAME` "
                  "(for example: bromigos business setup control-repo --repo bromigos-org/personal)", flush=True)
            return 2
        doc = {"id": m.group(2), "name": m.group(2), "github": {"org": m.group(1), "control_repo": {"name": m.group(2)}}}
    else:
        if args.repo:
            print("bromigos business setup: --repo is for the form without a manifest; the manifest names the repository", flush=True)
            return 2
        doc, code = load_for_setup(args.file, load, args.step)
        if doc is None:
            return code
    term = getattr(args, "term", None) or Terminal(to_stderr=args.json)
    s = Setup(doc, args.file, term=term, check=args.check, folder=args.from_dir)
    try:
        if args.step == "runner-app":
            return s.runner_app()
        if args.step == "control-repo":
            code = s.control_repo()
            if args.json:
                print(json.dumps({"ok": code == 0, **(s.answer or {"repository": f"{s.org}/{doc['github']['control_repo']['name']}",
                                                                      "exists": False})}), flush=True)
            return code
        ra = doc["github"].get("runner_app") or {}
        slug = args.app or ra.get("slug") or f"{doc['id']}-runners"
        wanted = dict(PERMISSION.fullmatch(p).groups() for p in args.permission) if args.permission else dict(
            organization_self_hosted_runners="write")
        if not SLUG.fullmatch(slug):
            raise Refused(f"{slug!r} isn't a GitHub App slug", 2)
        return s.app_permission(slug, wanted)
    except Refused as e:
        if args.json:
            print(json.dumps({"ok": False, "error": e.words}), flush=True)
        else:
            print(f"bromigos business setup: {e.words}", flush=True)
        return e.code
    except GP.Stop as e:
        print(str(e).replace("bromigos lab provision", "bromigos business setup " + " ".join(x for x in (args.file, args.step) if x) + (f" --repo {args.repo}" if args.repo else "")))
        return 3


def add_parser(sub, load):
    st = sub.add_parser("setup", help="an owner's GitHub steps for the business, guided: open the page, wait, check GitHub")
    st.add_argument("file", metavar="FILE", help="the business's manifest (none for `control-repo --repo ORG/NAME`)")
    st.add_argument("step", nargs="?", choices=("control-repo", "runner-app", "app-permission"))
    st.add_argument("--repo", metavar="ORG/NAME", help="control-repo without a manifest: the repository to make (e.g. bromigos-org/personal)")
    st.add_argument("--json", action="store_true", help="control-repo: one JSON answer on stdout (the ids), the guided words on stderr")
    st.add_argument("--app", metavar="SLUG", help="app-permission: the App (default: the runner App)")
    st.add_argument("--permission", action="append", metavar="NAME=LEVEL",
                    type=lambda v: v if PERMISSION.fullmatch(v) else (_ for _ in ()).throw(argparse.ArgumentTypeError("NAME=read|write|admin")),
                    help="app-permission: what it must have (repeatable; default organization_self_hosted_runners=write)")
    st.add_argument("--from", dest="from_dir", metavar="DIR", help="where GitHub's key file was saved (default: your downloads)")
    st.add_argument("--check", action="store_true", help="say what is there and what isn't; change nothing")
    st.set_defaults(func=lambda a: main(a, load))

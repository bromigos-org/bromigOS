"""`bromigos lab identity add NAME`: one of the platform's admin-made service identities
(the platform repository's identity/kratos/service-identities/NAME.json), made ready in
one step, in order:

  1. its password in Vault, where the definition's `password_in_vault` says: a new random
     one, written only when there is none (never over one that is there), with your own
     Vault login ($VAULT_TOKEN, else ~/.vault-token). Never shown;
  2. the identity in the account system, by the platform's own seeder
     (identity/deploy/gcp/seed-vault-identity.sh NAME, with your gcloud sign-in), which
     prints the identity's uid: the `sub` the lab names it by;
  3. its Vault policy and sign-in role, by the lab repository's own playbook
     (ansible/playbooks/services/vault.yml --tags TAG), checked first with --check.

Without --apply it changes nothing: it says what each step would do, checks what each
needs, and runs the playbook's own --check. With --apply it does the three, stopping at
the first that fails; run it again after a failure: each step is safe to repeat (a
password already in Vault is kept, never replaced). Before them, with --apply, it checks
your gcloud sign-in and, when it has expired, runs `gcloud auth login` here first.

It needs no checkouts of yours: it fetches the platform and lab repositories itself, into
~/.cache/bromigos/repos/, newest from GitHub each run (offline: the copy it has, and how
old it is). Your own checkouts are never touched. The playbook's output is cut to what it
adds or changes and any failure.

    bromigos lab identity add NAME [--vault-tag TAG] [--apply]
                                    [--platform PATH] [--homelab PATH]

  --vault-tag TAG   the playbook's tag for the identity's policy and role (desk-check for
                    desk-check-<company>); else the definition's metadata_public.vault_tag;
                    with neither, step 3 is left out and said so
  --platform PATH   use this folder for the platform repository, as it is (else
                    $BROMIGOS_PLATFORM_REPO; else bromigos's own up-to-date copy)
  --homelab PATH    the same for the lab repository ($BROMIGOS_HOMELAB_REPO)
Vault's address: $VAULT_ADDR, else the overlay's endpoints.vault; its CA is $VAULT_CACERT
or ~/.config/homelab/homelab-ca.crt.

`bromigos lab identity client CLIENT_ID`: one of the platform's sign-in clients whose secret
lives in the lab's Vault (identity/hydra/clients/CLIENT_ID.json with metadata.secret_in_vault,
such as homelab-forgejo for the lab forge), made ready in one step, in order:

  1. its secret in Vault, where secret_in_vault says: a new random one, written only when
     there is none (never over one that is there), with your own Vault login. Never shown;
  2. the client in the account system with that secret, by the platform's own script
     (identity/deploy/gcp/seed-vault-client.sh CLIENT_ID, with your gcloud sign-in).

    bromigos lab identity client CLIENT_ID [--apply] [--platform PATH]

Without --apply it changes nothing and says what each step would do. Both steps are safe to
repeat: an existing secret is kept, and the client is created or replaced with it.

Exit status: 0 done (or, without --apply, everything ready), 1 a step failed, 2 a bad
option or a definition that isn't there, 3 something a step needs is missing.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.request

from . import labvault, playbook  # noqa: F401  (playbook: run_step's runner, reached through here by the tests)

HOME = os.path.expanduser("~")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
TAG = labvault.TAG
VAULT_REF = re.compile(r"(homelab/arc/[A-Za-z0-9/_-]{1,200}) ([A-Za-z0-9_-]{1,64})")
SEEDER = os.path.join("identity", "deploy", "gcp", "seed-vault-identity.sh")
CLIENT_SEEDER = os.path.join("identity", "deploy", "gcp", "seed-vault-client.sh")
# A client's secret in the lab's Vault: "secret/homelab/<path> <field>" (metadata.secret_in_vault).
CLIENT_VAULT_REF = re.compile(r"secret/(homelab/[A-Za-z0-9/_-]{1,200}) ([A-Za-z0-9_-]{1,64})")
PLAYBOOK = labvault.PLAYBOOK
SEEDER_NEEDS = ("node", "npm", "gcloud", "vault", "bash")
OK, FAILED, BAD, MISSING = labvault.OK, labvault.FAILED, labvault.BAD, labvault.MISSING
# One Stop for both commands: the lab's Vault step (labvault) raises it too.
Stop = labvault.Stop


def say(words):
    print(f"bromigos lab identity: {words}")


# ------------------------------------------------------------------ where things are

def _overlay(key):
    try:
        import bromigos_private
    except ImportError:
        return ""
    return str(bromigos_private.get(key, "") or "")


def repo(given, env, name, fetch=None):
    """The repository's files: --NAME PATH or $ENV as given, else bromigos's own copy, fetched
    newest from GitHub (managedrepos). Never asks."""
    return labvault.repo(given, env, name, fetch, say=say)


# ------------------------------------------------------------------ gcloud

def gcloud_account(platform):
    """The account the platform's own deploy config names (identity/deploy/gcp/config.sh's
    ACCOUNT), or "" for gcloud's active one."""
    config = os.path.join(platform, "identity", "deploy", "gcp", "config.sh")
    if not os.path.isfile(config):
        return ""
    try:
        p = subprocess.run(["bash", "-c", 'source "$1" >/dev/null 2>&1; printf %s "${ACCOUNT-}"', "_", config],
                           capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL, cwd=platform)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    account = p.stdout.strip()
    return account if re.fullmatch(r"[A-Za-z0-9._%+@-]{1,200}", account or "") else ""


def gcloud_signed_in(account):
    args = ["gcloud", "auth", "print-access-token", "--quiet"] + (["--account", account] if account else [])
    try:
        return subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def gcloud_login(account):
    """`gcloud auth login` on this terminal: the user's own sign-in, on their own computer. gcloud
    opens Google's page through bromigos-open-url (BROWSER), so nothing from the browser lands here."""
    from . import opener
    return subprocess.run(["gcloud", "auth", "login"] + ([account] if account else []), env=opener.quiet_env()).returncode == 0


def ensure_gcloud(platform, signed_in=gcloud_signed_in, login=gcloud_login, tty=None):
    """The seeder's gcloud sign-in, fresh: checked quietly; expired, signed in again here."""
    account = gcloud_account(platform)
    if signed_in(account):
        return
    who = account or "your account"
    if not (sys.stdin.isatty() if tty is None else tty):
        raise Stop(f"your gcloud sign-in ({who}) has expired, and this isn't a terminal to sign in again on: "
                   f"run it in a terminal and it signs you in first")
    say(f"your gcloud sign-in ({who}) has expired: signing you in again (gcloud opens your browser)")
    if not login(account) or not signed_in(account):
        raise Stop(f"gcloud's sign-in didn't finish ({who}); nothing was changed. Run this again to retry")
    say("gcloud: signed in")


def definition(platform, name):
    path = os.path.join(platform, "identity", "kratos", "service-identities", f"{name}.json")
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise Stop(f"the platform has no service identity {name} (no {os.path.relpath(path, platform)}): "
                   "its definition is a pull request to the platform first", BAD) from None
    except (OSError, ValueError) as error:
        raise Stop(f"{path} could not be read ({type(error).__name__})", BAD) from None
    match = VAULT_REF.fullmatch(str(data.get("password_in_vault") or ""))
    if data.get("key") != name or not match:
        raise Stop(f"{path}: its key must be {name} and its password_in_vault \"homelab/arc/<path> <field>\"", BAD)
    tag = (data.get("metadata_public") or {}).get("vault_tag") if isinstance(data.get("metadata_public"), dict) else None
    return {"path": "secret/" + match.group(1), "field": match.group(2), "tag": str(tag or "")}


# ------------------------------------------------------------------ Vault

def vault_addr():
    addr = os.environ.get("VAULT_ADDR", "") or _overlay("endpoints.vault")
    if not addr:
        raise Stop("no Vault: set VAULT_ADDR or endpoints.vault in your private overlay (bromigos-private edit)")
    return addr.rstrip("/")


def vault_token():
    token = os.environ.get("VAULT_TOKEN", "").strip()
    if not token:
        try:
            with open(os.path.join(HOME, ".vault-token"), encoding="utf-8") as handle:
                token = handle.read().strip()
        except OSError:
            token = ""
    if not token:
        raise Stop("you aren't logged in to Vault: run `vault login`, then this again")
    return token


def vault_call(addr, token, method, path, body=None):
    """(status, JSON) of one Vault call, the lab's CA trusted; never prints a value."""
    req = urllib.request.Request(addr + path, method=method, headers={"X-Vault-Token": token},
                                 data=None if body is None else json.dumps(body).encode())
    if body is not None:
        req.add_header("Content-Type", "application/json")
    ctx = None
    if addr.startswith("https:"):
        ca = os.environ.get("VAULT_CACERT") or os.path.join(HOME, ".config/homelab/homelab-ca.crt")
        ctx = ssl.create_default_context(cafile=ca if os.path.isfile(ca) else None)
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as answer:
            raw = answer.read()
            return answer.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as error:
        return error.code, {}
    except (OSError, ValueError) as error:
        raise Stop(f"couldn't reach Vault at {addr} ({type(error).__name__})") from None


def _kv(path, part):
    mount, _, sub = path.partition("/")
    return f"/v1/{mount}/{part}/{sub}"


def password_state(vault, path, field):
    """'there' (the entry has the field), 'missing' (no entry), or 'no_field' (an entry
    without it: never overwritten here)."""
    status, body = vault("GET", _kv(path, "data"))
    if status == 404:
        return "missing"
    if status == 403:
        raise Stop(f"your Vault login may not read {path} (or it has expired: `vault login`)")
    if status != 200:
        raise Stop(f"Vault answered {status} for {path}", FAILED)
    try:
        value = body["data"]["data"].get(field)
    except (KeyError, TypeError, AttributeError):
        value = None
    return "there" if isinstance(value, str) and value.strip() else "no_field"


def make_password(vault, path, field):
    """A new random password in a new entry (cas 0: never over one that is there)."""
    status, _ = vault("POST", _kv(path, "data"), {"options": {"cas": 0}, "data": {field: secrets.token_urlsafe(32)}})
    if status in (200, 204):
        return "made"
    if status == 400:
        return "kept"
    if status == 403:
        raise Stop(f"your Vault login may not write {path}")
    raise Stop(f"Vault answered {status} writing {path}", FAILED)


# ------------------------------------------------------------------ the steps

def run_step(args, cwd):
    """One step's own program. The seeder's output goes straight to the terminal (it prints
    the identity's uid; nothing it prints is a secret); the playbook's is cut to what it adds
    or changes and any failure (playbook.run)."""
    if args and args[0] == "ansible-playbook":
        return labvault.run_playbook(args, cwd, say=say)
    return subprocess.run(args, cwd=cwd).returncode


def add(argv, vault=None, run=run_step, which=shutil.which, fetch=None, gcloud=None):
    opts = {"apply": False, "vault-tag": "", "platform": "", "homelab": ""}
    args, name = list(argv), ""
    while args:
        a = args.pop(0)
        if a == "--apply":
            opts["apply"] = True
        elif a in ("--vault-tag", "--platform", "--homelab") and args:
            opts[a[2:]] = args.pop(0)
        elif not a.startswith("-") and not name:
            name = a
        else:
            raise Stop(f"unknown option {a[:40]}: bromigos lab identity add NAME [--vault-tag TAG] [--apply]", BAD)
    if not NAME.fullmatch(name):
        raise Stop("name the identity as the platform's file does: bromigos lab identity add desk-check-example-co", BAD)
    platform = repo(opts["platform"], "BROMIGOS_PLATFORM_REPO", "platform", fetch)
    found = definition(platform, name)
    tag = opts["vault-tag"] or found["tag"]
    if tag and not TAG.fullmatch(tag):
        raise Stop(f"--vault-tag {tag[:40]}: the playbook's tag, such as desk-check", BAD)
    homelab = repo(opts["homelab"], "BROMIGOS_HOMELAB_REPO", "homelab", fetch) if tag else ""
    if vault is None:
        addr, token = vault_addr(), vault_token()
        vault = lambda method, path, body=None: vault_call(addr, token, method, path, body)  # noqa: E731
    # What every step needs, before any of them changes anything.
    seeder = os.path.join(platform, SEEDER)
    if not os.path.isfile(seeder):
        raise Stop(f"the platform repository ({platform}) has no {SEEDER}")
    missing = [tool for tool in SEEDER_NEEDS + (("ansible-playbook",) if tag else ()) if not which(tool)]
    if missing:
        raise Stop(f"this needs {', '.join(missing)} on this computer (and your gcloud sign-in as a project owner)")
    ansible_dir = os.path.join(homelab, "ansible") if tag else ""
    if tag and not os.path.isfile(os.path.join(ansible_dir, PLAYBOOK)):
        raise Stop(f"the lab repository ({homelab}) has no ansible/{PLAYBOOK}")
    apply = opts["apply"]
    if apply:
        (gcloud or ensure_gcloud)(platform)
    say(f"{name}: {'doing' if apply else 'checking, changing nothing (--apply does it)'}")

    # 1. its password in Vault
    state = password_state(vault, found["path"], found["field"])
    if state == "no_field":
        raise Stop(f"{found['path']} is there without the field {found['field']}: it is never overwritten here; "
                   "add the field yourself, or remove the entry", FAILED)
    if state == "there":
        say(f"1. the password: already there, kept (Vault, {found['path']} {found['field']})")
    elif apply:
        made = make_password(vault, found["path"], found["field"])
        say(f"1. the password: made in Vault at {found['path']} ({found['field']}), never shown" if made == "made"
            else f"1. the password: already there, kept (Vault, {found['path']} {found['field']})")
    else:
        say(f"1. the password: would be made in Vault at {found['path']} ({found['field']}), random, never shown")

    # 2. the identity in the account system
    if apply:
        say(f"2. the identity: the platform's seeder ({SEEDER} {name}); it prints the identity's uid")
        if run(["bash", seeder, name], platform) != 0:
            say("2. the identity: the seeder failed (its own words are above). Nothing after it was done")
            return FAILED
    else:
        say(f"2. the identity: would be made or updated by the platform's seeder ({SEEDER} {name}), "
            "with your gcloud sign-in; it prints the identity's uid")

    # 3. its Vault policy and sign-in role
    if not tag:
        say("3. its Vault policy and role: no --vault-tag and none in the definition: left out")
        return OK
    say(f"3. its Vault policy and role: the lab's playbook, --tags {tag}, checked first (--check)")
    if labvault.playbook_step(tag, ansible_dir, apply, run, say=say, step="3. ") != OK:
        return FAILED
    if not apply:
        say("ready: run it again with --apply")
        return OK
    say(f"done: {name} has its password, its identity and its Vault role. The uid the seeder printed is the one the lab names it by")
    return OK


def client_definition(platform, client_id):
    path = os.path.join(platform, "identity", "hydra", "clients", f"{client_id}.json")
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise Stop(f"the platform has no sign-in client {client_id} (no {os.path.relpath(path, platform)}): "
                   "its definition is a pull request to the platform first", BAD) from None
    except (OSError, ValueError) as error:
        raise Stop(f"{path} could not be read ({type(error).__name__})", BAD) from None
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    match = CLIENT_VAULT_REF.fullmatch(str(meta.get("secret_in_vault") or ""))
    if data.get("client_id") != client_id or not match or meta.get("placeholder"):
        raise Stop(f"{path}: its client_id must be {client_id}, it must not be a placeholder, and its "
                   "metadata.secret_in_vault \"secret/homelab/<path> <field>\"", BAD)
    return {"path": "secret/" + match.group(1), "field": match.group(2)}


def client(argv, vault=None, run=run_step, which=shutil.which, fetch=None, gcloud=None):
    opts = {"apply": False, "platform": ""}
    args, client_id = list(argv), ""
    while args:
        a = args.pop(0)
        if a == "--apply":
            opts["apply"] = True
        elif a == "--platform" and args:
            opts["platform"] = args.pop(0)
        elif not a.startswith("-") and not client_id:
            client_id = a
        else:
            raise Stop(f"unknown option {a[:40]}: bromigos lab identity client CLIENT_ID [--apply]", BAD)
    if not NAME.fullmatch(client_id):
        raise Stop("name the client as the platform's file does: bromigos lab identity client homelab-forgejo", BAD)
    platform = repo(opts["platform"], "BROMIGOS_PLATFORM_REPO", "platform", fetch)
    found = client_definition(platform, client_id)
    if vault is None:
        addr, token = vault_addr(), vault_token()
        vault = lambda method, path, body=None: vault_call(addr, token, method, path, body)  # noqa: E731
    seeder = os.path.join(platform, CLIENT_SEEDER)
    if not os.path.isfile(seeder):
        raise Stop(f"the platform repository ({platform}) has no {CLIENT_SEEDER}")
    missing = [tool for tool in SEEDER_NEEDS if not which(tool)]
    if missing:
        raise Stop(f"this needs {', '.join(missing)} on this computer (and your gcloud sign-in as a project owner)")
    apply = opts["apply"]
    if apply:
        (gcloud or ensure_gcloud)(platform)
    say(f"{client_id}: {'doing' if apply else 'checking, changing nothing (--apply does it)'}")

    # 1. its secret in Vault
    state = password_state(vault, found["path"], found["field"])
    if state == "no_field":
        raise Stop(f"{found['path']} is there without the field {found['field']}: it is never overwritten here; "
                   "add the field yourself, or remove the entry", FAILED)
    if state == "there":
        say(f"1. the secret: already there, kept (Vault, {found['path']} {found['field']})")
    elif apply:
        made = make_password(vault, found["path"], found["field"])
        say(f"1. the secret: made in Vault at {found['path']} ({found['field']}), never shown" if made == "made"
            else f"1. the secret: already there, kept (Vault, {found['path']} {found['field']})")
    else:
        say(f"1. the secret: would be made in Vault at {found['path']} ({found['field']}), random, never shown")

    # 2. the client in the account system
    if not apply:
        say(f"2. the client: would be created or replaced by the platform's script ({CLIENT_SEEDER} {client_id}), "
            "with that secret and your gcloud sign-in")
        say("ready: run it again with --apply")
        return OK
    say(f"2. the client: the platform's script ({CLIENT_SEEDER} {client_id})")
    if run(["bash", seeder, client_id], platform) != 0:
        say("2. the client: the script failed (its own words are above). Run this again after the fix")
        return FAILED
    say(f"done: {client_id} is in the account system with its secret from Vault; the lab reads the same secret")
    return OK


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help") or "--help" in argv or "-h" in argv:
        print(__doc__.strip())
        return OK if argv else BAD
    if argv[0] not in ("add", "client"):
        print("bromigos lab identity: the verbs are add and client. bromigos lab identity --help", file=sys.stderr)
        return BAD
    try:
        return (client if argv[0] == "client" else add)(argv[1:])
    except Stop as stop:
        print(f"bromigos lab identity: {stop.words}", file=sys.stderr)
        return stop.code

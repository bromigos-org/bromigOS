"""`bromigos lab sandbox setup`: the owner's one command for the sandbox VECTOR (the lab repository's
docs/sandbox.md, "The sandbox's lead and VECTOR" and "The VECTOR proof").

The sandbox VECTOR is a second VECTOR whose one owner is the sandbox tester, a test person, so the
lab proves VECTOR end to end with nobody real. What it needs that only you may do, in order, each
with your own credentials:

  1. Vault: the lab's own Vault playbook for the tags `builders` (the builders may make the
     sandbox VECTOR's entry), `vector-delegation` (its bridge reads the tester's grant) and
     `sandbox-vector-proof` (the proof's own role), as `bromigos lab vault apply TAG` does, with
     your own Vault login;
  2. the model gateway's keys, as `bromigos lab gateway-keys` does (the sandbox lead's
     `sandbox-lead`, the lab's own models only);
  3. the sandbox's secrets that nobody chooses, made when missing with your own Vault login (32
     random bytes each, in memory, into Vault on stdin, never shown or logged): the sandbox VECTOR's
     entry (its Matrix password, its identity's and store's keys, its stub brain's key, its switch)
     and the tester's Matrix recovery key. A field that is there is kept, never replaced
     (scripts/sandbox-secrets.sh stays only as the fallback for a lost one);
  4. the sandbox VECTOR's Matrix account (`@vector-sandbox:brodec.ai` as the lab repository
     names it), with that password from Vault. Sign-up
     on the homeserver is closed, so it is made the way an admin makes an account there: the
     command `!admin users create-user`, sent into the admin room `#admins:<server>` as you,
     signed in with your own Matrix password (typed here, never kept). The command and the
     server's answer are redacted from the room right after, so the password doesn't stay in its
     history. Then it signs in once as the bot, to prove the password and set its display name;
  5. the sandbox tester's BRODEC record: `users/<the tester's account id>` in the platform's
     Firestore, with your own gcloud login: the one --gcloud-account names, else the first
     signed-in one bromigos-org lets read (the active first; it never changes which is active),
     said by name. The platform's `brodecMatrixToken` gives a Matrix
     sign-in only to an account with that document (or an admins/ entry): this writes it with one
     field, `sandboxTester: true`, and nothing else. No callsign, so no public profile: a public
     profile (profiles/<callsign>) is made only by claiming a username. The platform's own
     trigger adds the signed-in-only card operatives/<id> with the id alone.

Without --apply it changes nothing and says what it would do. Running it again is safe: each step
says what is already in place and changes nothing there.

    bromigos lab sandbox setup [--apply] [--homelab PATH] [--gcloud-account ACCOUNT]

  --apply                do it (else only check and say)
  --homelab PATH         the lab repository, as it is (else $BROMIGOS_HOMELAB_REPO; else bromigos's
                         own up-to-date copy)
  --gcloud-account NAME  the gcloud login for the platform's Firestore (else the first signed-in one
                         that may read bromigos-org's, the active first)

One run does it all. After it, the tester (a builder signed in as it) runs `bromigos company setup
sandbox`; scripts/sandbox-secrets.sh is only the builders' fallback for a lost secret.

Exit status: 0 done (or, without --apply, ready), 1 a step failed, 2 a bad option, 3 something it
needs is missing.
"""
from __future__ import annotations

import getpass as _getpass
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from . import labgatewaykeys, labvault

OK, FAILED, BAD, MISSING = labvault.OK, labvault.FAILED, labvault.BAD, labvault.MISSING
Stop = labvault.Stop
VAULT_TAGS = ("builders", "vector-delegation", "sandbox-vector-proof")
INSTANCE = os.path.join("helm", "brodec-vector", "instances", "sandbox.yaml")
BRIDGE_VALUES = os.path.join("helm", "brodec-vector", "values.yaml")
STORE_VALUES = os.path.join("helm", "session-store", "values.yaml")
BOT_FIELDS = ("password", "recovery_key", "store_key", "api_server_key", "on")
TESTER_ENTRY = "homelab/arc/sandbox/tester"
FIRESTORE = "https://firestore.googleapis.com/v1/projects/{project}/databases/(default)/documents"
GCP_PROJECT = "bromigos-org"
TIMEOUT_S = 30
REPLY_WAIT_S = 30
_MXID = re.compile(r"@[a-z0-9._=/+-]{1,200}:[a-z0-9.-]{1,200}")
_SUB = re.compile(r"[A-Za-z0-9_-]{1,128}")


def say(words):
    print(f"bromigos lab sandbox: {words}")


# ------------------------------------------------------------------ what the lab repository says

def _read(homelab, path):
    try:
        with open(os.path.join(homelab, path), encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        raise Stop(f"the lab repository has no {path}: the sandbox VECTOR isn't merged there yet (homelab #1086)") from None


def block(text, key):
    """The indented lines (and comments) under a top-level `key:` of a values file."""
    m = re.search(rf"^{re.escape(key)}:\s*(?:#.*)?\n((?:(?:[ \t]+.*|\s*#.*|)\n)*)", text, re.M)
    return m.group(1) if m else ""


def facts(homelab):
    """The sandbox VECTOR's Matrix ID, its Vault entry, the homeserver, the owner's Matrix ID and
    the tester's account id, read from the lab repository's own files (never typed here)."""
    instance = _read(homelab, INSTANCE)
    bridge = _read(homelab, BRIDGE_VALUES)
    store = _read(homelab, STORE_VALUES)
    bot = re.search(r"^\s+user:\s*\"?(@[^\"\s]+)\"?", block(instance, "matrix"), re.M)
    entry = re.search(r"^\s+account:\s*(\S+)", block(instance, "vault"), re.M)
    device = re.search(r"^\s+deviceName:\s*\"([^\"]+)\"", block(instance, "matrix"), re.M)
    home = re.search(r"^\s+homeserver:\s*(\S+)", block(bridge, "matrix"), re.M)
    owner = re.search(r"^allow:\s*\"?(@[^\"\s,]+)\"?", bridge, re.M)
    tenant = re.search(r"^  sandbox:\s*\n(?:    .*\n)*?\s+- \{sub: ([A-Za-z0-9_-]+), role: owner\}", store, re.M)
    found = {"bot": bot and bot.group(1), "entry": entry and entry.group(1), "homeserver": home and home.group(1),
             "owner": owner and owner.group(1), "tester": tenant and tenant.group(1),
             "display": (device.group(1) if device else "VECTOR (sandbox)").replace(" (sandbox)", "") + " (sandbox)"}
    for key in ("bot", "owner"):
        if not (found[key] and _MXID.fullmatch(found[key])):
            raise Stop(f"the lab repository doesn't say the {key}'s Matrix ID plainly")
    if not (found["tester"] and _SUB.fullmatch(found["tester"])):
        raise Stop("the lab repository's session store names no sandbox owner (the tester)")
    if not (found["entry"] and found["entry"].startswith("homelab/arc/sandbox/")):
        raise Stop("the sandbox VECTOR's Vault entry isn't under homelab/arc/sandbox/")
    if not (found["homeserver"] or "").startswith("https://"):
        raise Stop("the lab repository names no https:// homeserver")
    found["server"] = found["bot"].split(":", 1)[1]
    found["localpart"] = found["bot"][1:].split(":", 1)[0]
    return found


# ------------------------------------------------------------------ the outside world (each replaceable in tests)

class World:
    """HTTP, Vault, gcloud and the password prompt. Tests give stand-ins for each."""

    run = staticmethod(subprocess.run)

    def http(self, method, url, body=None, token=None):
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Accept": "application/json", "Content-Type": "application/json",
                                              "User-Agent": "bromigos-lab-sandbox"})
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
                raw = r.read(1 << 20)
                return r.status, (json.loads(raw) if raw.strip() else {})
        except urllib.error.HTTPError as e:
            raw = e.read(1 << 16)
            try:
                return e.code, (json.loads(raw) if raw.strip() else {})
            except ValueError:
                return e.code, {}
        except (urllib.error.URLError, OSError) as e:
            raise Stop(f"{urllib.parse.urlsplit(url).netloc} didn't answer ({type(e).__name__})") from None

    def vault_entry(self, path):
        """One entry's fields, with your own Vault login, into memory (never shown); None when there is
        no such entry. Any other answer stops, with Vault's own words (they carry no value)."""
        if not shutil.which("vault"):
            raise Stop("this needs the vault command on this computer")
        p = self.run(["vault", "kv", "get", "-mount=secret", "-format=json", path], capture_output=True, text=True,
                     stdin=subprocess.DEVNULL, timeout=TIMEOUT_S)
        if p.returncode == 0:
            try:
                data = (json.loads(p.stdout or "{}").get("data") or {}).get("data")
            except ValueError:
                raise Stop(f"Vault's answer for secret/{path} wasn't the entry it should be") from None
            return dict(data) if isinstance(data, dict) else None
        if "no value found" in (p.stderr or "").lower():
            return None
        raise Stop(f"Vault didn't read secret/{path} with your login: {_vault_words(p)}")

    def vault_field(self, path, field):
        """A field of one entry, into memory; None when it, or its entry, isn't there."""
        value = (self.vault_entry(path) or {}).get(field)
        return value if isinstance(value, str) and value.strip() else None

    def vault_set(self, path, field, value):
        """One field into one entry with your own Vault login, the value on stdin (never argv). An entry
        that is there gets a patch, which keeps its other fields; one that isn't is put whole, as JSON on
        stdin (2026-12-15: a patch of an entry not there yet failed, and the refusal was swallowed)."""
        if self.vault_entry(path) is None:
            argv, stdin = ["vault", "kv", "put", "-mount=secret", path, "-"], json.dumps({field: value})
        else:
            argv, stdin = ["vault", "kv", "patch", "-mount=secret", path, f"{field}=-"], value
        p = self.run(argv, input=stdin, capture_output=True, text=True, timeout=TIMEOUT_S)
        if p.returncode != 0:
            raise Stop(f"Vault refused to write {field} into secret/{path} with your login: {_vault_words(p)}")

    def gcloud_accounts(self):
        """gcloud's signed-in accounts, the active one first; it never changes which one is active."""
        if not shutil.which("gcloud"):
            raise Stop("this needs gcloud on this computer, signed in as a platform admin")
        p = subprocess.run(["gcloud", "auth", "list", "--format=json"], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=TIMEOUT_S)
        try:
            rows = json.loads(p.stdout or "[]") if p.returncode == 0 else []
        except ValueError:
            rows = []
        rows = [r for r in rows if isinstance(r, dict) and r.get("account")]
        rows.sort(key=lambda r: r.get("status") != "ACTIVE")
        return [r["account"] for r in rows]

    def gcloud_token(self, account):
        if not shutil.which("gcloud"):
            raise Stop("this needs gcloud on this computer, signed in as a platform admin")
        args = ["gcloud", "auth", "print-access-token"] + (["--account", account] if account else [])
        p = subprocess.run(args, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT_S)
        if p.returncode != 0 or not p.stdout.strip():
            raise Stop("gcloud has no fresh login: `gcloud auth login` (a platform admin), then this again")
        return p.stdout.strip()

    def gcloud_account(self, account):
        if account:
            return account
        p = subprocess.run(["gcloud", "config", "get-value", "account"], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=TIMEOUT_S) if shutil.which("gcloud") else None
        return (p.stdout.strip() if p and p.returncode == 0 else "") or "gcloud's active login"

    def password(self, prompt):
        return _getpass.getpass(prompt)

    def vault_apply(self, argv):
        return labvault.apply(argv)

    def gateway_keys(self, argv):
        return labgatewaykeys.keys(argv)

    def tty(self):
        return sys.stdout.isatty()


# ------------------------------------------------------------------ Matrix

def _vault_words(p):
    """The first line of what the vault command said on failing: its own words, never a value."""
    for line in ((p.stderr or "") + "\n" + (p.stdout or "")).splitlines():
        line = line.strip()
        if line and not line.startswith(("*", "URL:")):
            return line[:200]
    return f"exit {p.returncode}"


def _login(world, hs, user, password, device):
    status, body = world.http("POST", f"{hs}/_matrix/client/v3/login", {
        "type": "m.login.password", "identifier": {"type": "m.id.user", "user": user}, "password": password,
        "initial_device_display_name": device})
    return (body.get("access_token") if status == 200 else None), status, body.get("errcode")


def _logout(world, hs, token):
    world.http("POST", f"{hs}/_matrix/client/v3/logout", {}, token)


def _q(text):
    return urllib.parse.quote(text, safe="")


def secrets_step(world, f, apply):
    """The sandbox's secrets that nobody chooses, made here when missing (32 random bytes as hex, in
    memory, into Vault on stdin, never shown): the sandbox VECTOR's entry (its Matrix password, its
    identity's and store's keys, its stub brain's key, its switch) and the tester's Matrix recovery
    key. A field that is there is kept, never replaced. scripts/sandbox-secrets.sh is only the
    fallback, for a lost field."""
    wanted = [(f["entry"], field) for field in BOT_FIELDS] + [(TESTER_ENTRY, "matrix_recovery_key")]
    missing = [(path, field) for path, field in wanted if not world.vault_field(path, field)]
    if not missing:
        say(f"3. the sandbox's secrets in Vault (secret/{f['entry']}, the tester's Matrix recovery key): in place, kept")
        return "done"
    names = ", ".join(f"{field} in secret/{path}" for path, field in missing)
    if not apply:
        say(f"3. would make the bot's password and the sandbox's other missing secrets in Vault: {names} (never shown)")
        return "would"
    for path, field in missing:
        world.vault_set(path, field, secrets.token_hex(32))
    say(f"3. made in Vault with your login (never shown): {names}")
    return "done"


def bot_step(world, f, apply):
    """The sandbox VECTOR's Matrix account: there and signing in with Vault's password, or made."""
    hs, bot = f["homeserver"].rstrip("/"), f["bot"]
    password = world.vault_field(f["entry"], "password")
    if not password:
        say(f"4. {bot}: would be made once its password is in Vault (step 3)" if not apply else
            f"4. {bot}: no password in Vault secret/{f['entry']} after step 3")
        return "would" if not apply else "failed"
    token, status, _ = _login(world, hs, bot, password, "bromigos lab sandbox (signed out at once)")
    if token:
        status, profile = world.http("GET", f"{hs}/_matrix/client/v3/profile/{_q(bot)}/displayname", token=token)
        named = status == 200 and profile.get("displayname") == f["display"]
        if apply and not named:
            world.http("PUT", f"{hs}/_matrix/client/v3/profile/{_q(bot)}/displayname", {"displayname": f["display"]}, token)
        _logout(world, hs, token)
        say(f"4. {bot}: in place, and Vault's password signs in" + ("" if named else
            (f"; its display name set to {f['display']}" if apply else f"; would set its display name to {f['display']}")))
        return "done" if apply or named else "would"
    status, _ = world.http("GET", f"{hs}/_matrix/client/v3/profile/{_q(bot)}")
    if status == 200:
        say(f"4. {bot}: exists, but Vault's password doesn't sign in: nothing changed. "
            f"Its password is set by an admin: `!admin users reset-password {f['localpart']}` in #admins:{f['server']}")
        return "failed"
    if not apply:
        say(f"4. {bot}: not made yet: would make it in #admins:{f['server']} as you (your Matrix password asked for), "
            "then redact the command, then sign in once as it")
        return "would"
    return make_bot(world, f, password)


def make_bot(world, f, password):
    hs, bot, admins = f["homeserver"].rstrip("/"), f["bot"], f"#admins:{f['server']}"
    mine = world.password(f"Your Matrix password ({f['owner']}), for {admins}: ")
    if not mine:
        say("4. no password given: the account isn't made")
        return "failed"
    token, status, errcode = _login(world, hs, f["owner"], mine, "bromigos lab sandbox setup (signed out at once)")
    mine = None
    if not token:
        say(f"4. your Matrix sign-in was refused ({status} {errcode or ''}): the account isn't made")
        return "failed"
    try:
        status, room = world.http("GET", f"{hs}/_matrix/client/v3/directory/room/{_q(admins)}", token=token)
        room_id = room.get("room_id") if status == 200 else None
        if not room_id:
            say(f"4. {admins} isn't found ({status}): the account isn't made")
            return "failed"
        status, _ = world.http("GET", f"{hs}/_matrix/client/v3/rooms/{_q(room_id)}/state/m.room.encryption/", token=token)
        if status == 200:
            say(f"4. {admins} is encrypted, so the server can't read a command sent from here. The one paste: "
                "`bromigos lab sandbox setup --admin-command | wl-copy`, paste it into the room, then --apply again")
            return "failed"
        server_bot = f"@{f['server'].split('.')[0]}:{f['server']}"
        command = f"!admin users create-user {f['localpart']} {password}"
        status, sent = world.http("PUT", f"{hs}/_matrix/client/v3/rooms/{_q(room_id)}/send/m.room.message/"
                                  f"bromigos-sandbox-{secrets.token_hex(8)}", {"msgtype": "m.text", "body": command}, token)
        command = None
        if status != 200 or not sent.get("event_id"):
            say(f"4. the admin room refused the command ({status}): the account isn't made")
            return "failed"
        answer = _answer(world, hs, room_id, sent["event_id"], server_bot, token)
        for event in [sent["event_id"]] + ([answer["event_id"]] if answer else []):
            world.http("PUT", f"{hs}/_matrix/client/v3/rooms/{_q(room_id)}/redact/{_q(event)}/bromigos-{secrets.token_hex(8)}",
                       {"reason": "it carried a password"}, token)
        words = (answer or {}).get("body", "")
        if not answer:
            say(f"4. the server didn't answer in {REPLY_WAIT_S} s; the command is redacted. Run this again: it checks first")
            return "failed"
        if "created" not in words.lower():
            say("4. the server didn't make it (its answer, redacted from the room, said no account was created)")
            return "failed"
    finally:
        _logout(world, hs, token)
    token, status, _ = _login(world, hs, bot, password, "bromigos lab sandbox (signed out at once)")
    password = None
    if not token:
        say(f"4. {bot}: made, but Vault's password doesn't sign in ({status})")
        return "failed"
    world.http("PUT", f"{hs}/_matrix/client/v3/profile/{_q(bot)}/displayname", {"displayname": f["display"]}, token)
    _logout(world, hs, token)
    say(f"4. {bot}: made in {admins} (the command and the answer redacted), Vault's password signs in, "
        f"display name {f['display']}")
    return "done"


def _answer(world, hs, room_id, after, server_bot, token, wait_s=None, sleep=time.sleep):
    """The server bot's answer to our command: {event_id, body}, never shown."""
    deadline = time.monotonic() + (REPLY_WAIT_S if wait_s is None else wait_s)
    while True:
        status, page = world.http("GET", f"{hs}/_matrix/client/v3/rooms/{_q(room_id)}/messages?dir=b&limit=20", token=token)
        events = page.get("chunk") or [] if status == 200 else []
        for e in events:
            if e.get("event_id") == after:
                break
            if e.get("sender") == server_bot and e.get("type") == "m.room.message":
                return {"event_id": e.get("event_id"), "body": (e.get("content") or {}).get("body") or ""}
        if time.monotonic() >= deadline:
            return None
        sleep(2)


# ------------------------------------------------------------------ the tester's record

def profile_step(world, f, apply, account):
    """users/<tester> in the platform's Firestore: one field, no callsign, no public profile."""
    uid = f["tester"]
    base = FIRESTORE.format(project=GCP_PROJECT)
    # The gcloud login that may read the platform's Firestore: the one named, else each signed-in
    # one in turn, the active first, never changing which is active (2026-12-15: the active one
    # was NOLGIA's, and bromigos-org answered 403).
    tried = []
    for who in ([account] if account else world.gcloud_accounts()):
        try:
            token = world.gcloud_token(who)
        except Stop:
            tried.append(f"{who} (no fresh login)")
            continue
        status, doc = world.http("GET", f"{base}/users/{uid}", token=token)
        if status in (401, 403):
            tried.append(f"{who} ({status})")
            continue
        break
    else:
        say(f"5. no gcloud login here may read {GCP_PROJECT}'s Firestore" + (f": tried {', '.join(tried)}" if tried else
            ": none is signed in") + f". Sign in with your Bromigos account (`gcloud auth login`), or name it with "
            "--gcloud-account; nothing changed")
        return "failed"
    say(f"5. the platform's Firestore ({GCP_PROJECT}) as {who}" + (f", after {', '.join(tried)}" if tried else ""))
    if status == 200:
        public = "displayName" in (doc.get("fields") or {})
        say(f"5. the tester's BRODEC record users/{uid}: in place" + (
            "; it has a displayName, so it may have a public profile (not this command's doing; nothing changed)" if public else
            ", with no callsign (no public profile)"))
        return "done"
    if status != 404:
        say(f"5. the platform's Firestore answered {status} for users/{uid} (as {who}): nothing changed")
        return "failed"
    if not apply:
        say(f"5. the tester's BRODEC record users/{uid}: missing; would write it as {who} with one field, "
            "sandboxTester: true (no callsign, so no public profile)")
        return "would"
    status, _ = world.http("POST", f"{base}/users?documentId={uid}", {"fields": {"sandboxTester": {"booleanValue": True}}}, token)
    if status == 409:
        say(f"5. the tester's BRODEC record users/{uid}: in place (written meanwhile)")
        return "done"
    if status != 200:
        say(f"5. writing users/{uid} failed ({status}, as {who}): nothing changed")
        return "failed"
    say(f"5. the tester's BRODEC record users/{uid}: written as {who}, one field (sandboxTester: true); "
        "the platform's brodecMatrixToken now gives the tester a Matrix sign-in. No public profile")
    return "done"


# ------------------------------------------------------------------ the command

def setup(argv, world=None, fetch=None):
    world = world or World()
    opts, args = {"apply": False, "homelab": "", "account": "", "paste": False}, list(argv)
    while args:
        a = args.pop(0)
        if a == "--apply":
            opts["apply"] = True
        elif a == "--homelab" and args:
            opts["homelab"] = args.pop(0)
        elif a == "--gcloud-account" and args:
            opts["account"] = args.pop(0)
        elif a == "--admin-command":
            opts["paste"] = True
        else:
            raise Stop(f"unknown option {a[:40]}: bromigos lab sandbox setup [--apply] [--homelab PATH] [--gcloud-account NAME]", BAD)
    homelab = labvault.repo(opts["homelab"], "BROMIGOS_HOMELAB_REPO", "homelab", fetch)
    f = facts(homelab)
    if opts["paste"]:
        if world.tty():
            raise Stop("refusing to print a password to a terminal: pipe it (| wl-copy) and paste it into the admin room", BAD)
        password = world.vault_field(f["entry"], "password")
        if not password:
            raise Stop(f"no password in Vault secret/{f['entry']} yet: `bromigos lab sandbox setup --apply` makes it")
        sys.stdout.write(f"!admin users create-user {f['localpart']} {password}")
        return OK
    do = opts["apply"]
    say(("setting up" if do else "checking, changing nothing (--apply does it):") +
        f" the sandbox VECTOR {f['bot']}, its owner the sandbox tester ({f['tester']})")
    results = {}
    with_repo = ["--homelab", homelab] + (["--apply"] if do else [])
    for n, tag in enumerate(VAULT_TAGS, 1):
        say(f"1.{n} Vault, the playbook's tag {tag}")
        results[f"vault {tag}"] = _run(lambda: world.vault_apply([tag, *with_repo]))
    say("2. the model gateway's keys (the sandbox lead's sandbox-lead among them)")
    results["gateway keys"] = _run(lambda: world.gateway_keys(with_repo))
    results["secrets"] = _guard(lambda: secrets_step(world, f, do))
    results["bot account"] = _guard(lambda: bot_step(world, f, do))
    results["tester record"] = _guard(lambda: profile_step(world, f, do, opts["account"]))
    failed = [k for k, v in results.items() if v == "failed"]
    waits = [k for k, v in results.items() if v == "waits"]
    if failed:
        say("not done: " + ", ".join(failed) + " (each says why above); run this again once it's mended: it checks first")
        return FAILED
    if waits:
        say("waiting: " + ", ".join(waits))
        return MISSING
    if not do:
        say("ready: run it again with --apply")
        return OK
    say("done: every step is in place. Next, the tester (a builder signed in as it) runs `bromigos company setup sandbox`, "
        "then the switch-on pull request merges")
    return OK


def _run(step):
    try:
        return "done" if step() == OK else "failed"
    except Stop as stop:
        say(f"   {stop.words}")
        return "failed"


def _guard(step):
    try:
        return step()
    except Stop as stop:
        say(f"   {stop.words}")
        return "failed"


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help") or "--help" in argv or "-h" in argv:
        print(__doc__.strip())
        return OK if argv else BAD
    if argv[0] != "setup":
        print("bromigos lab sandbox: the one verb is setup. bromigos lab sandbox --help", file=sys.stderr)
        return BAD
    try:
        return setup(argv[1:])
    except Stop as stop:
        print(f"bromigos lab sandbox: {stop.words}", file=sys.stderr)
        return stop.code

"""`bromigos lab keys`: a key someone got from an outside provider (a GIF provider's API key,
for one), put into the lab's Vault where the lab's services read it, with your own Vault login.

The keys a person may type are named in the lab repository's vault/typed-keys.json: each one's
name, its Vault path and field, what it is, where it comes from and which service reads it.
Anything else is refused. In order:

  1. the lab repository: bromigos's own copy, fetched newest from GitHub into
     ~/.cache/bromigos/repos/homelab each run (offline: the copy it has, and how old it is);
  2. the key by its name in that list;
  3. your Vault login ($VAULT_TOKEN, else ~/.vault-token), and whether it may write the key's
     path (Vault's own capabilities check), and whether the key is there already;
  4. with --apply: the key, asked for here without showing it (or one line from a pipe, never
     an argument), checked against its shape, written to its field (any other fields of the
     entry are kept), then read back to check it landed. It shows only how the key ends.

A key that is there already is kept unless --replace is given. Without --apply it changes
nothing and asks for nothing.

    bromigos lab keys [list] [--homelab PATH]
    bromigos lab keys set NAME [--apply] [--replace] [--homelab PATH]

  --apply           ask for the key and store it (else only the checks, changing nothing)
  --replace         store over a key that is there (a new key from the provider)
  --homelab PATH    use this folder for the lab repository, as it is (else
                    $BROMIGOS_HOMELAB_REPO; else bromigos's own up-to-date copy)

Vault's address: $VAULT_ADDR, else the overlay's endpoints.vault; its CA is $VAULT_CACERT or
~/.config/homelab/homelab-ca.crt.

Exit status: 0 done (or, without --apply, ready), 1 Vault refused or the key didn't land,
2 a bad option, a name the list doesn't have or a key of the wrong shape, 3 something it needs
is missing (the lab repository, a Vault login, the right to write the path).
"""
from __future__ import annotations

import getpass
import json
import os
import re
import sys

from . import labidentity, labvault

LIST = os.path.join("vault", "typed-keys.json")
NAME = re.compile(r"[a-z][a-z0-9-]{0,47}")
PATH = re.compile(r"homelab/[A-Za-z0-9/_-]{1,200}")
FIELD = re.compile(r"[A-Za-z0-9_-]{1,64}")
# A key's own shape, when its entry gives none: one line, no spaces, 8 to 4096 printable characters.
ANY_KEY = r"[!-~]{8,4096}"
OK, FAILED, BAD, MISSING = labvault.OK, labvault.FAILED, labvault.BAD, labvault.MISSING
Stop = labvault.Stop


def say(words):
    print(f"bromigos lab keys: {words}")


# ------------------------------------------------------------------ the lab repository's list

def typed_keys(homelab):
    """{name: entry} from the lab repository's vault/typed-keys.json, each entry checked."""
    path = os.path.join(homelab, LIST)
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise Stop(f"the lab repository has no {LIST} yet: the keys a person may type are named there first") from None
    except (OSError, ValueError) as error:
        raise Stop(f"{LIST} could not be read ({type(error).__name__})", BAD) from None
    keys = {}
    for entry in data.get("keys", []) if isinstance(data, dict) else []:
        ok = isinstance(entry, dict) and NAME.fullmatch(str(entry.get("name", ""))) and PATH.fullmatch(str(entry.get("path", ""))) \
            and FIELD.fullmatch(str(entry.get("field", ""))) and isinstance(entry.get("what"), str)
        if not ok:
            raise Stop(f"{LIST}: each key is {{name, path (homelab/…), field, what, from, used_by, shape?}}", BAD)
        try:
            re.compile(entry.get("shape") or ANY_KEY)
        except re.error:
            raise Stop(f"{LIST}: {entry['name']}'s shape isn't a pattern", BAD) from None
        keys[entry["name"]] = entry
    return keys


# ------------------------------------------------------------------ Vault

def may_write(vault, path):
    """Whether your login may create or update the entry (Vault's capabilities-self)."""
    status, body = vault("POST", "/v1/sys/capabilities-self", {"paths": [f"secret/data/{path}"]})
    if status == 403:
        raise Stop("your Vault login was refused (it may have expired: `vault login`)")
    if status != 200:
        raise Stop(f"Vault answered {status} to the capabilities check", FAILED)
    caps = body.get(f"secret/data/{path}") or body.get("capabilities") or []
    return "root" in caps or bool({"create", "update"} & set(caps))


def entry(vault, path):
    """The entry's fields, or None when there's none."""
    status, body = vault("GET", f"/v1/secret/data/{path}")
    if status == 404:
        return None
    if status == 403:
        raise Stop(f"your Vault login may not read secret/{path}")
    if status != 200:
        raise Stop(f"Vault answered {status} for secret/{path}", FAILED)
    try:
        data = body["data"]["data"]
    except (KeyError, TypeError):
        return None
    return dict(data) if isinstance(data, dict) else None


def store(vault, path, field, value, current):
    """The key into its field, every other field of the entry kept; check-and-set on the version
    read, so a change in between is refused rather than lost."""
    fields = dict(current or {})
    fields[field] = value
    version = 0
    if current is not None:
        status, meta = vault("GET", f"/v1/secret/metadata/{path}")
        version = int((meta.get("data") or {}).get("current_version") or 0) if status == 200 else 0
    status, _ = vault("POST", f"/v1/secret/data/{path}", {"options": {"cas": version}, "data": fields})
    if status in (200, 204):
        return
    if status == 400:
        raise Stop(f"secret/{path} changed while this ran: nothing was stored, run it again", FAILED)
    if status == 403:
        raise Stop(f"your Vault login may not write secret/{path}")
    raise Stop(f"Vault answered {status} writing secret/{path}", FAILED)


def read_key(shape, prompt, stdin=None, ask=getpass.getpass):
    """The key, from this terminal without showing it, or one line from a pipe; never an argument."""
    stdin = stdin or sys.stdin
    value = ask(prompt) if stdin.isatty() else stdin.readline()
    value = "".join(value.split())          # a paste that wrapped brings line breaks and spaces with it
    if not re.fullmatch(shape, value):
        raise Stop("that doesn't look like this key (wrong length or characters). Nothing was stored.", BAD)
    return value


def ends(value):
    return f"…{value[-4:]}" if len(value) >= 12 else "(short)"


# ------------------------------------------------------------------ the verbs

def options(argv, verb):
    opts, args, name = {"apply": False, "replace": False, "homelab": ""}, list(argv), ""
    while args:
        a = args.pop(0)
        if a in ("--apply", "--replace"):
            opts[a[2:]] = True
        elif a == "--homelab" and args:
            opts["homelab"] = args.pop(0)
        elif verb == "set" and not a.startswith("-") and not name:
            name = a
        else:
            raise Stop(f"unknown option {a[:40]}: bromigos lab keys set NAME [--apply] [--replace] [--homelab PATH]", BAD)
    return opts, name


def list_keys(argv, fetch=None):
    opts, _ = options(argv, "list")
    homelab = labvault.repo(opts["homelab"], "BROMIGOS_HOMELAB_REPO", "homelab", fetch, say=say)
    keys = typed_keys(homelab)
    if not keys:
        say(f"the lab repository's {LIST} names no keys")
    for name, e in sorted(keys.items()):
        print(f"  {name:<20} {e['what']}")
        print(f"  {'':<20} from: {e.get('from', '?')}; read by: {e.get('used_by', '?')}")
    return OK


def set_key(argv, vault=None, fetch=None, stdin=None, ask=getpass.getpass):
    opts, name = options(argv, "set")
    if not NAME.fullmatch(name):
        raise Stop("name the key as the lab's list does: bromigos lab keys set gif-provider (bromigos lab keys lists them)", BAD)
    homelab = labvault.repo(opts["homelab"], "BROMIGOS_HOMELAB_REPO", "homelab", fetch, say=say)
    keys = typed_keys(homelab)
    if name not in keys:
        raise Stop(f"the lab's list has no key {name}. It has: {', '.join(sorted(keys)) or 'none'}", BAD)
    e = keys[name]
    path, field = e["path"], e["field"]
    if vault is None:
        addr, token = labidentity.vault_addr(), labidentity.vault_token()
        vault = lambda method, p, body=None: labidentity.vault_call(addr, token, method, p, body)  # noqa: E731
    login = labvault.vault_login(home=labvault.HOME, playbook=False)
    say(f"{name}: {e['what']}. It goes to Vault at secret/{path} ({field}), as {login}; "
        f"read by {e.get('used_by', 'the lab')}.")
    if not may_write(vault, path):
        raise Stop(f"your Vault login may not write secret/{path}: log in as an owner (`vault login`), then this again")
    current = entry(vault, path)
    there = bool(current and isinstance(current.get(field), str) and current[field].strip())
    if there and not opts["replace"]:
        say(f"{name} is in Vault already (ends {ends(current[field])}); kept. --replace stores a new one over it.")
        return OK
    if not opts["apply"]:
        say(("ready: it would replace the key that is there" if there else "ready: there is no key yet")
            + f". Run it again with --apply; it asks for the key without showing it (from: {e.get('from', 'the provider')}).")
        return OK
    value = read_key(e.get("shape") or ANY_KEY, f"{name} (it won't show): ", stdin, ask)
    store(vault, path, field, value, current)
    after = entry(vault, path) or {}
    if after.get(field) != value:
        raise Stop(f"the key didn't land at secret/{path} ({field}): read back, it isn't there", FAILED)
    say(f"stored: secret/{path} ({field}), ends {ends(value)}. {e.get('lands', 'The lab picks it up on its next refresh.')}")
    return OK


def main(argv):
    if argv and argv[0] in ("-h", "--help", "help") or "--help" in argv or "-h" in argv:
        print(__doc__.strip())
        return OK
    verb, rest = (argv[0], argv[1:]) if argv and not argv[0].startswith("-") else ("list", argv)
    try:
        if verb == "list":
            return list_keys(rest)
        if verb == "set":
            return set_key(rest)
        print("bromigos lab keys: the verbs are list and set. bromigos lab keys --help", file=sys.stderr)
        return BAD
    except Stop as stop:
        print(f"bromigos lab keys: {stop.words}", file=sys.stderr)
        return stop.code

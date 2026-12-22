"""`bromigos lab vault apply TAG`: one part of the lab's Vault policies and sign-in roles,
applied by the lab repository's own playbook (ansible/playbooks/services/vault.yml --tags TAG),
with your own Vault login.

A change to the lab's Vault policies, such as a company joining the connections receiver
(the lab repository's ansible/roles/vault/defaults/main.yml `connections_receiver_businesses`),
is merged in the lab repository first; this applies it. In order:

  1. the lab repository: bromigos's own copy, fetched newest from GitHub into
     ~/.cache/bromigos/repos/homelab each run (offline: the copy it has, and how old it is).
     Your own checkouts are never touched;
  2. TAG: one of the playbook's own tags, read from the playbook and its roles in that copy.
     Anything else is refused, with the tags there are;
  3. the playbook's --check, cut to what it would add or change and any failure;
  4. with --apply: the playbook itself, then its --check again, to show nothing is left.

It uses your own Vault login, as the playbook does: $VAULT_TOKEN when it is set, else
~/.vault-token (`vault login`); with BROMIGOS_BUILDER set, the builders' token instead of
~/.vault-token. It says which one, and never shows the token. Without --apply
it changes nothing.

    bromigos lab vault apply TAG [--apply] [--homelab PATH]

  --apply           apply it (else only the playbook's --check)
  --homelab PATH    use this folder for the lab repository, as it is (else
                    $BROMIGOS_HOMELAB_REPO; else bromigos's own up-to-date copy)

Exit status: 0 done (or, without --apply, the check passed), 1 the playbook failed, 2 a bad
option or a tag the playbook doesn't have, 3 something it needs is missing.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import sys

from . import managedrepos, playbook

HOME = os.path.expanduser("~")
PLAYBOOK = os.path.join("playbooks", "services", "vault.yml")
TAG = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
# Ansible's own special tags: never a part of the lab's policies.
SPECIAL_TAGS = {"always", "never", "all", "tagged", "untagged"}
OK, FAILED, BAD, MISSING = 0, 1, 2, 3


class Stop(Exception):
    def __init__(self, words, code=MISSING):
        super().__init__(words)
        self.words, self.code = words, code


def say(words):
    print(f"bromigos lab vault: {words}")


def repo(given, env, name, fetch=None, say=say):
    """The repository's files: --NAME PATH or $ENV as given, else bromigos's own copy, fetched
    newest from GitHub (managedrepos). Never asks."""
    try:
        return (fetch or managedrepos.get)(name, override=given, env=env, say=lambda line: say(line))
    except managedrepos.RepoError as error:
        raise Stop(str(error)) from None


def run_playbook(args, cwd, say=say):
    """The playbook, its output cut to what it adds or changes and any failure (playbook.run)."""
    return playbook.run(args, cwd, say=lambda line: say("   " + line))


# ------------------------------------------------------------------ the playbook's tags

_INLINE = re.compile(r"^\s*-?\s*tags:\s*\[([^\]]*)\]\s*(?:#.*)?$")
_SCALAR = re.compile(r"^\s*-?\s*tags:\s*([A-Za-z0-9_.-]+)\s*(?:#.*)?$")
_BLOCK = re.compile(r"^(\s*)-?\s*tags:\s*(?:#.*)?$")
_ITEM = re.compile(r"^\s*-\s*([A-Za-z0-9_.-]+)\s*(?:#.*)?$")
_ROLES = re.compile(r"^\s*roles:\s*(?:#.*)?$")
_ROLE = re.compile(r"^\s*-\s*(?:role:\s*)?([A-Za-z0-9_.-]+)\s*(?:#.*)?$")


def _tags_in(text):
    found, lines, i = set(), text.splitlines(), 0
    while i < len(lines):
        line = lines[i]
        i += 1
        m = _INLINE.match(line)
        if m:
            found.update(t.strip().strip("'\"") for t in m.group(1).split(",") if t.strip())
            continue
        m = _SCALAR.match(line)
        if m:
            found.add(m.group(1))
            continue
        if _BLOCK.match(line):
            while i < len(lines) and _ITEM.match(lines[i]):
                found.add(_ITEM.match(lines[i]).group(1))
                i += 1
    return found


def _roles_in(text):
    roles, lines, i = [], text.splitlines(), 0
    while i < len(lines):
        if _ROLES.match(lines[i]):
            i += 1
            while i < len(lines) and _ROLE.match(lines[i]):
                roles.append(_ROLE.match(lines[i]).group(1))
                i += 1
            continue
        i += 1
    return roles


def playbook_tags(ansible_dir, book=PLAYBOOK):
    """Every tag the playbook and the tasks of the roles it names carry, but Ansible's own."""
    path = os.path.join(ansible_dir, book)
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        raise Stop(f"the lab repository has no ansible/{book}") from None
    tags = _tags_in(text)
    for role in _roles_in(text):
        for task_file in sorted(glob.glob(os.path.join(ansible_dir, "roles", role, "tasks", "*.y*ml"))):
            try:
                with open(task_file, encoding="utf-8") as handle:
                    tags |= _tags_in(handle.read())
            except OSError:
                continue
    return {t for t in tags if TAG.fullmatch(t) and t not in SPECIAL_TAGS}


# ------------------------------------------------------------------ Vault login

# In a builder's session the lab's playbooks sign in to Vault with the builders' narrow token,
# never ~/.vault-token: the lab repository's ansible/inventory/group_vars/all/vault.yml
# (vault_token_file) switches on BROMIGOS_BUILDER being set at all, as Ansible's env lookup does.
BUILDERS_TOKEN = os.path.join(".config", "bromigos", "builders.vault-token")


def vault_login(environ=None, home=HOME, playbook=True):
    """Which Vault login the lab's playbooks use (their vault_root_token: $VAULT_TOKEN; else, with
    BROMIGOS_BUILDER set, the builders' token file; else ~/.vault-token), in words. Never the token
    itself. playbook=False: a command that calls Vault itself (labidentity.vault_token), which
    reads ~/.vault-token whatever BROMIGOS_BUILDER says."""
    environ = os.environ if environ is None else environ
    if (environ.get("VAULT_TOKEN") or "").strip():
        return "your own Vault login, from $VAULT_TOKEN"
    if playbook and environ.get("BROMIGOS_BUILDER"):
        name, path = "~/" + BUILDERS_TOKEN, os.path.join(home, BUILDERS_TOKEN)
        login = f"the builders' Vault token, from {name} (BROMIGOS_BUILDER is set, so not ~/.vault-token)"
        missing = (f"BROMIGOS_BUILDER is set, so the playbook signs in to Vault with the builders' token, {name}, "
                   "and there is none. Without BROMIGOS_BUILDER it uses your own login (~/.vault-token)")
    else:
        path = os.path.join(home, ".vault-token")
        login = "your own Vault login, from ~/.vault-token"
        missing = "you aren't logged in to Vault: run `vault login`, then this again"
    try:
        with open(path, encoding="utf-8") as handle:
            if handle.read().strip():
                return login
    except OSError:
        pass
    raise Stop(missing)


# ------------------------------------------------------------------ the step

def playbook_step(tag, ansible_dir, apply, run, say=say, step="", recheck=False):
    """The playbook for one tag: its --check first; with apply, the playbook, then (recheck) its
    --check again. OK or FAILED; the playbook's own words are shown by `run`."""
    if run(["ansible-playbook", PLAYBOOK, "--tags", tag, "--check"], ansible_dir) != 0:
        say(f"{step}the playbook's check failed (its own words are above)" + ("; nothing was applied" if apply else ""))
        return FAILED
    if not apply:
        return OK
    if run(["ansible-playbook", PLAYBOOK, "--tags", tag], ansible_dir) != 0:
        say(f"{step}the playbook failed (its own words are above)")
        return FAILED
    if recheck:
        say(f"{step}checking again: nothing should be left to change")
        if run(["ansible-playbook", PLAYBOOK, "--tags", tag, "--check"], ansible_dir) != 0:
            say(f"{step}the check after applying failed (its own words are above)")
            return FAILED
    return OK


def apply(argv, run=None, which=shutil.which, fetch=None, environ=None, home=HOME):
    opts, args, tag = {"apply": False, "homelab": ""}, list(argv), ""
    while args:
        a = args.pop(0)
        if a == "--apply":
            opts["apply"] = True
        elif a == "--homelab" and args:
            opts["homelab"] = args.pop(0)
        elif not a.startswith("-") and not tag:
            tag = a
        else:
            raise Stop(f"unknown option {a[:40]}: bromigos lab vault apply TAG [--apply] [--homelab PATH]", BAD)
    if not TAG.fullmatch(tag):
        raise Stop("name the playbook's tag: bromigos lab vault apply connections", BAD)
    if not which("ansible-playbook"):
        raise Stop("this needs ansible-playbook on this computer (package ansible)")
    login = vault_login(environ, home)
    homelab = repo(opts["homelab"], "BROMIGOS_HOMELAB_REPO", "homelab", fetch)
    ansible_dir = os.path.join(homelab, "ansible")
    tags = playbook_tags(ansible_dir)
    if tag not in tags:
        raise Stop(f"the lab's Vault playbook has no tag {tag}. Its tags: {', '.join(sorted(tags)) or 'none'}", BAD)
    run = run or run_playbook
    do = opts["apply"]
    say(f"the lab's Vault playbook (ansible/{PLAYBOOK}), --tags {tag}, as {login}: "
        + ("applying it, after its check" if do else "checking, changing nothing (--apply does it)"))
    code = playbook_step(tag, ansible_dir, do, run, recheck=True)
    if code != OK:
        return code
    say(f"done: {tag} is applied, and its check finds nothing left to change" if do else "ready: run it again with --apply")
    return OK


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help") or "--help" in argv or "-h" in argv:
        print(__doc__.strip())
        return OK if argv else BAD
    if argv[0] != "apply":
        print("bromigos lab vault: the one verb is apply. bromigos lab vault --help", file=sys.stderr)
        return BAD
    try:
        return apply(argv[1:])
    except Stop as stop:
        print(f"bromigos lab vault: {stop.words}", file=sys.stderr)
        return stop.code

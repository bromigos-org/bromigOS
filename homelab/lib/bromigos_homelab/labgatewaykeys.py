"""`bromigos lab gateway-keys`: the model gateway's own keys (LiteLLM virtual keys), made and kept
to their model lists by the lab repository's own playbook
(ansible/playbooks/services/litellm-keys.yml), with your own Vault login.

The keys are named in the lab repository's helm/litellm-wrapper/files/managed-keys.yaml. A key
there that LiteLLM doesn't have yet is made by the playbook value first: its value goes into its
Vault field, then the key is made with exactly that value, so a run stopped halfway is finished by
running it again. A key that is there only has its model list set. A key LiteLLM has whose Vault
field is empty, or holds another value, stops the playbook (in the check too) before anything
changes, naming the alias and the Vault path and field. The playbook reads the gateway's
master key from Vault and writes a new key into Vault, so it needs your Vault login (the builders'
can't, by design). In order:

  1. the lab repository: bromigos's own copy, fetched newest from GitHub into
     ~/.cache/bromigos/repos/homelab each run. The playbook runs only from the current master
     with no changes (its checkout_current role), so the copy is checked for that first;
  2. the keys the file names, by alias;
  3. the playbook's --check: which keys it would make and which it would update, by alias;
  4. with --apply: the playbook itself, then its --check again, to show every key is there by its
     alias with its model list.

It never shows a key: only aliases, model lists and the Vault path and field a new key goes to.
A line that looks like a key is never shown. It uses your own Vault login, as the playbook does:
$VAULT_TOKEN when it is set, else ~/.vault-token (`vault login`); with BROMIGOS_BUILDER set, the
builders' token instead of ~/.vault-token, which can't do this. It says which one, and never shows
the token. Without --apply it changes nothing.

    bromigos lab gateway-keys [--apply] [--homelab PATH]

A new value for one key, in two steps (ansible/playbooks/services/litellm-key-rotate.yml, which says
which keys it does this for). The old key works until the second:

    bromigos lab gateway-keys --rotate NAME [--apply]
    bromigos lab gateway-keys --retire NAME [--apply] [--now]

  --rotate NAME     make a new key under the same name and put its value in Vault; the old key is
                    renamed NAME-old and still works. Stopped halfway, run it again: it goes on from
                    there, and Vault holds a working key throughout
  --retire NAME     delete NAME-old, once Vault holds the new key, the new key has answered a model call,
                    and nothing has used the old one for ten minutes
  --now             with --retire: don't wait for those two (a key somebody is misusing)

  --apply           do it (else only the playbook's --check, which changes nothing)
  --homelab PATH    use this folder for the lab repository, as it is; it must be the current master
                    with no changes (else $BROMIGOS_HOMELAB_REPO; else bromigos's own up-to-date copy)

Exit status: 0 done (or, without --apply, the check passed), 1 the playbook failed or refused, or a key
is still missing after it, 2 a bad option, 3 something it needs is missing (ansible-playbook, a Vault
login, the lab repository, or its current master).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

from . import labvault, managedrepos, playbook

HOME = os.path.expanduser("~")
PLAYBOOK = os.path.join("playbooks", "services", "litellm-keys.yml")
ROTATE_PLAYBOOK = os.path.join("playbooks", "services", "litellm-key-rotate.yml")
KEYS_FILE = os.path.join("helm", "litellm-wrapper", "files", "managed-keys.yaml")
BRANCH = "master"
OK, FAILED, BAD, MISSING = labvault.OK, labvault.FAILED, labvault.BAD, labvault.MISSING
Stop = labvault.Stop

_ALIAS = re.compile(r"^-\s+alias:\s*['\"]?([A-Za-z0-9][A-Za-z0-9._-]{0,99})['\"]?\s*(?:#.*)?$", re.M)
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
# What a key looks like (LiteLLM's sk-..., Vault's hvs./s. tokens): never shown, whatever the line.
_KEYLIKE = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{6,}|hvs\.[A-Za-z0-9_-]{6,}|s\.[A-Za-z0-9]{20,})")
# The playbook's own report task, one result per key: "ALIAS: NOW -> WANT[ (no change)]".
_REPORT_TASK = "What changes"
_TASK = re.compile(r"^TASK \[(.*)\] \**\s*$")
_ITEM = re.compile(r"^ok: \[[^\]]+\] => \(item=[^)]*\) => \{\s*$")


def say(words):
    print(f"bromigos lab gateway-keys: {words}")


def hide(line):
    return _KEYLIKE.sub("[hidden]", line)


# ------------------------------------------------------------------ the lab repository

def git(args, cwd):
    """(exit code, stdout) of one read-only git command in the lab repository's copy."""
    try:
        p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=60,
                           stdin=subprocess.DEVNULL)
        return p.returncode, p.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def current_master(homelab, run=git):
    """Stops unless the copy is origin/master with no changes to tracked files, as the playbook's
    checkout_current role requires (it stops the play otherwise). Reads only; the role fetches."""
    code, head = run(["rev-parse", "HEAD"], homelab)
    if code != 0 or not head:
        raise Stop(f"{homelab} isn't a git checkout of the lab repository; the playbook runs only from its current {BRANCH}")
    code, remote = run(["rev-parse", f"refs/remotes/origin/{BRANCH}"], homelab)
    if code != 0 or not remote:
        raise Stop(f"{homelab} has no origin/{BRANCH}; the playbook runs only from the current {BRANCH}")
    _, changes = run(["status", "--porcelain", "--untracked-files=no"], homelab)
    if head != remote or changes.strip():
        why = f"HEAD {head[:12]} is not origin/{BRANCH} {remote[:12]}" if head != remote else "tracked files have changes"
        raise Stop(f"{homelab} is not the current {BRANCH} ({why}), and the playbook would stop. Without "
                   f"--homelab, bromigos uses its own copy, fetched newest each run")
    return head


def managed_aliases(homelab):
    """The aliases of the keys the lab repository's managed-keys.yaml names, in its order."""
    path = os.path.join(homelab, KEYS_FILE)
    try:
        with open(path, encoding="utf-8") as handle:
            aliases = _ALIAS.findall(handle.read())
    except OSError:
        raise Stop(f"the lab repository has no {KEYS_FILE}") from None
    if not aliases:
        raise Stop(f"the lab repository's {KEYS_FILE} names no keys")
    return list(dict.fromkeys(aliases))


# ------------------------------------------------------------------ the playbook

def run_play(args, cwd, say=say):
    """The playbook, its screen cut down (playbook.run) with any key-like text hidden.
    (exit code, its whole output) for plan(); the output is never shown as it is."""
    seen = {}

    def runner(argv, **kwargs):
        p = subprocess.run(argv, **kwargs)
        seen["out"] = p.stdout or ""
        return p
    code = playbook.run(args, cwd, say=lambda line: say("   " + hide(line)), runner=runner)
    return code, seen.get("out", "")


def plan(output):
    """{alias: "create" | "update" | "same"} from the playbook's own report task, one message per key
    (its alias, the models it has and the models it should have: never a value)."""
    lines, found, i, in_report = (output or "").splitlines(), {}, 0, False
    while i < len(lines):
        line = lines[i]
        i += 1
        m = _TASK.match(line)
        if m:
            in_report = m.group(1).startswith(_REPORT_TASK)
            continue
        if not (in_report and _ITEM.match(line)):
            continue
        block = ["{"]
        while i < len(lines):
            block.append(lines[i])
            i += 1
            if lines[i - 1].startswith("}"):
                break
        try:
            msg = str(json.loads("\n".join(block)).get("msg", ""))
        except (ValueError, AttributeError):
            continue
        alias = msg.split(":", 1)[0].strip()
        if not alias or alias in found:
            continue
        rest = msg.split(":", 1)[1] if ":" in msg else ""
        found[alias] = "create" if rest.strip().startswith("(no key") else ("same" if msg.rstrip().endswith("(no change)") else "update")
    return found


def tell(found, aliases, done=False, say=say):
    """What the playbook would do (or, done, what is there), by alias only."""
    make = [a for a in aliases if found.get(a) == "create"]
    update = [a for a in aliases if found.get(a) == "update"]
    same = [a for a in aliases if found.get(a) == "same"]
    if make:
        say(("missing: " if done else "would make: ") + ", ".join(make))
    if update:
        say(("models still differ: " if done else "would set the model list of: ") + ", ".join(update))
    if same:
        say(("there, with its model list: " if done else "already right: ") + ", ".join(same))
    unsaid = [a for a in aliases if a not in found]
    if unsaid:
        say("the playbook said nothing of: " + ", ".join(unsaid))
    return make, update, unsaid


# ------------------------------------------------------------------ a new value for one key

def rotate(name, step, do, now, ansible_dir, run, login, where):
    """One step of the rotation playbook: its --check, then with --apply the playbook itself. The playbook
    says what it would do, what it did and what comes next; a refusal is its own words too."""
    args = ["ansible-playbook", ROTATE_PLAYBOOK, "-e", f"rotate_alias={name}", "-e", f"rotate_step={step}"]
    if now:
        args += ["-e", "rotate_now=true"]
    words = {"new": "a new value for", "retire": "the old key of"}[step]
    say(f"{words} {name} (ansible/{ROTATE_PLAYBOOK}, {where}), as {login}: "
        + ("doing it, after the check" if do else "checking, changing nothing (--apply does it)"))
    code, _ = run([*args, "--check"], ansible_dir)
    if code != 0:
        say("the check stopped (its own words are above); nothing was changed")
        return FAILED
    if not do:
        say("ready: run it again with --apply")
        return OK
    code, _ = run(args, ansible_dir)
    if code != 0:
        say("it stopped (its own words are above)" + (
            ". The key in Vault still works; run the same command again and it goes on from there" if step == "new"
            else ". The old key may still be there; run the same command again"))
        return FAILED
    say(f"done. Next: use the new key, then bromigos lab gateway-keys --retire {name}" if step == "new"
        else f"done: {name} has one key")
    return OK


# ------------------------------------------------------------------ the step

def keys(argv, run=None, which=shutil.which, fetch=None, environ=None, home=HOME, gitrun=git):
    usage = "bromigos lab gateway-keys [--rotate NAME | --retire NAME [--now]] [--apply] [--homelab PATH]"
    opts, args = {"apply": False, "homelab": "", "rotate": "", "retire": "", "now": False}, list(argv)
    while args:
        a = args.pop(0)
        if a == "--apply":
            opts["apply"] = True
        elif a == "--now":
            opts["now"] = True
        elif a == "--homelab" and args:
            opts["homelab"] = args.pop(0)
        elif a in ("--rotate", "--retire") and args and _NAME.fullmatch(args[0]):
            opts[a[2:]] = args.pop(0)
        else:
            raise Stop(f"unknown option {a[:40]}: {usage}", BAD)
    if opts["rotate"] and opts["retire"]:
        raise Stop(f"--rotate and --retire are two steps, with the new key put to use in between: {usage}", BAD)
    if opts["now"] and not opts["retire"]:
        raise Stop(f"--now goes with --retire: {usage}", BAD)
    one = opts["rotate"] or opts["retire"]
    if not which("ansible-playbook"):
        raise Stop("this needs ansible-playbook on this computer (package ansible)")
    login = labvault.vault_login(environ, home)
    homelab = labvault.repo(opts["homelab"], "BROMIGOS_HOMELAB_REPO", "homelab", fetch or managedrepos.get, say=say)
    head = current_master(homelab, gitrun)
    ansible_dir = os.path.join(homelab, "ansible")
    book = ROTATE_PLAYBOOK if one else PLAYBOOK
    if not os.path.isfile(os.path.join(ansible_dir, book)):
        raise Stop(f"the lab repository has no ansible/{book}")
    aliases = managed_aliases(homelab)
    run = run or run_play
    do = opts["apply"]
    if one:
        if one not in aliases:
            raise Stop(f"the lab repository's {KEYS_FILE} names no key {one}. It names: {', '.join(aliases)}", BAD)
        return rotate(one, "new" if opts["rotate"] else "retire", do, opts["now"], ansible_dir, run, login,
                      f"the lab repository at {BRANCH} {head[:8]}")
    say(f"the gateway's keys (ansible/{PLAYBOOK}, the lab repository at {BRANCH} {head[:8]}), {len(aliases)} named, "
        f"as {login}: " + ("making and updating them, after the check" if do else "checking, changing nothing (--apply does it)"))

    check = ["ansible-playbook", PLAYBOOK, "--check"]
    code, out = run(check, ansible_dir)
    if code != 0:
        say("the playbook's check failed (its own words are above)" + ("; nothing was applied" if do else ""))
        return FAILED
    make, update, unsaid = tell(plan(out), aliases)
    if unsaid:
        say("the playbook didn't report every key; nothing was applied" if do else "the playbook didn't report every key")
        return FAILED
    if not do:
        say("ready: run it again with --apply" if make or update else "nothing to do: every key is there with its model list")
        return OK

    code, _ = run(["ansible-playbook", PLAYBOOK], ansible_dir)
    if code != 0:
        say("the playbook failed (its own words are above)")
        return FAILED
    say("checking again: every key should be there by its alias, with its model list")
    code, out = run(check, ansible_dir)
    if code != 0:
        say("the check after applying failed (its own words are above)")
        return FAILED
    make, update, unsaid = tell(plan(out), aliases, done=True)
    if make or update or unsaid:
        say("not done: the keys above aren't as the file says")
        return FAILED
    say(f"done: all {len(aliases)} keys are there by alias, each with its model list; new ones' values went "
        "only into Vault")
    return OK


def main(argv):
    if argv and (argv[0] in ("-h", "--help", "help") or "--help" in argv or "-h" in argv):
        print(__doc__.strip())
        return OK
    try:
        return keys(argv)
    except Stop as stop:
        print(f"bromigos lab gateway-keys: {stop.words}", file=sys.stderr)
        return stop.code

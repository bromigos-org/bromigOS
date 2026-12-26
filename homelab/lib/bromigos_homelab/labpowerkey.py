"""`bromigos lab power-key`: the network controller's key, put where the gateway's own recovery job
reads it, by the lab repository's own playbook (ansible/playbooks/maintenance/power-recovery-key.yml),
with your own Vault login.

The gateway wakes the lab's machines after a power cut and restarts one that froze. To switch a
machine's outlet off and on it needs the controller's key, and that key goes there only by this
step. The playbook reads it from Vault (secret/homelab/unifi), so it runs with a Vault login that
may read that: yours. In order:

  1. the lab repository: bromigos's own copy, fetched newest from GitHub each run (as
     `bromigos lab vault apply` does). Your own checkouts are never touched;
  2. the playbook's --check: whether the job is installed, whether the controller takes the key,
     and nothing written;
  3. with --apply: the playbook (the key in one file on the gateway, for root only), then its
     --check again.

It never shows the key. It uses $VAULT_TOKEN when it is set, else ~/.vault-token (`vault login`),
or with BROMIGOS_BUILDER set the builders' token; it says which, and never shows the token.
Run it again after the controller's key was changed. Without --apply it changes nothing.

    bromigos lab power-key [--apply] [--homelab PATH]

  --apply           put it there (else only the playbook's --check)
  --homelab PATH    use this folder for the lab repository, as it is (else
                    $BROMIGOS_HOMELAB_REPO; else bromigos's own up-to-date copy)

Exit status: 0 done (or, without --apply, the check passed), 1 the playbook failed, 2 a bad
option, 3 something it needs is missing.
"""
from __future__ import annotations

import os
import shutil
import sys

from . import labvault
from .labvault import BAD, FAILED, MISSING, OK, Stop  # noqa: F401  (MISSING: a caller's and the tests')

PLAYBOOK = os.path.join("playbooks", "maintenance", "power-recovery-key.yml")
USAGE = "bromigos lab power-key [--apply] [--homelab PATH]"


def say(words):
    print(f"bromigos lab power-key: {words}")


def power_key(argv, run=None, which=shutil.which, fetch=None, environ=None, home=labvault.HOME):
    opts, args = {"apply": False, "homelab": ""}, list(argv)
    while args:
        a = args.pop(0)
        if a == "--apply":
            opts["apply"] = True
        elif a == "--homelab" and args:
            opts["homelab"] = args.pop(0)
        else:
            raise Stop(f"unknown option {a[:40]}: {USAGE}", BAD)
    if not which("ansible-playbook"):
        raise Stop("this needs ansible-playbook on this computer (package ansible)")
    login = labvault.vault_login(environ, home)
    homelab = labvault.repo(opts["homelab"], "BROMIGOS_HOMELAB_REPO", "homelab", fetch, say=say)
    ansible_dir = os.path.join(homelab, "ansible")
    if not os.path.isfile(os.path.join(ansible_dir, PLAYBOOK)):
        raise Stop(f"the lab repository has no ansible/{PLAYBOOK} yet")
    run = run or (lambda a, cwd: labvault.run_playbook(a, cwd, say=say))
    do = opts["apply"]
    say(f"the lab's playbook (ansible/{PLAYBOOK}), as {login}: "
        + ("putting the key on the gateway, after its check" if do else "checking only, changing nothing (--apply puts the key there)"))
    if run(["ansible-playbook", PLAYBOOK, "--check"], ansible_dir) != 0:
        say("the playbook's check failed (its own words are above)" + ("; nothing was written" if do else ""))
        return FAILED
    if not do:
        say("ready: run it again with --apply")
        return OK
    if run(["ansible-playbook", PLAYBOOK], ansible_dir) != 0:
        say("the playbook failed (its own words are above)")
        return FAILED
    if run(["ansible-playbook", PLAYBOOK, "--check"], ansible_dir) != 0:
        say("the check after writing it failed (its own words are above)")
        return FAILED
    say("done: the gateway's recovery job has its key")
    return OK


def main(argv):
    if argv and (argv[0] == "help" or "--help" in argv or "-h" in argv):
        print(__doc__.strip())
        return OK
    try:
        return power_key(argv)
    except Stop as stop:
        print(f"bromigos lab power-key: {stop.words}", file=sys.stderr)
        return stop.code

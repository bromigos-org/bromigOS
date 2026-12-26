"""`bromigos lab nas shares`: make the NAS shares the lab declares and the NAS doesn't have yet,
by the lab repository's own playbook (ansible/playbooks/maintenance/nas-shares.yml), with your
own Vault login.

A new share is a merged entry under `shares:` in the lab repository's
helm/nas-volumes/values.yaml (one per app that keeps its data on the NAS). The
playbook reads the NAS's local admin login from Vault (secret/homelab/unifi), so it runs with a
Vault login that may read that: yours. In order:

  1. the lab repository: bromigos's own copy, fetched newest from GitHub each run (as
     `bromigos lab vault apply` does). Your own checkouts are never touched;
  2. the playbook's --check: the shares it would make, and nothing written;
  3. with --apply: the playbook (it makes each missing share with its snapshot schedule and
     exports it over NFS to the cluster's nodes), then its --check again, which should find
     every declared share there.

The playbook never changes or removes a share that exists, and stops before any write when
more than three are missing. It uses $VAULT_TOKEN when it is set, else ~/.vault-token
(`vault login`), or with BROMIGOS_BUILDER set the builders' token; it says which, and never shows
the token. Without --apply it changes nothing.

    bromigos lab nas shares [--apply] [--homelab PATH]

  --apply           make them (else only the playbook's --check)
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
from .labvault import BAD, FAILED, MISSING, OK, Stop

PLAYBOOK = os.path.join("playbooks", "maintenance", "nas-shares.yml")
USAGE = "bromigos lab nas shares [--apply] [--homelab PATH]"


def say(words):
    print(f"bromigos lab nas: {words}")


def shares(argv, run=None, which=shutil.which, fetch=None, environ=None, home=labvault.HOME):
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
        raise Stop(f"the lab repository has no ansible/{PLAYBOOK} yet (it comes with the lab's NAS shares play)")
    run = run or (lambda a, cwd: labvault.run_playbook(a, cwd, say=say))
    do = opts["apply"]
    say(f"the lab's NAS shares playbook (ansible/{PLAYBOOK}), as {login}: "
        + ("making the missing shares, after its check" if do else "checking which shares it would make, changing nothing (--apply makes them)"))
    if run(["ansible-playbook", PLAYBOOK, "--check"], ansible_dir) != 0:
        say("the playbook's check failed (its own words are above)" + ("; nothing was made" if do else ""))
        return FAILED
    if not do:
        say("ready: run it again with --apply")
        return OK
    if run(["ansible-playbook", PLAYBOOK], ansible_dir) != 0:
        say("the playbook failed (its own words are above)")
        return FAILED
    say("checking again: every declared share should be there")
    if run(["ansible-playbook", PLAYBOOK, "--check"], ansible_dir) != 0:
        say("the check after making them failed (its own words are above)")
        return FAILED
    say("done: the declared shares are made and exported")
    return OK


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help") or "--help" in argv or "-h" in argv:
        print(__doc__.strip())
        return OK if argv else BAD
    if argv[0] != "shares":
        print(f"bromigos lab nas: the one verb is shares. {USAGE}", file=sys.stderr)
        return BAD
    try:
        return shares(argv[1:])
    except Stop as stop:
        print(f"bromigos lab nas: {stop.words}", file=sys.stderr)
        return stop.code

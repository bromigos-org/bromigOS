"""`bromigos lab control resize`: give the lab's control server the cores and memory the lab
repository declares for it, by the lab repository's own playbook
(ansible/playbooks/maintenance/control-server-resize.yml), with your own Vault login.

The size is a merged change in the lab repository. The server has to stop for it, and the
hypervisor's login is in Vault, so this is yours to run. In order:

  1. the lab repository: bromigos's own copy, fetched newest from GitHub each run. Your own
     checkouts are never touched;
  2. the playbook's checks: whether the server may stop now. They name the server and say how to
     start it by hand. Nothing is changed;
  3. with --apply: it says what will stop and for how long, and waits for you to type yes. Then
     the playbook backs up the cluster's datastore, stops the server, sets its size, starts it,
     and waits until the cluster, the lab's web addresses and Vault (which opens by itself)
     answer again. If a step fails, it works to bring the server back, and says whether it is.

It uses $VAULT_TOKEN when it is set, else ~/.vault-token (`vault login`); it says which, and
never shows the token. It reads the cluster through the lab's kubeconfig, as `bromigos lab
router` does. Without --apply it changes nothing.

    bromigos lab control resize [--apply] [--homelab PATH] [--kubeconfig PATH]

  --apply             do it, after the checks and your yes (else only the checks)
  --homelab PATH      use this folder for the lab repository, as it is, with its own
                      ansible/kubeconfig.yml (else $BROMIGOS_HOMELAB_REPO; else bromigos's own
                      up-to-date copy)
  --kubeconfig PATH   the lab's kubeconfig, linked into bromigos's copy of the lab repository

Exit status: 0 done (or, without --apply, the checks passed), 1 a check held it back, the
playbook failed or you did not say yes, 2 a bad option, 3 something it needs is missing.
"""
from __future__ import annotations

import os
import shutil
import sys

from . import labrouter, labvault
from .labvault import BAD, FAILED, MISSING, OK, Stop  # noqa: F401 - the exit codes callers read here

PLAYBOOK = os.path.join("playbooks", "maintenance", "control-server-resize.yml")
USAGE = "bromigos lab control resize [--apply] [--homelab PATH] [--kubeconfig PATH]"
STOPS = """This stops the lab's control server. For about 5 to 10 minutes these are away:
  - every lab web address
  - Vault, the session store and the desk view
  - anything in the cluster that needs to start or restart
What already runs on the other machines keeps running. Vault opens again by itself.
If it does not come back, start it on its hypervisor's page; the checks above name it."""


def say(words):
    print(f"bromigos lab control: {words}")


def asked(question):
    """The person's answer; nothing when there is nobody to ask (no terminal)."""
    if not sys.stdin.isatty():
        return ""
    try:
        return input(question)
    except EOFError:
        return ""


def resize(argv, run=None, which=shutil.which, fetch=None, environ=None, home=labvault.HOME, ask=asked):
    opts, args = {"apply": False, "homelab": "", "kubeconfig": ""}, list(argv)
    while args:
        a = args.pop(0)
        if a == "--apply":
            opts["apply"] = True
        elif a in ("--homelab", "--kubeconfig") and args:
            opts[a[2:]] = args.pop(0)
        else:
            raise Stop(f"unknown option {a[:40]}: {USAGE}", BAD)
    environ = os.environ if environ is None else environ
    if not which("ansible-playbook"):
        raise Stop("this needs ansible-playbook on this computer (package ansible)")
    if not which("kubectl"):
        raise Stop("this needs kubectl on this computer (package kubectl)")
    login = labvault.vault_login(environ, home)
    own = not (opts["homelab"] or (environ.get("BROMIGOS_HOMELAB_REPO") or "").strip())
    homelab = labvault.repo(opts["homelab"], "BROMIGOS_HOMELAB_REPO", "homelab", fetch, say=say)
    ansible_dir = os.path.join(homelab, "ansible")
    if not os.path.isfile(os.path.join(ansible_dir, PLAYBOOK)):
        raise Stop(f"the lab repository has no ansible/{PLAYBOOK} yet (it comes with the control server's resize play)")
    kube = labrouter.kubeconfig(homelab, opts["kubeconfig"], own, environ, home)
    run = run or (lambda a, cwd: labvault.run_playbook(a, cwd, say=say))
    say(f"checking whether the control server may be resized now, as {login}, with {kube}; nothing changes")
    if run(["ansible-playbook", PLAYBOOK], ansible_dir) != 0:
        say("not now: a check held it back (its own words are above). Nothing was changed")
        return FAILED
    if not opts["apply"]:
        say("the checks passed. Run it again with --apply at a quiet hour")
        return OK
    print(STOPS)
    if ask("Type yes to stop it now: ").strip().lower() != "yes":
        say("no yes, so nothing was changed")
        return FAILED
    if run(["ansible-playbook", PLAYBOOK, "-e", "go=true"], ansible_dir) != 0:
        say("the resize failed. The playbook's last words, above, say whether the lab is back, and if it is not, how to "
            "start the server by hand")
        return FAILED
    say("done: the control server has its new size, and the cluster, the lab's web addresses and Vault answer")
    return OK


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help") or "--help" in argv or "-h" in argv:
        print(__doc__.strip())
        return OK if argv else BAD
    if argv[0] != "resize":
        print(f"bromigos lab control: the one verb is resize. {USAGE}", file=sys.stderr)
        return BAD
    try:
        return resize(argv[1:])
    except Stop as stop:
        print(f"bromigos lab control: {stop.words}", file=sys.stderr)
        return stop.code

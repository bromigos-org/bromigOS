"""`bromigos lab router`: the lab's LAN names (NAME.<lab domain>, served by the gateway's own
LAN proxy) and its wildcard TLS certificates, put on the gateway by the lab repository's own
playbook (ansible/playbooks/gateway/udm.yml), with your own logins.

A new LAN name is a merged entry under `nginx_services:` in the lab repository's
ansible/inventory/group_vars/gateway.yml. The playbook reads the wildcard certificates from the
cluster's cert-manager Secrets (through the lab's kubeconfig) and its other secrets from Vault,
so it runs with logins that may read those: yours. In order:

  1. the lab repository: bromigos's own copy, fetched newest from GitHub each run (as
     `bromigos lab vault apply` does). Your own checkouts are never touched;
  2. the names the lab repository declares, and the gateway's address (its udm_lan_ip);
  3. the playbook's --check --diff: the LAN names it would add, change or remove, and each other
     task it would change, and nothing written;
  4. with --apply: the playbook, then its --check --diff again (no name left to add or change),
     then each declared name asked of the gateway's own DNS: it must answer with the gateway's
     address.

The playbook reads the cluster through the lab repository's ansible/kubeconfig.yml, which is
never in git. bromigos's copy gets a link to yours: --kubeconfig PATH, else
$BROMIGOS_LAB_KUBECONFIG, else the one in your checkout of the lab repository
(~/github.com/bromigos-org/homelab/ansible/kubeconfig.yml). It is never read here. Vault: $VAULT_TOKEN
when it is set, else ~/.vault-token (`vault login`), or with BROMIGOS_BUILDER set the builders' token;
it says which, and never shows the token.
It never shows a key or a certificate's body. Without --apply it changes nothing.

    bromigos lab router [--apply] [--homelab PATH] [--kubeconfig PATH]

  --apply             put them on the gateway (else only the playbook's --check --diff)
  --homelab PATH      use this folder for the lab repository, as it is; it must have its own
                      ansible/kubeconfig.yml (else $BROMIGOS_HOMELAB_REPO; else bromigos's own
                      up-to-date copy)
  --kubeconfig PATH   the lab's kubeconfig, linked into bromigos's copy of the lab repository

Exit status: 0 done (or, without --apply, the check passed), 1 the playbook failed or a name
isn't served after it, 2 a bad option, 3 something it needs is missing (ansible-playbook, a
Vault login, the lab's kubeconfig, the lab repository or its playbook).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

from . import labgatewaykeys, labvault, managedrepos, playbook

HOME = os.path.expanduser("~")
PLAYBOOK = os.path.join("playbooks", "gateway", "udm.yml")
GATEWAY_VARS = os.path.join("ansible", "inventory", "group_vars", "gateway.yml")
ALL_VARS = os.path.join("ansible", "inventory", "group_vars", "all", "all.yml")
KUBECONFIG = os.path.join("ansible", "kubeconfig.yml")
SITE_FILE = "site-homelab.conf"
USAGE = "bromigos lab router [--apply] [--homelab PATH] [--kubeconfig PATH]"
OK, FAILED, BAD, MISSING = labvault.OK, labvault.FAILED, labvault.BAD, labvault.MISSING
Stop = labvault.Stop

_LABEL = r"[a-z0-9][a-z0-9-]{0,62}"
_SERVICE = re.compile(rf"^\s*-\s+name:\s*['\"]?({_LABEL})['\"]?\s*(?:#.*)?$")
_TOP_KEY = re.compile(r"^[A-Za-z_]")
_ADDRESS = re.compile(r"^udm_lan_ip:\s*['\"]?(\d{1,3}(?:\.\d{1,3}){3})['\"]?\s*(?:#.*)?$", re.M)
_DOMAIN = re.compile(r"^proxmox_domain:\s*['\"]?([a-z0-9][a-z0-9.-]{0,200})['\"]?\s*(?:#.*)?$", re.M)
# One entry of the LAN proxy's maps, in the playbook's --diff of its site file: "+    forge  http://…;".
_MAP_LINE = re.compile(rf"^([+-]) {{4}}({_LABEL}) {{2,}}([A-Za-z0-9][^\s;]*);\s*$")
_DIFF_START = re.compile(r"^--- before")
_DIFF_AFTER = re.compile(r"^\+\+\+ after")
_DIFF_END = re.compile(r"^(?:TASK \[|PLAY|(?:ok|changed|fatal|failed|skipping): \[)")
# A certificate's or key's body is never shown, whatever the line.
_PEM_BODY = re.compile(r"^[A-Za-z0-9+/]{40,}={0,2}$")


def say(words):
    print(f"bromigos lab router: {words}")


def hide(line):
    if "PRIVATE KEY" in line or _PEM_BODY.match(line.strip().lstrip("+- ")):
        return "[hidden]"
    return labgatewaykeys.hide(line)


# ------------------------------------------------------------------ what the lab repository declares

def declared(homelab):
    """{"names": [label, …], "domain": the LAN names' domain, "address": the gateway's LAN address},
    from the lab repository's inventory: nginx_services' names, proxmox_domain, udm_lan_ip."""
    try:
        with open(os.path.join(homelab, GATEWAY_VARS), encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        raise Stop(f"the lab repository has no {GATEWAY_VARS}") from None
    names, inside = [], False
    for line in text.splitlines():
        if line.startswith("nginx_services:"):
            inside = True
            continue
        if inside and _TOP_KEY.match(line):
            break
        if inside:
            m = _SERVICE.match(line)
            if m:
                names.append(m.group(1))
    if not names:
        raise Stop(f"the lab repository's {GATEWAY_VARS} names no LAN names (nginx_services)")
    m = _ADDRESS.search(text)
    if not m:
        raise Stop(f"the lab repository's {GATEWAY_VARS} has no udm_lan_ip (the gateway's LAN address)")
    address = m.group(1)
    domain = ""
    try:
        with open(os.path.join(homelab, ALL_VARS), encoding="utf-8") as handle:
            d = _DOMAIN.search(handle.read())
            domain = d.group(1) if d else ""
    except OSError:
        pass
    if not domain:
        raise Stop(f"the lab repository's {ALL_VARS} has no proxmox_domain (the LAN names' domain)")
    return {"names": list(dict.fromkeys(names)), "domain": domain, "address": address}


# ------------------------------------------------------------------ the lab's kubeconfig

def kubeconfig(homelab, given, own, environ, home=HOME):
    """Makes sure the lab repository's ansible/kubeconfig.yml is there (the playbook reads the
    cluster's TLS Secrets through it). In bromigos's own copy, a link to yours; never read here.
    Words for what it used."""
    target = os.path.join(homelab, KUBECONFIG)
    source = given or (environ.get("BROMIGOS_LAB_KUBECONFIG") or "").strip()
    if not own:
        if source:
            raise Stop("--kubeconfig is for bromigos's own copy of the lab repository; a folder given with "
                       f"--homelab is used as it is: put the kubeconfig at {KUBECONFIG} in it", BAD)
        if os.path.isfile(target):
            return f"the lab's kubeconfig in {homelab}"
        raise Stop(f"{homelab} has no {KUBECONFIG}; the playbook reads the lab's TLS certificates from the "
                   "cluster through it")
    if not source and os.path.isfile(target) and not os.path.islink(target):
        return "the lab's kubeconfig already in bromigos's copy"
    if not source:
        source = os.path.join(home, "github.com", managedrepos.ORG, "homelab", KUBECONFIG)
    source = os.path.abspath(os.path.expanduser(source))
    if not os.path.isfile(source):
        raise Stop(f"no lab kubeconfig at {source}; the playbook reads the lab's TLS certificates from the "
                   "cluster through it. Give yours: --kubeconfig PATH (your checkout's ansible/kubeconfig.yml)")
    if os.path.islink(target) and os.path.realpath(target) == os.path.realpath(source):
        return f"your lab kubeconfig, {source}"
    if os.path.lexists(target):
        if not os.path.islink(target):
            raise Stop(f"{target} is there and isn't a link: move it away, and bromigos links yours there")
        os.remove(target)
    os.symlink(source, target)
    return f"your lab kubeconfig, {source} (linked into bromigos's copy, never read here)"


# ------------------------------------------------------------------ the playbook

def run_play(args, cwd, say=say, environ=None, home=HOME):
    """The playbook, its screen cut down (playbook.run) with anything key-like hidden.
    (exit code, its whole output) for plan(); the output is never shown as it is. Vault's CA is
    $VAULT_CACERT, else ~/.config/homelab/homelab-ca.crt when it is there."""
    seen = {}
    environ = os.environ if environ is None else environ
    ca = os.path.join(home, ".config", "homelab", "homelab-ca.crt")

    def runner(argv, **kwargs):
        env = dict(kwargs.pop("env", None) or {})
        if not environ.get("VAULT_CACERT") and os.path.isfile(ca):
            env["VAULT_CACERT"] = ca
        p = subprocess.run(argv, env=env, **kwargs)
        seen["out"] = p.stdout or ""
        return p
    code = playbook.run(args, cwd, say=lambda line: say("   " + hide(line)), runner=runner)
    return code, seen.get("out", "")


def plan(output):
    """{label: "add" | "change" | "remove"} from the playbook's --diff of the LAN proxy's site file:
    a map entry only added is a new name, one removed and added is a changed one."""
    plus, minus, in_site, in_diff = [], [], False, False
    for line in (output or "").splitlines():
        if _DIFF_START.match(line):
            in_diff, in_site = True, SITE_FILE in line
            continue
        if _DIFF_AFTER.match(line):
            in_site = in_site or SITE_FILE in line
            continue
        if _DIFF_END.match(line):
            in_diff = in_site = False
            continue
        if not (in_diff and in_site):
            continue
        m = _MAP_LINE.match(line)
        if m and m.group(2) != "default":
            (plus if m.group(1) == "+" else minus).append(m.group(2))
    found = {}
    for label in dict.fromkeys(plus + minus):
        found[label] = "change" if label in plus and label in minus else ("add" if label in plus else "remove")
    return found


def tell(found, lab, done=False, say=say):
    """What the playbook would do to the LAN names (or, done, what is still not there)."""
    full = lambda labels: ", ".join(f"{label}.{lab['domain']}" for label in labels)  # noqa: E731
    add = [label for label, what in found.items() if what == "add"]
    change = [label for label, what in found.items() if what == "change"]
    remove = [label for label, what in found.items() if what == "remove"]
    if add:
        say(("still not on the gateway: " if done else "LAN names it would add: ") + full(add))
    if change:
        say(("still different on the gateway: " if done else "LAN names it would change: ") + full(change))
    if remove:
        say(("still on the gateway, no longer declared: " if done else "LAN names it would remove: ") + full(remove))
    if not found:
        say(f"the LAN names: all {len(lab['names'])} declared are on the gateway already, as declared")
    return add, change, remove


# ------------------------------------------------------------------ the gateway's DNS

def resolve(name, server, which=shutil.which):
    """(addresses, how) for one name: asked of the gateway's DNS with dig, else (no dig) this
    computer's resolver with getent."""
    try:
        if which("dig"):
            p = subprocess.run(["dig", "+short", "+time=3", "+tries=2", f"@{server}", name, "A"], capture_output=True,
                               text=True, timeout=20, stdin=subprocess.DEVNULL)
            return [l.strip() for l in p.stdout.splitlines() if l.strip()] if p.returncode == 0 else [], "dig"
        p = subprocess.run(["getent", "ahostsv4", name], capture_output=True, text=True, timeout=20,
                           stdin=subprocess.DEVNULL)
        return list(dict.fromkeys(l.split()[0] for l in p.stdout.splitlines() if l.split())), "getent"
    except (OSError, subprocess.TimeoutExpired):
        return [], "dig" if which("dig") else "getent"


def verify_names(lab, lookup=resolve, say=say):
    """Each declared name must answer with the gateway's address. The names that don't."""
    wrong, how = [], ""
    for label in lab["names"]:
        name = f"{label}.{lab['domain']}"
        answers, how = lookup(name, lab["address"])
        if lab["address"] not in answers:
            wrong.append(name)
            say(f"   {name}: " + (f"answers {', '.join(answers[:3])}, not the gateway" if answers else "doesn't resolve"))
    where = (f"the gateway's own DNS ({lab['address']})" if how == "dig"
             else "this computer's resolver (dig isn't installed)")
    if wrong:
        say(f"{len(wrong)} of {len(lab['names'])} LAN names don't resolve to the gateway through {where}")
    else:
        say(f"every LAN name resolves to the gateway through {where}: {len(lab['names'])} of {len(lab['names'])}")
    return wrong


# ------------------------------------------------------------------ the step

def router(argv, run=None, which=shutil.which, fetch=None, environ=None, home=HOME, lookup=None):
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
    login = labvault.vault_login(environ, home)
    own = not (opts["homelab"] or (environ.get("BROMIGOS_HOMELAB_REPO") or "").strip())
    homelab = labvault.repo(opts["homelab"], "BROMIGOS_HOMELAB_REPO", "homelab", fetch or managedrepos.get, say=say)
    ansible_dir = os.path.join(homelab, "ansible")
    if not os.path.isfile(os.path.join(ansible_dir, PLAYBOOK)):
        raise Stop(f"the lab repository has no ansible/{PLAYBOOK}")
    lab = declared(homelab)
    kube = kubeconfig(homelab, opts["kubeconfig"], own, environ, home)
    run = run or (lambda a, cwd: run_play(a, cwd, environ=environ, home=home))
    lookup = lookup or (lambda name, server: resolve(name, server, which))
    do = opts["apply"]
    say(f"the lab's router playbook (ansible/{PLAYBOOK}), {len(lab['names'])} LAN names declared, as {login}: "
        + ("putting them on the gateway, after its check" if do
           else "checking what it would change, changing nothing (--apply does it)"))
    say(f"the certificates, from the cluster through {kube}")

    check = ["ansible-playbook", PLAYBOOK, "--check", "--diff"]
    code, out = run(check, ansible_dir)
    if code != 0:
        say("the playbook's check failed (its own words are above)" + ("; nothing was applied" if do else ""))
        return FAILED
    tell(plan(out), lab)
    if not do:
        say("ready: run it again with --apply")
        return OK

    code, _ = run(["ansible-playbook", PLAYBOOK], ansible_dir)
    if code != 0:
        say("the playbook failed (its own words are above)")
        return FAILED
    say("checking again: every declared LAN name should be on the gateway, as declared")
    code, out = run(check, ansible_dir)
    if code != 0:
        say("the check after applying failed (its own words are above)")
        return FAILED
    add, change, remove = tell(plan(out), lab, done=True)
    if add or change or remove:
        say("not done: the gateway's LAN names above aren't as the lab repository says")
        return FAILED
    say(f"asking for each LAN name: it should answer with the gateway's address ({lab['address']})")
    if verify_names(lab, lookup):
        say("not done: the names above don't reach the gateway")
        return FAILED
    say(f"done: all {len(lab['names'])} LAN names are on the gateway and resolve to it, with its certificates")
    return OK


def main(argv):
    if argv and (argv[0] in ("-h", "--help", "help") or "--help" in argv or "-h" in argv):
        print(__doc__.strip())
        return OK
    try:
        return router(argv)
    except Stop as stop:
        print(f"bromigos lab router: {stop.words}", file=sys.stderr)
        return stop.code

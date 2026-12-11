"""`bromigos lab egress-ca COMPANY`: a company's lane egress CA and proxy token in Vault, made
or recertified by the lab repository's own script (scripts/egress-ca.sh), with your own Vault
login.

A company's egress proxy (the lab repository's helm/egress-proxy) needs one Vault entry,
secret/homelab/arc/egress/COMPANY: its CA (ca_crt, ca_key), which may sign certificates only for
the hosts the proxy reads (X.509 name constraints), and its proxy token (proxy_token), which the
company's account broker also reads. Builders can't write homelab/arc/egress/, so this is yours.
In order:

  1. the lab repository: bromigos's own copy, fetched newest from GitHub into
     ~/.cache/bromigos/repos/homelab each run (offline: the copy it has, and how old it is). Your
     own checkouts are never touched. The names the CA may sign for are the script's own
     `permitted` list there;
  2. whether the entry is there (its metadata only: never a value);
  3. what it would write: a new entry (a new CA and proxy token: ca_crt, ca_key, proxy_token),
     or, with --recertify on an entry that is there, a new certificate for the same key and
     subject with the list's names (ca_crt only; the key and proxy token are kept);
  4. with --apply: the script itself, then the entry's metadata again to show it is there.

It never prints a key, a token or a certificate's body: only the certificate's subject, its
names, its end date and its fingerprint, as the script prints them. An entry that is there is
never replaced by a new key here (that would break every running shell): --recertify adds names;
a rotation is the lab repository's own runbook (docs/egress-proxy.md, "The lane's CA").

    bromigos lab egress-ca COMPANY [--recertify] [--apply] [--homelab PATH]

  --recertify       the entry is there: a new certificate for its key, with the names the list
                    has now (after the lab repository adds a host)
  --apply           write it (else say what it would write, changing nothing)
  --homelab PATH    use this folder for the lab repository, as it is (else
                    $BROMIGOS_HOMELAB_REPO; else bromigos's own up-to-date copy)

Vault's address: $VAULT_ADDR, else the overlay's endpoints.vault; its CA is $VAULT_CACERT or
~/.config/homelab/homelab-ca.crt. Your login: $VAULT_TOKEN, else ~/.vault-token.

Exit status: 0 done (or, without --apply, ready), 1 the script failed, 2 a bad option or a
company name, 3 something it needs is missing (a tool, a login, the entry for --recertify).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

from . import labidentity, labvault

HOME = os.path.expanduser("~")
SCRIPT = os.path.join("scripts", "egress-ca.sh")
COMPANY = re.compile(r"[a-z][a-z0-9-]{0,30}")
PERMITTED = re.compile(r"^permitted=\((.*)\)$", re.M)
NEEDS = ("vault", "openssl", "bash")
OK, FAILED, BAD, MISSING = labvault.OK, labvault.FAILED, labvault.BAD, labvault.MISSING
Stop = labvault.Stop
# Script output that is never shown, whatever it says: a PEM body, or a line with a field's value.
_NEVER = re.compile(r"-----BEGIN|PRIVATE KEY|proxy_token=|ca_key=", re.I)


def say(words):
    print(f"bromigos lab egress-ca: {words}")


def entry(company):
    return f"homelab/arc/egress/{company}"


def permitted(homelab):
    """The names the CA may sign for: the script's own `permitted` list."""
    try:
        with open(os.path.join(homelab, SCRIPT), encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        raise Stop(f"the lab repository has no {SCRIPT}") from None
    found = PERMITTED.search(text)
    if not found or not found.group(1).split():
        raise Stop(f"{SCRIPT} has no permitted=(...) list")
    return found.group(1).split()


def there(vault, company):
    """Whether the entry is there, from its metadata (never a value)."""
    status, _ = vault("GET", f"/v1/secret/metadata/{entry(company)}")
    if status == 200:
        return True
    if status == 404:
        return False
    raise Stop(f"Vault answered {status} for secret/{entry(company)}'s metadata: is your login allowed to read it?")


def run_script(args, cwd, env):
    """The script, its output shown line by line but for anything that looks like a value."""
    proc = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True)
    for line in (proc.stdout + proc.stderr).splitlines():
        if line.strip() and not _NEVER.search(line):
            say("   " + line)
    return proc.returncode


def script_env(addr, token, environ=None, home=HOME):
    env = dict(os.environ if environ is None else environ)
    env.update(VAULT_ADDR=addr, VAULT_TOKEN=token)
    ca = env.get("VAULT_CACERT") or os.path.join(home, ".config/homelab/homelab-ca.crt")
    if os.path.isfile(ca):
        env["VAULT_CACERT"] = ca
    return env


def egress_ca(argv, vault=None, run=None, which=shutil.which, fetch=None, addr=None, token=None):
    opts, args, company = {"apply": False, "recertify": False, "homelab": ""}, list(argv), ""
    while args:
        a = args.pop(0)
        if a == "--apply":
            opts["apply"] = True
        elif a == "--recertify":
            opts["recertify"] = True
        elif a == "--homelab" and args:
            opts["homelab"] = args.pop(0)
        elif not a.startswith("-") and not company:
            company = a
        else:
            raise Stop(f"unknown option {a[:40]}: bromigos lab egress-ca COMPANY [--recertify] [--apply] [--homelab PATH]", BAD)
    if not COMPANY.fullmatch(company):
        raise Stop("name the company: bromigos lab egress-ca sandbox (lower-case letters, digits, dashes)", BAD)
    missing = [tool for tool in NEEDS if not which(tool)]
    if missing:
        raise Stop(f"this needs {', '.join(missing)} on this computer")
    addr = addr or labidentity.vault_addr()
    token = token or labidentity.vault_token()
    vault = vault or (lambda method, path, body=None: labidentity.vault_call(addr, token, method, path, body))
    homelab = labvault.repo(opts["homelab"], "BROMIGOS_HOMELAB_REPO", "homelab", fetch, say=say)
    names = permitted(homelab)
    is_there = there(vault, company)
    where = f"secret/{entry(company)}"
    if opts["recertify"] and not is_there:
        raise Stop(f"{where} isn't there yet: run it without --recertify to make it")
    if is_there and not opts["recertify"]:
        say(f"{where} is already there. Nothing to make; to add names after the lab repository adds a host: --recertify. "
            "A new key is a rotation, the lab repository's own runbook (docs/egress-proxy.md, \"The lane's CA\")")
        return OK
    if opts["recertify"]:
        say(f"{where} is there: would sign a new certificate for its key and subject (the key is read into a private "
            "temporary file, never shown), valid two years, and write ca_crt only; the key and the proxy token stay")
    else:
        say(f"{where} isn't there: would make a new CA (EC P-256, valid two years) and a proxy token, and write "
            "ca_crt, ca_key and proxy_token there (none of them shown)")
    say(f"the CA may sign for these names and every name under them: {' '.join(names)}")
    if not opts["apply"]:
        say("ready: run it again with --apply")
        return OK
    args = ["bash", SCRIPT, company] + (["--recertify"] if opts["recertify"] else [])
    say(f"running the lab repository's {SCRIPT}" + (" --recertify" if opts["recertify"] else ""))
    if (run or run_script)(args, homelab, script_env(addr, token)) != 0:
        say("the script failed (its own words are above); run it again once that is fixed")
        return FAILED
    if not there(vault, company):
        say(f"the script finished, but {where} isn't there")
        return FAILED
    say(f"done: {where} is there. The company's egress proxy and broker pick it up within 5 minutes (External Secrets)"
        + ("; restart the proxy so it builds its CA file again: its certificates keep verifying meanwhile" if opts["recertify"] else ""))
    return OK


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help") or "--help" in argv or "-h" in argv:
        print(__doc__.strip())
        return OK if argv else BAD
    try:
        return egress_ca(argv)
    except Stop as stop:
        print(f"bromigos lab egress-ca: {stop.words}", file=sys.stderr)
        return stop.code

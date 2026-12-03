"""`bromigos lab doctor`'s checks on your companies' ghosts (docs/homelab.md, "The lab console").

Two checks, both read-only, both from what this computer already has:

  ghosts.names    the names a sign-in needs resolve here: the session store's (ghosts.toml), and
                  this computer's own name on the lab's private network (tailnet). When the
                  tailnet is up but its names don't resolve, the fix is the resolver's, in the
                  two commands that set it, for this computer's interface and the tailnet's
                  domain as `tailscale status` reports them. Nothing is changed here.
  ghosts.status   each company's "is everything on" (`bromigos ghosts status`): a connection
                  that needs signing in again, one connected but not yet picked up by the lab
                  after the time the lab promises, Google without the customer-material
                  marking, jobs on the lab's models without the gateway key, every Claude
                  account resting, a broker that went quiet. The same gaps, the same words.

They read with your own `bromigos login` and nothing else: no secret store, no stored sign-in of
anyone else's. Without ghosts.toml, only the local tailnet DNS check runs.
"""
import json
import os
import shutil
import socket
import subprocess
import urllib.parse

from . import doctor

# Tailscale's own resolver answers on this address on every tailnet (its "quad-100").
TAILNET_RESOLVER = "100.100.100.100"
ISSUE_SELF_REPAIR = "bromigOS issue #271 tracks repairing this by itself"


def _ghosts():
    try:
        import bromigos_ghosts as G
    except ImportError:
        return None
    return G


def _store_url(G):
    try:
        return G.load_config(need_url=False).get("url")
    except G.Problem:
        return None


def _resolves(host):
    try:
        socket.getaddrinfo(host, None)
        return True
    except (socket.gaierror, UnicodeError, OSError):
        return False


def _run(argv, timeout=6):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.stdout if p.returncode == 0 else None


def tailnet():
    """{"suffix", "self", "interface", "running"} from `tailscale status --json`, or None when
    there is no tailscale here or it doesn't answer."""
    if not shutil.which("tailscale"):
        return None
    out = _run(["tailscale", "status", "--json"])
    if not out:
        return None
    try:
        doc = json.loads(out)
    except ValueError:
        return None
    me = doc.get("Self") or {}
    suffix = (doc.get("MagicDNSSuffix") or (doc.get("CurrentTailnet") or {}).get("MagicDNSSuffix") or "").strip(".")
    iface = "tailscale0"
    for name in sorted(os.listdir("/sys/class/net")) if os.path.isdir("/sys/class/net") else []:
        if name.startswith("tailscale"):
            iface = name
            break
    return {"suffix": suffix, "self": (me.get("DNSName") or "").strip("."), "interface": iface,
            "running": doc.get("BackendState") == "Running",
            "magic_dns": (doc.get("CurrentTailnet") or {}).get("MagicDNSEnabled", True)}


def resolver_fix(net):
    """The fix, in plain words and the commands that do it, for a tailnet whose names don't
    resolve on this computer."""
    lines = [f"Names on your lab's private network ({net['suffix']}) don't resolve on this computer, so a sign-in "
             "that comes back through the lab fails. Let the tailnet set this computer's name lookups: "
             "sudo tailscale set --accept-dns=true"]
    if shutil.which("resolvectl"):
        lines.append(f"Or, until the next restart: sudo resolvectl dns {net['interface']} {TAILNET_RESOLVER} && "
                     f"sudo resolvectl domain {net['interface']} '~{net['suffix']}'")
    lines.append(f"Then run bromigos lab doctor again ({ISSUE_SELF_REPAIR}).")
    return " ".join(lines)


@doctor.check("dns.tailnet", "Private lab names resolve", order=11)
def tailnet_dns():
    G = _ghosts()
    if G and _store_url(G):
        return  # ghosts.names already reports local tailnet DNS alongside the store name.
    net = tailnet()
    if not net or not net["running"] or not net["suffix"] or not net["self"]:
        return
    title = "This computer's name on the lab's private network resolves"
    if not net["magic_dns"]:
        yield doctor.finding("dns.tailnet", title, "warn", "the tailnet's MagicDNS is off")
    elif _resolves(net["self"]):
        yield doctor.finding("dns.tailnet", title, "ok", net["self"])
    else:
        yield doctor.finding("dns.tailnet", title, "fail", f"{net['self']} doesn't resolve here", resolver_fix(net))


@doctor.check("ghosts.names", "Names a sign-in needs resolve here", order=12)
def names():
    G = _ghosts()
    url = _store_url(G) if G else None
    if not url:
        return
    host = urllib.parse.urlsplit(url).hostname or ""
    net = tailnet()
    on_tailnet = bool(net and net["running"] and net["suffix"])
    if net and net["running"] and not net.get("magic_dns"):
        yield doctor.finding("ghosts.names.magicdns", "Your lab's private network has name lookups", "warn",
                             "the tailnet's MagicDNS is off", "Turn MagicDNS on in your lab's private network "
                             "(bromigos lab network status shows it), then run this again.")
    if on_tailnet and net["self"]:
        if _resolves(net["self"]):
            yield doctor.finding("ghosts.names.tailnet", "This computer's name on the lab's private network resolves", "ok", net["self"])
        else:
            yield doctor.finding("ghosts.names.tailnet", "This computer's name on the lab's private network resolves", "fail",
                                 f"{net['self']} doesn't resolve here", resolver_fix(net))
    if not host:
        return
    if _resolves(host):
        yield doctor.finding("ghosts.names.store", f"{host} (your session store) resolves", "ok", "from ghosts.toml")
    elif on_tailnet and host.endswith("." + net["suffix"]):
        yield doctor.finding("ghosts.names.store", f"{host} (your session store) resolves", "fail",
                             "it is on your lab's private network, and that network's names don't resolve here", resolver_fix(net))
    else:
        yield doctor.finding("ghosts.names.store", f"{host} (your session store) resolves", "fail", "this computer can't find it",
                             f"{host} is in ~/.config/bromigos/ghosts.toml. If it is a name on your lab's own network, this "
                             "computer has to be on that network (or use the store's name on the lab's private network, which "
                             "works from anywhere you are connected to it).")


@doctor.check("ghosts.status", "Your companies' ghosts are on", order=14)
def status():
    G = _ghosts()
    if not G or not _store_url(G):
        return
    try:
        url = G.load_config()["url"]
        store = G.Store(url, cache=G.Cache(G.cache_dir(), url))
        store.offline_ok = False
        doc = G.status_view(store)
    except G.SignedOut as e:
        yield doctor.finding("ghosts.status.signin", "Signed in to read your companies", "skip", e.words)
        return
    except G.Problem as e:
        yield doctor.finding("ghosts.status.store", "Your session store answers", "fail", e.words,
                             "Check ghosts.toml's address and that this computer reaches it (ghosts.names, above).")
        return
    for co in doc["companies"]:
        slug, name = co["company"], co["name"]
        if not co["gaps"]:
            yield doctor.finding(f"ghosts.status.{slug}", f"{name}: everything is on", "ok",
                                 f"{sum(1 for j in co['jobs'] if j.get('enabled'))} jobs on; "
                                 f"{len(co['not_connected'])} rows not connected (bromigos connect --company {slug})")
            continue
        for g in co["gaps"]:
            yield doctor.finding(f"ghosts.status.{slug}.{g['id']}", name, "fail" if g["severity"] == "fail" else "warn", g["words"],
                                 g["fix"] or f"bromigos ghosts status --company {slug} shows it with the rest.")

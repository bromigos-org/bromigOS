"""The lab's names on this computer: whether a computer on the lab's private network can look up
the network's names, and the one action that repairs it (docs/lab-network.md, "The lab's names").

A computer on the lab's private network finds the other machines by name: `<device>.<the
network's names>`, answered by Tailscale's own resolver (MagicDNS). That works only when
Tailscale can hand those names to the computer's resolver, which on Linux means systemd-resolved
is the resolver and /etc/resolv.conf points at it. A fresh system resolves through a plain
/etc/resolv.conf that NetworkManager writes, so Tailscale either rewrites that file (and
NetworkManager writes it back) or gives up, and the names don't resolve.

    import bromigos_homelab.labnames as N
    N.check()              # findings, the lab doctor's shape: names.resolver, names.accept, names.self, names.peers
    N.fix()                # as root: resolved on, resolv.conf at its stub, NetworkManager through it,
                           # Tailscale's names accepted; then checks again
    N.stage("/mnt")        # the installer: the same files and units in a system being installed

    bromigos lab network names [--fix] [--json]

Standard library only, so the installer's live system can import it. Nothing here names a lab:
what's expected comes from `tailscale status --json` on this computer.
"""
import ipaddress
import json
import os
import shlex
import socket
import subprocess
import sys
import time

STUB = "/run/systemd/resolve/stub-resolv.conf"
RESOLVED_FILES = (STUB, "/run/systemd/resolve/resolv.conf", "/usr/lib/systemd/resolv.conf")
RESOLV_CONF = "/etc/resolv.conf"
NM_CONF = "/etc/NetworkManager/conf.d/50-bromigos-resolved.conf"
NM_TEXT = ("# bromigOS: NetworkManager hands each network's DNS servers to systemd-resolved, so the lab's\n"
           "# private network can add its own names beside them (bromigos lab network names --fix).\n"
           "[main]\ndns=systemd-resolved\n")
RESOLVED_CONF = "/etc/systemd/resolved.conf.d/50-bromigos-mdns.conf"
RESOLVED_TEXT = ("# bromigOS: Avahi answers .local names on this computer, so systemd-resolved leaves them to it.\n"
                 "[Resolve]\nMulticastDNS=no\n")
PEERS = 3                     # how many online machines the check looks up beside this one
FIX = "bromigos lab network names --fix"


def finding(id, title, status, detail="", fix=""):
    """The lab doctor's finding (doctor.finding), kept here so the installer needs no doctor."""
    return {"id": id, "check": "names", "title": title, "status": status, "detail": detail or "",
            "fix": "" if status == "ok" else (fix or "")}


def _tailscale():
    return shlex.split(os.environ.get("BROMIGOS_TAILSCALE") or "tailscale")


def _out(run, argv, timeout=10):
    try:
        r = run(argv, capture_output=True, text=True, check=False, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def _json(run, argv):
    text = _out(run, argv)
    try:
        return json.loads(text) if text else None
    except ValueError:
        return None


def tailnet(run=subprocess.run):
    """This computer on the lab's private network: {"self": {name, ips}, "peers": [...], "suffix",
    "accept_dns"}, or None when Tailscale isn't running or this computer isn't on a network."""
    st = _json(run, _tailscale() + ["status", "--json"])
    if not isinstance(st, dict) or st.get("BackendState") != "Running" or not isinstance(st.get("Self"), dict):
        return None

    def node(n):
        return {"name": str(n.get("DNSName") or "").rstrip("."), "ips": [str(i) for i in n.get("TailscaleIPs") or []],
                "online": bool(n.get("Online"))}
    prefs = _json(run, _tailscale() + ["debug", "prefs"]) or {}
    peers = [node(p) for p in (st.get("Peer") or {}).values() if isinstance(p, dict)]
    return {"self": node(st["Self"]), "peers": sorted((p for p in peers if p["name"]), key=lambda p: p["name"]),
            "suffix": str(st.get("MagicDNSSuffix") or (st.get("CurrentTailnet") or {}).get("MagicDNSSuffix") or ""),
            "magic": bool((st.get("CurrentTailnet") or {}).get("MagicDNSEnabled", True)),
            "accept_dns": prefs.get("CorpDNS") if isinstance(prefs.get("CorpDNS"), bool) else None}


def resolver(root="/", run=subprocess.run):
    """{"active": systemd-resolved runs, "linked": /etc/resolv.conf points at it, "target": where it points}."""
    path = os.path.join(root, RESOLV_CONF.lstrip("/"))
    target = os.readlink(path) if os.path.islink(path) else ""
    whole = os.path.normpath(os.path.join(os.path.dirname(RESOLV_CONF), target)) if target else ""
    r = _out(run, ["systemctl", "is-active", "systemd-resolved.service"])
    return {"active": (r or "").strip() == "active", "linked": whole in RESOLVED_FILES, "target": whole}


def gateways(root="/"):
    """This computer's default gateways (IPv4, /proc/net/route): the router, which must never be the
    answer for a machine's name on the lab's network."""
    out = set()
    try:
        with open(os.path.join(root, "proc/net/route")) as f:
            next(f, None)
            for line in f:
                w = line.split()
                if len(w) > 2 and w[1] == "00000000" and w[2] != "00000000":
                    out.add(str(ipaddress.IPv4Address(bytes.fromhex(w[2])[::-1])))
    except (OSError, ValueError):
        pass
    return out


def lookup(name):
    """The addresses `name` resolves to here, through the system's resolver (as every program sees it)."""
    try:
        return sorted({a[4][0] for a in socket.getaddrinfo(name, None, proto=socket.IPPROTO_TCP)})
    except (socket.gaierror, UnicodeError, OSError):
        return []


def _name_finding(id, title, node, answer, routers):
    want = set(node["ips"])
    if not answer:
        return finding(id, title, "fail", f"{node['name']} doesn't resolve on this computer",
                       f"This computer can't look up the lab network's names. Repair it with one action: {FIX}")
    if want & set(answer):
        return finding(id, title, "ok", f"{node['name']} is {', '.join(a for a in answer if a in want)}")
    if routers & set(answer):
        return finding(id, title, "fail", f"{node['name']} answers {', '.join(answer)}: your router, not the machine",
                       "Your router answered a name only the lab's network knows: this computer asks the router "
                       f"for every name. Repair it with one action: {FIX}")
    return finding(id, title, "fail", f"{node['name']} answers {', '.join(answer)}, not {', '.join(node['ips'])}",
                   f"Another resolver answers the lab network's names on this computer. Repair it: {FIX}")


def check(root="/", run=subprocess.run, resolve=lookup):
    """Findings: is this computer's resolver one the lab network can add its names to, does Tailscale
    hand them over, and do this computer's own name and a few online machines' names resolve to
    their addresses on the network (never the router's)."""
    net = tailnet(run)
    if net is None:
        return [finding("names.network", "On the lab's private network", "skip",
                        "This computer isn't on a lab network (Tailscale isn't running or hasn't joined)",
                        "Join it: bromigos lab network connect")]
    out = []
    rs = resolver(root, run)
    if rs["active"] and rs["linked"]:
        out.append(finding("names.resolver", "The resolver takes the lab network's names", "ok",
                           "systemd-resolved, and /etc/resolv.conf points at it"))
    else:
        why = ("systemd-resolved isn't running" if not rs["active"] else
               f"/etc/resolv.conf points at {rs['target']}, not systemd-resolved" if rs["target"] else
               "/etc/resolv.conf is a plain file, which NetworkManager rewrites")
        out.append(finding("names.resolver", "The resolver takes the lab network's names", "fail", why,
                           f"Repair it with one action: {FIX} (it asks for your password once)"))
    if not net["magic"]:
        out.append(finding("names.accept", "The lab network hands this computer its names", "warn",
                           "The lab network has its names turned off (MagicDNS)",
                           "In your lab: turn on the network's names (bromigos lab network setup keeps them on)"))
    elif net["accept_dns"] is False:
        out.append(finding("names.accept", "The lab network hands this computer its names", "fail",
                           "Tailscale on this computer is set not to take the network's names (--accept-dns=false)",
                           f"Repair it with one action: {FIX}"))
    else:
        out.append(finding("names.accept", "The lab network hands this computer its names", "ok",
                           f"names end in .{net['suffix']}" if net["suffix"] else "Tailscale takes them"))
    routers = gateways(root)
    me = net["self"]
    if me["name"]:
        out.append(_name_finding("names.self", "This computer's own name on the lab network", me,
                                 resolve(me["name"]), routers))
    for p in [p for p in net["peers"] if p["online"]][:PEERS]:
        out.append(_name_finding("names.peer." + p["name"].split(".")[0], f"{p['name']} resolves", p,
                                 resolve(p["name"]), routers))
    first, looked = out[0], [f for f in out if f["id"].startswith(("names.self", "names.peer"))]
    if first["status"] == "fail" and looked and all(f["status"] == "ok" for f in looked):
        # the names resolve today (Tailscale wrote /etc/resolv.conf itself), until NetworkManager rewrites it
        first.update(status="warn", detail=first["detail"] + "; the names resolve now, until NetworkManager "
                                                              "rewrites /etc/resolv.conf")
    return out


def broken(findings):
    return [f for f in findings if f["status"] == "fail"]


# ------------------------------------------------------------------ the repair

def _avahi(run):
    return (_out(run, ["systemctl", "is-enabled", "avahi-daemon.service"]) or "").strip() == "enabled"


def steps(root="/", run=subprocess.run):
    """The repair as (words, argv, stdin) steps, each one needed now. Runs as root (fix() elevates).
    It never edits a resolver setting a person wrote: it only turns systemd-resolved on and points
    /etc/resolv.conf at it, which is what Tailscale and NetworkManager both expect."""
    out = []
    rs = resolver(root, run)
    if not rs["active"]:
        out.append(("Turn on systemd-resolved", ["systemctl", "enable", "--now", "systemd-resolved.service"], None))
    switching = not rs["active"] or not rs["linked"]       # a working resolver is left as it is
    nm = os.path.join(root, NM_CONF.lstrip("/"))
    if switching and not os.path.exists(nm):
        out.append(("NetworkManager hands DNS to systemd-resolved",
                    ["install", "-D", "-m", "0644", "/dev/stdin", NM_CONF], NM_TEXT))
    mdns = os.path.join(root, RESOLVED_CONF.lstrip("/"))
    if switching and _avahi(run) and not os.path.exists(mdns):
        out.append(("systemd-resolved leaves .local names to Avahi",
                    ["install", "-D", "-m", "0644", "/dev/stdin", RESOLVED_CONF], RESOLVED_TEXT))
    if not rs["linked"]:
        path = os.path.join(root, RESOLV_CONF.lstrip("/"))
        if os.path.exists(path) and not os.path.islink(path):
            out.append(("Keep the old /etc/resolv.conf as /etc/resolv.conf.bromigos-before",
                        ["cp", "-a", RESOLV_CONF, RESOLV_CONF + ".bromigos-before"], None))
        out.append(("Point /etc/resolv.conf at systemd-resolved", ["ln", "-sfn", STUB, RESOLV_CONF], None))
    if switching:
        out.append(("NetworkManager reads its settings again (connections stay up)",
                    ["systemctl", "reload", "NetworkManager.service"], None))
    net = tailnet(run)
    if net is not None and net["accept_dns"] is False:
        out.append(("Tailscale takes the lab network's names", _tailscale() + ["set", "--accept-dns=true"], None))
    if switching and net is not None:
        # tailscaled picks how it hands names over when it starts: once resolved is the resolver
        out.append(("Tailscale starts again, now through systemd-resolved (a few seconds)",
                    ["systemctl", "restart", "tailscaled.service"], None))
    return out


def fix(root="/", run=subprocess.run, resolve=lookup, wait=15, sleep=time.sleep):
    """The one action: every step needed, then the check again (waiting up to `wait` seconds for
    Tailscale to come back). Returns {"ok", "words", "done": [words], "findings"}."""
    if os.geteuid() != 0 and not os.environ.get("BROMIGOS_TAILSCALE"):
        return {"ok": False, "words": f"Repairing needs root: {FIX} asks for your password", "done": [], "findings": []}
    done = []
    for words, argv, stdin in steps(root, run):
        try:
            r = run(argv, input=stdin, text=True, capture_output=True, check=False, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as e:
            return {"ok": False, "words": f"{words}: didn't finish ({e})", "done": done, "findings": []}
        if r.returncode != 0 and argv[:2] != ["systemctl", "reload"]:
            said = ((r.stderr or r.stdout or "").strip().splitlines() or ["no answer"])[-1][:200]
            return {"ok": False, "words": f"{words}: {said}", "done": done, "findings": []}
        done.append(words)
    deadline = time.monotonic() + wait
    while True:
        found = check(root, run, resolve)
        if not broken(found) or time.monotonic() >= deadline:
            break
        sleep(1)
    bad = broken(found)
    if bad:
        words = "Still not resolving: " + "; ".join(f["detail"] for f in bad)
    elif any(f["id"] == "names.network" for f in found):
        words = "Nothing to repair: this computer isn't on a lab network"
    else:
        words = ("Repaired: this computer resolves the lab network's names" if done else
                 "Nothing to repair: this computer resolves the lab network's names")
    return {"ok": not bad, "words": words, "done": done, "findings": found}


def ensure(run=subprocess.run, prefix=()):
    """Right after joining (reach.join_now): the repair's steps, through `prefix` (sudo or pkexec)
    when not root. Quiet when nothing is needed. Returns the steps' words, or raises nothing:
    a join stays a join, and the doctor says what's left."""
    done = []
    for words, argv, stdin in steps("/", run):
        try:
            r = run(list(prefix) + argv, input=stdin, text=True, capture_output=True, check=False, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            break
        if r.returncode != 0 and argv[:2] != ["systemctl", "reload"]:
            break
        done.append(words)
    return done


# ------------------------------------------------------------------ the installer

def stage(root, avahi=None):
    """The installer: a system being installed at `root` resolves the lab network's names from its
    first start. `avahi`: whether that system answers .local names with Avahi (default: whether it
    has Avahi's unit). Returns the paths written and the units enabled."""
    if avahi is None:
        avahi = os.path.exists(os.path.join(root, "usr/lib/systemd/system/avahi-daemon.service"))
    def put(path, text):
        dest = os.path.join(root, path.lstrip("/"))
        os.makedirs(os.path.dirname(dest), mode=0o755, exist_ok=True)
        with open(dest, "w") as f:
            f.write(text)
        os.chmod(dest, 0o644)
        return path
    files = [put(NM_CONF, NM_TEXT)]
    if avahi:
        files.append(put(RESOLVED_CONF, RESOLVED_TEXT))
    conf = os.path.join(root, RESOLV_CONF.lstrip("/"))
    if os.path.lexists(conf):
        os.unlink(conf)
    os.makedirs(os.path.dirname(conf), exist_ok=True)
    os.symlink(STUB, conf)
    files.append(RESOLV_CONF)
    wants = os.path.join(root, "etc/systemd/system/sysinit.target.wants")
    os.makedirs(wants, exist_ok=True)
    link = os.path.join(wants, "systemd-resolved.service")
    if os.path.lexists(link):
        os.unlink(link)
    os.symlink("/usr/lib/systemd/system/systemd-resolved.service", link)
    return {"files": files, "enabled": ["systemd-resolved.service"]}


# ------------------------------------------------------------------ the command line

def _elevate_self(argv):
    """Run `bromigos lab network names --fix` again as root, asking for the password once."""
    me = os.environ.get("BROMIGOS_LAB_BIN") or "/usr/lib/bromigos/bin/bromigos-lab"
    tool = "sudo" if sys.stdin.isatty() else "pkexec"
    return subprocess.run([tool, me, "network", "names"] + argv, check=False).returncode


def print_findings(found, out=print):
    mark = {"ok": "ok  ", "warn": "warn", "fail": "FAIL", "skip": "skip"}
    for f in found:
        out(f"{mark[f['status']]}  {f['title']}: {f['detail']}")
        if f["fix"]:
            out(f"      {f['fix']}")


def main(argv=None):
    """bromigos lab network names [--fix] [--json]."""
    argv = list(sys.argv[1:] if argv is None else argv)
    unknown = [a for a in argv if a not in ("--fix", "--json")]
    if unknown:
        print(f"bromigos lab network names: unknown {unknown[0]} (it takes --fix and --json)", file=sys.stderr)
        return 2
    as_json = "--json" in argv
    if "--fix" in argv:
        if os.geteuid() != 0 and not os.environ.get("BROMIGOS_TAILSCALE"):
            return _elevate_self(argv)
        result = fix()
        if as_json:
            print(json.dumps(result, indent=1))
        else:
            for words in result["done"]:
                print("done  " + words)
            print(result["words"])
        return 0 if result["ok"] else 1
    found = check()
    if as_json:
        print(json.dumps({"ok": not broken(found), "findings": found}, indent=1))
    else:
        print_findings(found)
    return 1 if broken(found) else 0


if __name__ == "__main__":
    sys.exit(main())

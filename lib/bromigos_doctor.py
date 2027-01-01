"""`bromigos doctor`: this computer's own checks in plain words, each with a fix (docs/doctor.md).

  run(env, only)        look, and change nothing: the document `--json` prints
  fix(env, doc)         try the fixes marked safe, look again, and say what helped
  plain(doc, now_ms)    the same document as text

It needs no lab, no company and no account. What bromigOS already checks is asked, not worked
out again: the disk, the services and a restart after an update are `bromigos alerts`' checks
(bromigos_alerts_checks), and what its system pass found with root's rights (the drives, the
backups, the UPS) is read from the file it wrote. The lab network's names are
`bromigos lab network names`' check, where bromigos-lab is installed.

A finding:

    {"id": "sound.server", "check": "sound", "source": "computer",
     "status": "fail" | "warn" | "ok" | "unknown",
     "what": "The sound server isn't running",
     "where": "pipewire.service",
     "since": 1793390400000 or None,        # ms; None: not known
     "confidence": "sure" | "likely" | "unknown",
     "detail": "...",
     "fix": {"say": "...", "commands": ["..."]} or None,
     "safe_to_automate": True | False,
     "proof": {"look": "what shows that it helped", "helped": None | True | False}}

`safe_to_automate` is True only for a finding whose repair is in SAFE below. --fix runs the
commands SAFE names, never text from a finding, and never as root.
"""
import argparse
import concurrent.futures as cf
import ipaddress
import json
import os
import re
import shlex
import stat
import sys
import time

import bromigos_alerts as A
import bromigos_alerts_checks as C
from bromigos_alerts import Failed, Skip

SCHEMA = 1
STATUSES = ("fail", "warn", "unknown", "ok")
CONFIDENCE = ("sure", "likely", "unknown")
DAY, MINUTE = 86400_000, 60_000

# The repairs --fix may run. Each only starts a part of your own session again: nothing is
# deleted, no setting or file changes, and no password is asked.
SAFE = {
    "sound": ["systemctl", "--user", "restart", "pipewire.service", "wireplumber.service", "pipewire-pulse.service"],
    "portal": ["systemctl", "--user", "restart", "xdg-desktop-portal.service"],
}
SAFE_UNITS = {"pipewire.service": "sound", "wireplumber.service": "sound", "pipewire-pulse.service": "sound",
              "xdg-desktop-portal.service": "portal"}
SETTLE_TRIES, SETTLE_S = 4, 1.0          # a service started again needs a moment before it's looked at

LOOKUPS = ("pkgs.bromigos.org", "archlinux.org")
PACKAGE_PROGRAMS = {"pacman", "pamac-daemon", "packagekitd"}
VENDORS = {"0x10de": "NVIDIA", "0x1002": "AMD", "0x8086": "Intel"}


def finding(id, status, what, where="this computer", since=None, confidence="sure", detail="", say="", commands=(),
            action=None, look="", check=None):
    if status not in STATUSES or confidence not in CONFIDENCE:
        raise ValueError(f"finding {id}: {status}, {confidence}")
    wrong = status != "ok"
    return {"id": id, "check": check or id.split(".", 1)[0], "source": "computer", "status": status, "what": what,
            "where": where, "since": since if wrong else None, "confidence": "unknown" if status == "unknown" else confidence,
            "detail": detail, "fix": {"say": say, "commands": list(commands)} if wrong and say else None,
            "safe_to_automate": wrong and action in SAFE,
            "proof": {"look": look, "helped": None} if wrong and look else None, "action": action if wrong else None}


def unknown(id, what, why, say="", commands=(), **more):
    return finding(id, "unknown", what, detail=why, say=say or "Nothing to fix until it can be told.",
                   commands=commands, look="this line says ok, or what is wrong", **more)


# ------------------------------------------------------------------ what the alerts already know

def fresh(at, now, limit=DAY):
    """Whether something looked at then still counts. No time, and one that lies ahead (the clock was changed), don't."""
    return isinstance(at, (int, float)) and -5 * MINUTE <= now - at <= limit


def milliseconds(seconds):
    """A time another program wrote in seconds, in ms; None for what is no time."""
    try:
        return int(seconds * 1000) if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) else None
    except (OverflowError, ValueError):         # one without an end, or no number at all
        return None


def parsed(text):
    """What a program's JSON says; None when it can't be read."""
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def there(env, path):
    """Whether it's there. One that may not be looked at raises Failed: that isn't "no"."""
    try:
        os.stat(env.path(path))
        return True
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as e:
        raise Failed(f"{path} can't be looked at: {e.strerror}")


def listing(env, folder):
    """The names in a folder; None: there is none. One that can't be read raises Failed."""
    try:
        return sorted(os.listdir(env.path(folder)))
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as e:
        raise Failed(f"{folder} can't be read: {e.strerror}")


def whole(doc):
    """Whether a pass's document says what it should, in every line."""
    return isinstance(doc, dict) and isinstance(doc.get("checked_at"), int) \
        and all(isinstance(doc.get(k), list) and len(A.listed(doc, k)) == len(doc[k]) for k in ("checks", "alerts")) \
        and all(a.get("id") and a.get("title") and a.get("severity") in A.RANK for a in doc["alerts"]) \
        and all(c.get("check") and c.get("state") for c in doc["checks"])


class Look:
    """What a check gets: the environment, the alerts' checks, and what the alerts' passes wrote.
    Every check has three outcomes: well, broken, not known. What gave no answer, a broken one or an old
    one is not known: it gets its own line, never counts as well, and never hides what else was found."""

    def __init__(self, env):
        self.env = env
        self.merged = A.read_merged(env)
        self.unread = [p for p in (env.doc_path("system"), env.doc_path("user")) if os.path.lexists(p) and not whole(A.read_json(p))]
        self.standing = {a["id"]: a for a in self.merged["alerts"] if isinstance(a.get("id"), str)}
        self.role = A.role(env)
        self.settings = A.settings(env)

    def ctx(self, scope):
        return A.Context(self.env, scope, self.settings, self.role, False, list(self.standing.values()))

    def since(self, alert_id):
        at = (self.standing.get(alert_id) or {}).get("since")
        return at if isinstance(at, int) else None


STATUS_OF = {"critical": "fail", "needs_you": "warn", "info": "warn"}


# ------------------------------------------------------------------ the checks

def disk(look):
    ctx, found = look.ctx("system"), []
    there_are = [mnt for _, mnt, _ in C.mounts(ctx.env)]
    if not there_are:
        raise Failed("the list of what is mounted (/proc/self/mounts) can't be read, or names no disk")
    for mnt in there_are:
        if mnt in (ctx.settings["disk"].get("ignore") or []):
            continue
        try:
            total, free, avail = ctx.env.statvfs(mnt)
            why = "" if total > 0 and total - free + avail > 0 else "It says it has no size."
        except OSError as e:
            why = f"It can't be asked: {e.strerror or e}"
        if why:
            found.append(unknown(f"disk.{mnt}", f"Whether {mnt} has room can't be told", why, where=mnt,
                                 say="See whether the disk still answers.", commands=[f"df -h {shlex.quote(mnt)}", "bromigos doctor --only alerts"]))
    for a in C.full(ctx):
        found.append(finding(f"disk.{a['subject']}", STATUS_OF[a["severity"]], a["title"], a["subject"], look.since(a["id"]),
                             detail=a["detail"], commands=a["fix"]["commands"],
                             say="See what takes the room, then choose what goes. Nothing is removed by looking.",
                             look=f"{a['subject']} is under the limit again"))
    return found or [finding("disk.space", "ok", "Every disk has room")]


UNIT = re.compile(r"[\w:.@\\-]+\.(service|socket|mount|automount|timer|path|target|swap|slice|scope|device)", re.A)


def services(look):
    found = []
    for scope in ("system", "user"):
        whose = "the system's" if scope == "system" else "your own"
        try:
            failed = C.failed_units(look.ctx(scope))
        except Failed as e:
            found.append(unknown(f"services.{scope}", f"Whether {whose} services run can't be told", str(e)))
            continue
        except Skip:
            if not look.env.find("systemctl"):
                raise
            found.append(unknown(f"services.{scope}", f"Whether {whose} services run can't be told", "systemctl is there and can't be started."))
            continue
        if not all(UNIT.fullmatch(a["subject"]) for a in failed):
            found.append(unknown(f"services.{scope}", f"Whether all of {whose} services run can't be told", "A line of systemctl's answer names no service."))
        for a in failed:
            unit, user = a["subject"], scope == "user"
            if not UNIT.fullmatch(unit):
                continue
            at = C._stamp_ms(C._show(look.env, unit, ["InactiveEnterTimestamp"], user).get("InactiveEnterTimestamp"))
            action = SAFE_UNITS.get(unit) if user else None
            found.append(finding(f"services.{scope}.{unit}", "fail", a["title"], unit, at or look.since(a["id"]),
                                 detail=a["detail"], action=action,
                                 say="Start it again." if action else "Read why it stopped, mend that, then start it again.",
                                 commands=[" ".join(SAFE[action])] if action else a["fix"]["commands"],
                                 look=f"{unit} runs"))
    return found or [finding("services.all", "ok", "No service failed")]


def log_time(line):
    import datetime
    m = re.match(r"\[([^\]]+)\]", line)
    try:
        return int(datetime.datetime.fromisoformat(m.group(1).replace("Z", "+00:00")).timestamp() * 1000) if m else None
    except (ValueError, OverflowError, OSError):
        return None


def unfinished(text):
    """(when it began, how it ended) of the last package change in pacman.log when it didn't
    finish; None when it did. The end is "" when the log just stops."""
    began = None
    for line in (text or "").splitlines():
        if "[ALPM] transaction started" in line:
            began = (log_time(line), "")
        elif "[ALPM] transaction completed" in line:
            began = None
        elif began and (m := re.search(r"\[ALPM\] transaction (failed|interrupted)", line)):
            began = (began[0], m.group(1))
    return began


def package_program(env):
    """Whether a program that installs packages runs now; None: what runs can't be seen."""
    if any((env.read(f"/proc/{p}/comm") or "").strip() in PACKAGE_PROGRAMS for p in env.listdir("/proc") if p.isdigit()):
        return True
    return False if env.read("/proc/1/comm") else None      # who can't see the first program can't see root's others


MIGRATION = re.compile(r"^\d{14}-[a-z0-9-]+$")


def migrations(env):
    """(the steps that failed, the ones never tried, when the first failed one failed): an update's steps for
    your own settings (core's migrate.rs). One that said "not yet" is neither. No log yet means no step was
    tried; a log that is there and can't be read raises Failed, when a step is left."""
    folder = env.environ.get("BROMIGOS_SHARE_DIR")
    names = os.listdir(os.path.join(folder, "migrations")) if folder and os.path.isdir(os.path.join(folder, "migrations")) \
        else listing(env, "/usr/share/bromigos/migrations")
    if names is None:
        raise Failed("bromigOS' list of steps (/usr/share/bromigos/migrations) isn't there")
    state = os.path.join(env.state_home, "bromigos/migrations")
    todo = [i for i in sorted(n[:-3] for n in names if n.endswith(".sh")) if MIGRATION.match(i)
            and not os.path.isfile(os.path.join(state, i))]
    last = {}
    try:
        with A.open_file(os.path.join(state, "log"), errors="replace") as f:
            for line in f:
                if m := re.match(r"== (\S+) (\S+) (Done|Deferred|Failed) ", line):
                    last[m.group(1)] = (m.group(3), log_time(f"[{m.group(2)}]"))
    except FileNotFoundError:
        pass
    except OSError as e:
        if todo:
            raise Failed(f"{os.path.join(state, 'log')} can't be read: {e.strerror}")
    failed = [i for i in todo if last.get(i, ("",))[0] == "Failed"]
    return failed, [i for i in todo if i not in last], last[failed[0]][1] if failed else None


def restart_blind(env):
    """What keeps the alerts' check from telling whether a restart is due, or ""."""
    if not (env.read("/proc/sys/kernel/osrelease") or "").strip():
        return "Which kernel runs can't be read."
    kernels = listing(env, "/usr/lib/modules") or []
    if not any(env.exists(f"/usr/lib/modules/{r}/{x}") for r in kernels for x in ("vmlinuz", "kernel")):
        return "No installed kernel is found in /usr/lib/modules."
    if there(env, "/sys/module/nvidia"):
        if not (env.read("/sys/module/nvidia/version") or "").strip():
            return "Which NVIDIA driver runs can't be read."
        if not any(n.startswith(C.NVIDIA_LIBS) for d in C.LIB_DIRS for n in env.listdir(d)):
            return "The NVIDIA driver runs, but its installed libraries aren't found."
    return ""


SERVER_DONE = {"ok", "nothing", "never", "waiting", "reboot-waiting", "rolled-back", "attention", "failed"}
SERVER_BUSY = {"updating", "verify", "reboot"}


def server_blind(env):
    """What keeps the alerts' check from telling how bromigOS Server's own update stands, or ""."""
    if not there(env, C.SERVER_STATE):
        return "It hasn't written down an update of its own yet."
    if not env.read(C.SERVER_STATE):
        return f"{C.SERVER_STATE} can't be read."
    st = C.server_state(env)
    phase = st.get("phase")
    if phase is None:                           # it holds an update back before it ever did one: that is said by itself
        return "" if st.get("hold") else f"{C.SERVER_STATE} doesn't say."
    if phase in SERVER_BUSY:
        at = st.get("started_ts")
        if not fresh(milliseconds(at), env.now_ms()):
            return f"It is in the middle of one (`{phase}`), and nothing says it began within the last day."
    elif phase not in SERVER_DONE:
        return f"It says `{phase}`, which the doctor doesn't know."
    return ""


def blind(look_why, env):
    try:
        return look_why(env)
    except Failed as e:
        return str(e)


def updates(look):
    env, found = look.env, []
    lock, running = "/var/lib/pacman/db.lck", package_program(env)
    log = env.read("/var/log/pacman.log")
    half = unfinished(log)
    try:
        locked = there(env, lock)
    except Failed as e:
        locked = False
        found.append(unknown("updates.lock", "Whether pacman's lock was left behind can't be told", str(e), where=lock,
                             say="See whether it is there.", commands=[f"sudo ls -l {lock}"]))
    if running is None and (half or locked):
        found.append(unknown("updates.running", "Whether an update runs or stopped half-way can't be told",
                             "pacman's log or its lock says one began, and which programs run can't be seen.",
                             say="See whether one runs. If not, run the update again.",
                             commands=["sudo pgrep -a 'pacman|pamac|packagekitd'", "bromigos update"]))
    elif running and (half or locked):
        found.append(unknown("updates.running", "Packages are being installed right now",
                             "Whether the update finishes can be told once it is through.",
                             say="Let it finish, then look again.", commands=["bromigos doctor"]))
    else:
        if half:
            found.append(finding("updates.packages", "fail", "The last package change didn't finish", "/var/log/pacman.log", half[0],
                                 detail=(f"pacman says it {'was interrupted' if half[1] == 'interrupted' else 'failed'}." if half[1] else "pacman's log stops in the middle of it: the computer "
                                         "may have gone off.") + " Some packages can be new and others old.",
                                 say="Run the update again. It takes a snapshot first.", commands=["bromigos update"],
                                 look="pacman's log says the next package change completed"))
        if "[ALPM] transaction " not in (log or "") and env.exists("/etc/pacman.conf"):
            found.append(unknown("updates.log", "Whether the last update finished can't be told",
                                 "pacman's log isn't there, or can't be read." if log is None else "pacman's log names no package change.",
                                 where="/var/log/pacman.log",
                                 say="See whether the log is there. The next update writes to it again.",
                                 commands=["ls -l /var/log/pacman.log", "bromigos update"]))
        if locked:
            try:
                at = int(os.stat(env.path(lock)).st_mtime * 1000)
            except OSError:
                at = None
            found.append(finding("updates.lock", "fail", "pacman's lock was left behind", lock, at, "likely",
                                 detail="No program that installs packages seems to run, but the lock that one leaves while it works is "
                                        "there. Until it goes, nothing can be installed or updated.",
                                 say="Make sure no update is running. Then remove the lock and run the update.",
                                 commands=["pgrep -a 'pacman|pamac|packagekitd'", f"sudo rm {lock}", "bromigos update"],
                                 look="the lock is gone and an update runs"))
    for a in C.restart(look.ctx("system")):
        found.append(finding("updates.restart", "warn", a["title"], since=look.since(a["id"]), detail=a["detail"],
                             say="Save your work and restart the computer.", commands=["systemctl reboot"],
                             look="the new kernel and graphics driver are the ones that run"))
    if not any(f["id"] == "updates.restart" for f in found) and (why := blind(restart_blind, env)):
        found.append(unknown("updates.restart", "Whether a restart is due can't be told", why,
                             say="If you updated since the last start, restart the computer.", commands=["uname -r", "pacman -Q linux"]))
    try:
        failed, never, at = migrations(env)
    except (Failed, OSError) as e:
        failed, never, at = [], [], None
        found.append(unknown("updates.steps", "Whether a step of an update failed can't be told", str(e),
                             say="Run the update. It does the steps that are left.", commands=["bromigos update"]))
    if failed:
        found.append(finding("updates.steps", "fail", f"A step of the update failed: {failed[0].split('-', 1)[1].replace('-', ' ')}",
                             os.path.join(env.state_home, "bromigos/migrations/log"), at,
                             detail="An update brings your own settings forward in steps. This one failed, and the ones after it wait for it.",
                             say="Run the update again. If the step fails again, its last lines in the log say why.",
                             commands=["bromigos update"], look="the step is marked done"))
    elif never:
        found.append(finding("updates.steps", "warn", f"{len(never)} step{'s' if len(never) != 1 else ''} of an update didn't run yet",
                             os.path.join(env.state_home, "bromigos/migrations"),
                             detail="The packages are new, but your own settings weren't brought forward. It happens when "
                                    "packages are updated with pacman alone.",
                             say="Run the update. It does the steps that are left.", commands=["bromigos update"],
                             look="no step is left"))
    try:
        for a in C.held(look.ctx("system")):
            found.append(finding(f"updates.server.{a['subject'] or 'news'}", STATUS_OF[a["severity"]], a["title"], since=look.since(a["id"]),
                                 detail=a["detail"], say=a["fix"].get("note") or "See where the update stands.",
                                 commands=a["fix"]["commands"], look="`bromigos server status` says the update is through"))
        why = blind(server_blind, env)
    except Skip:
        why = ""                                # only bromigOS Server updates by itself
    except Failed as e:
        why = str(e)
    if why:
        found.append(unknown("updates.server", "How this server's own update stands can't be told", why, where=C.SERVER_STATE,
                             say="Ask the server.", commands=["bromigos server status"]))
    return found or [finding("updates.all", "ok", "No update is half done")]


def held(look):
    env = look.env
    if not env.exists("/etc/pacman.conf"):
        raise Skip("no pacman here")
    kept, found = {}, []
    for key in ("IgnorePkg", "IgnoreGroup"):
        rc, out, err = env.run(["pacman-conf", key], timeout=10)
        kept[key] = out.split() if rc == 0 else []
        if rc != 0:
            found.append(unknown(f"held.{key}", f"Whether {'a package' if key == 'IgnorePkg' else 'a group of packages'} is held back can't be told",
                                 f"pacman-conf: {err.strip() or 'no answer'}"[:200], where="/etc/pacman.conf",
                                 say="Ask it yourself.", commands=[f"pacman-conf {key}"]))
    names = kept["IgnorePkg"] + [f"{g} (a group)" for g in kept["IgnoreGroup"]]
    if not names:
        return found or [finding("held.all", "ok", "No package is held back")]
    n = len(names)
    return found + [finding("held.packages", "warn", f"{n} package{'s are' if n != 1 else ' is'} held back from updates: {', '.join(names[:5])}"
                    + (" and more" if n > 5 else ""), "/etc/pacman.conf",
                    detail="IgnorePkg or IgnoreGroup keeps them as they are. That is somebody's choice, and it can break "
                           "programs that need the newer ones after a while.",
                    say="If you no longer need it, take the names out of those lines. Then update.",
                    commands=["pacman-conf IgnorePkg IgnoreGroup", "sudoedit /etc/pacman.conf", "bromigos update"],
                    look="pacman holds nothing back")]


def default_route(env):
    """Whether this computer has a way out: True, False, or None when that can't be read."""
    v4, v6 = env.read("/proc/net/route"), env.read("/proc/net/ipv6_route")
    rows4 = [r.split() for r in (v4 or "").splitlines()[1:]]
    rows6 = [r.split() for r in (v6 or "").splitlines()]
    way = any(len(r) > 7 and r[0] != "lo" and r[1] == r[7] == "00000000" for r in rows4) or \
        any(len(r) > 9 and r[9] != "lo" and r[0] == "0" * 32 and r[1] == "00" for r in rows6)
    return way or (False if (v4 or "").startswith("Iface") else None)       # no IPv6 file only means it's turned off


def resolv_conf(env):
    """(the text of /etc/resolv.conf or None, where it points or "")."""
    try:
        target = os.readlink(env.path("/etc/resolv.conf"))
    except OSError:
        return env.read("/etc/resolv.conf"), ""
    target = os.path.normpath(os.path.join("/etc", target))
    return env.read(target), target


def tailscale(env):
    """(what `tailscale status` says, or {}; why it says nothing). None without it, and with its service off:
    then there is nothing to ask. A service that failed is in `services`."""
    if not env.find("tailscale"):
        return None
    rc, out, err = env.run(["tailscale", "status", "--json", "--peers=false"], timeout=10)
    if rc == 0:
        said = parsed(out)
        if isinstance(said, dict) and isinstance(said.get("BackendState"), str) and isinstance(said.get("Self") or {}, dict):
            return said, ""
        return {}, "Its answer can't be read."
    if C._show(env, "tailscaled.service", ["ActiveState"]).get("ActiveState") in ("inactive", "failed"):
        return None
    return {}, (err.strip().splitlines() or ["It gave no answer."])[-1][:200]


def lab_names(env):
    """The lab network's names on this computer: bromigos-lab's own check, where it's installed."""
    asked = tailscale(env)
    if asked is None:
        return []
    try:
        from bromigos_homelab import labnames
    except ImportError:
        return []
    row = lambda f: finding(f"network.{f['id']}", f["status"], f["title"], "the lab's private network", detail=f["detail"],  # noqa: E731
                            say=f["fix"], look="the same check says ok")

    def blank(why):
        return unknown("network.lab", "Whether the lab's names are found can't be told", why, where="the lab's private network",
                       say="Ask the lab's own check.", commands=["bromigos lab network names"])
    if not asked[0]:
        return [blank(asked[1])]
    import subprocess

    def run(argv, timeout=10, **_):
        rc, out, err = env.run(argv, timeout=timeout or 10)
        if rc == 127:
            raise FileNotFoundError(argv[0])
        return subprocess.CompletedProcess(argv, rc, out, err)

    unasked = []            # names nobody answered for in time, or getent couldn't ask for: that isn't "not found"

    def resolve(name):
        rc, out, _ = env.run(["getent", "ahosts", name], timeout=8)
        if rc not in (0, 2):
            unasked.append(name)
        return sorted({line.split()[0] for line in out.splitlines() if line.split()}) if rc == 0 else []
    try:
        rows = labnames.check(env.root, run, resolve)
        found = [row(f) for f in rows if f["status"] in ("warn", "fail") and not any(f["detail"].startswith(f"{n} ") for n in unasked)]
    except Exception as e:  # its own fault never hides what the network's other looks found
        return [blank(f"the check broke: {type(e).__name__}: {e}"[:300])]
    if asked[0]["BackendState"] == "Running" and any(f["status"] not in ("ok", "warn", "fail") for f in rows):
        found.append(blank("Tailscale runs, and the check couldn't ask it."))
    elif unasked:
        found.append(blank(f"Nobody answered for {', '.join(unasked)}."))
    return found


LATE = "late"


def name_found(env, name):
    """True; False: it was asked and not found; LATE: nobody answered in time; None when getent doesn't say: it isn't
    there, or its answer is none that getent(1) names."""
    rc, out, _ = env.run(["getent", "ahosts", name], timeout=8)
    if rc in (2, 124):
        return LATE if rc == 124 else False
    try:
        return bool(rc == 0 and ipaddress.ip_address(out.split()[0].split("%")[0])) or None
    except (ValueError, IndexError):
        return None


def network(look):
    env = look.env
    way = default_route(env)
    if way is None:
        return [unknown("network.route", "Whether this computer is online can't be told", "/proc/net/route can't be read")]
    if not way:
        rc, out, _ = env.run(["nmcli", "-t", "-f", "STATE", "general"], timeout=10)
        off = rc == 0 and out.strip() == "asleep"
        return [finding("network.route", "warn", "Networking is turned off" if off else "This computer isn't connected to a network",
                        detail="Everything on this computer works without one, except updates and what is online.",
                        say="Turn it on." if off else "Connect the cable, or join a Wi-Fi network.",
                        commands=["nmcli networking on"] if off else ["bromigos net scan", "bromigos net"],
                        look="this computer has a way out again"),
                unknown("network.names", "Whether names are found can't be told", "That needs a network.")]
    found = []
    text, target = resolv_conf(env)
    if text is None and blind(lambda e: "x" if there(e, target or "/etc/resolv.conf") else "", env):
        found.append(unknown("network.resolver", "Whom this computer asks for names can't be told", "The file is there and can't be read.",
                             where="/etc/resolv.conf", say="See who may read it.", commands=["ls -lL /etc/resolv.conf"]))
    elif not re.search(r"^\s*nameserver\s+\S", text or "", re.M):
        stub = target.startswith("/run/systemd/resolve/")
        found.append(finding("network.resolver", "fail", "This computer doesn't know whom to ask for names", "/etc/resolv.conf",
                             detail=("It points at systemd-resolved, which left no answer there: it doesn't run." if stub else
                                     "It names no name server.") + " Web pages and updates can't be found by name.",
                             say="Start systemd-resolved." if stub else "Let NetworkManager write it again.",
                             commands=["sudo systemctl enable --now systemd-resolved.service" if stub else
                                       "sudo systemctl restart NetworkManager.service"],
                             look="a name is found"))
    if not any(f["status"] == "fail" for f in found):
        asked = [name_found(env, LOOKUPS[0])]
        if asked[0] in (False, LATE):
            asked.append(name_found(env, LOOKUPS[1]))
        if None in asked:
            found.append(unknown("network.names", "Whether names are found can't be told",
                                 "getent gave no answer that can be read." if env.find("getent") else "getent isn't installed"))
        elif True not in asked:
            _, state, _ = env.run(["nmcli", "-t", "-f", "CONNECTIVITY", "general"], timeout=10)
            if state.strip() == "portal":
                found.append(finding("network.names", "warn", "This network wants you to sign in on a page first",
                                     detail="Hotels and cafés do that. Until then nothing online is reached.",
                                     say="Open the page in your browser and sign in.",
                                     commands=["bromigos open-url http://ping.archlinux.org"], look="a name is found"))
            elif LATE in asked:
                found.append(unknown("network.names", "Whether names are found can't be told", "Nobody answered in time. The name server "
                                     "or the router may be slow or down.", say="Look again in a minute. If it stays, see which name "
                                     "server is asked, and restart the router.", commands=["resolvectl status"]))
            else:
                found.append(finding("network.names", "fail", "Names aren't found", "/etc/resolv.conf", confidence="likely",
                                     detail=f"The network is there, but {' and '.join(LOOKUPS)} weren't found. The name server may be "
                                            "down, or the router has no way out.",
                                     say="See which name server is asked. Restart the router, or choose another name server in "
                                         "Settings › Network.", commands=["resolvectl status", "bromigos net"], look="a name is found"))
        elif asked[0] is LATE:
            found.append(unknown("network.names", f"Whether {LOOKUPS[0]} is found can't be told", "Nobody answered in time. Another name is found.",
                                 say="Look again in a few minutes.", commands=[f"getent ahosts {LOOKUPS[0]}"]))
        elif len(asked) > 1:
            found.append(finding("network.names", "warn", f"{LOOKUPS[0]} isn't found, and other names are", "/etc/resolv.conf", confidence="likely",
                                 detail="bromigOS' own updates come from there. The name may be held back on your network, by a "
                                        "filter in the router or the name server, or not answer for a moment.",
                                 say="Look again in a few minutes. If it stays, let the name through in that filter.",
                                 commands=[f"getent ahosts {LOOKUPS[0]}"], look="the name is found"))
    found += lab_names(env)
    return found or [finding("network.all", "ok", "The network is there, and names are found")]


PULSE = "pipewire-pulse.service"            # what programs play through, and what pactl asks


def sound_outputs(env):
    """The names of what sound can play on, without the stand-in PipeWire uses when there is nothing. None: no answer,
    or one with a line that isn't an output's (its number, a tab, its name). pactl's question starts the part it asks
    (pipewire-pulse.service) when that doesn't run, so then it isn't asked."""
    if part(env, PULSE).get("ActiveState") != "active":
        return None
    rc, out, _ = env.run(["pactl", "list", "short", "sinks"], timeout=10)
    rows = [x.split("\t") for x in out.splitlines() if x.strip()]
    if rc != 0 or not all(len(r) > 1 and r[0].isdigit() and r[1].strip() for r in rows):
        return None
    return [r[1] for r in rows if r[1] != "auto_null"]


def part(env, unit):
    """What your session says of one of its units; {} when it says nothing, or only half."""
    said = C._show(env, unit, ["LoadState", "ActiveState", "InactiveEnterTimestamp"], user=True)
    return said if said.get("LoadState") and said.get("ActiveState") else {}


def sound(look):
    env = look.env
    server = part(env, "pipewire.service")
    if not server:
        raise Failed("your session's services can't be asked (run it as yourself, in your session)")
    if server.get("LoadState") == "not-found":
        raise Skip("PipeWire isn't installed")
    if server.get("LoadState") != "loaded":
        raise Failed(f"your session can't start pipewire.service: it says `{server['LoadState']}`")
    fix = {"say": "Start the sound server again. What plays now stops for a moment.", "commands": [" ".join(SAFE["sound"])],
           "action": "sound"}
    manager = part(env, "wireplumber.service")
    unasked = "" if manager else "the part that connects your speakers (wireplumber.service) can't be asked"
    waits = False
    if server.get("ActiveState") == "inactive":
        socket = part(env, "pipewire.socket")
        if not socket:
            unasked, waits = unasked or "what starts the sound server (pipewire.socket) can't be asked", None
        else:
            waits = socket.get("ActiveState") == "active"       # it starts when something plays, and the manager with it
    found = []
    if server.get("ActiveState") != "active" and waits is False:
        found = [finding("sound.server", "fail", "The sound server isn't running", "pipewire.service",
                         C._stamp_ms(server.get("InactiveEnterTimestamp")) or None, detail="No program can play or record.",
                         look="pipewire.service runs", **fix)]
    elif manager.get("LoadState") == "loaded" and (manager.get("ActiveState") == "failed" if server.get("ActiveState") != "active" else
                                                   manager.get("ActiveState") != "active"):
        found = [finding("sound.manager", "fail", "The part that connects your speakers isn't running", "wireplumber.service",
                         C._stamp_ms(manager.get("InactiveEnterTimestamp")) or None,
                         detail="Nothing joins the sound server to your speakers and microphone.",
                         look="wireplumber.service runs", **fix)]
    if unasked and not found:
        raise Failed(unasked)
    if found:           # what is known to be broken is said, whatever couldn't be asked beside it
        return found + ([unknown("sound.check", "Whether the rest of the sound is well can't be told", unasked)] if unasked else [])
    if waits:
        return [finding("sound.server", "ok", "The sound server starts when something plays")]
    pulse = part(env, PULSE).get("ActiveState")
    if pulse == "inactive" and part(env, "pipewire-pulse.socket").get("ActiveState") == "active":
        return [finding("sound.server", "ok", "The sound server runs, and the part programs play through starts when something plays")]
    if pulse != "active":
        raise Failed(f"the part programs play through ({PULSE}) " + ("doesn't run, and asking for the outputs would start it" if pulse else "can't be asked"))
    outputs = sound_outputs(env)
    if outputs is None:
        raise Failed("pactl gave no answer that can be read")
    if outputs:
        return [finding("sound.output", "ok", "Sound has somewhere to play")]
    cards = env.read("/proc/asound/cards")
    if not (cards or "").strip() and env.exists("/proc/asound"):
        raise Failed("the list of sound cards (/proc/asound/cards) can't be read")
    if cards is None or "no soundcards" in cards:       # no /proc/asound at all: the kernel's sound part isn't loaded
        return [finding("sound.card", "fail", "No sound card is found", "/proc/asound/cards",
                        detail="The kernel sees no sound card, so there is nothing to play on. It can be off in the computer's "
                               "setup (UEFI), or its driver didn't load.",
                        say="Connect speakers or a headset by USB or Bluetooth, or see what the kernel said about sound.",
                        commands=["journalctl -k -b --grep 'snd|sof|audio' --no-pager"], look="a sound card is listed")]
    return [finding("sound.output", "warn", "No speaker or headset is found", "PipeWire", confidence="likely",
                    detail="There is a sound card, but nothing to play on. Nothing may be plugged in, or the sound server lost it.",
                    look="an output is listed", **fix)]


def driver(env, path):
    """Whether a driver runs the device: the kernel's link leads to one of its drivers (a folder in .../drivers/). False:
    there is no link. Anything else there raises Failed."""
    try:
        to = os.readlink(env.path(path))
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as e:
        raise Failed(f"{path} isn't the kernel's link to a driver: {e.strerror}")
    try:
        if os.path.basename(os.path.dirname(to)) == "drivers" and stat.S_ISDIR(os.stat(env.path(path)).st_mode):
            return True
    except OSError as e:
        raise Failed(f"{path} leads to no driver: {e.strerror}")
    raise Failed(f"{path} leads to something that is no driver")


def graphics(look):
    env, found, cards = look.env, [], 0
    base = "/sys/bus/pci/devices"
    for slot in listing(env, base) or []:
        kind = (env.read(f"{base}/{slot}/class") or "").strip()
        if not re.fullmatch(r"0x[0-9a-f]{6}", kind):
            found.append(unknown(f"graphics.{slot}", "Whether a device is a graphics card without a driver can't be told",
                                 "What kind of device it is can't be read.", where=slot, say="See what it is.", commands=[f"lspci -k -s {slot}"]))
            continue
        if not kind.startswith("0x03"):
            continue
        cards += 1
        try:
            if driver(env, f"{base}/{slot}/driver"):
                continue
        except Failed as e:
            found.append(unknown(f"graphics.{slot}", "Whether a graphics card has its driver can't be told", str(e), where=slot,
                                 say="See what runs it.", commands=[f"lspci -k -s {slot}"]))
            continue
        maker = VENDORS.get((env.read(f"{base}/{slot}/vendor") or "").strip(), "")
        found.append(finding(f"graphics.{slot}", "fail", f"{'An ' + maker if maker in ('NVIDIA', 'AMD', 'Intel') else 'A'} graphics card has no driver",
                             slot, detail="The card is there, but no driver runs it. The desktop is slow or uses another card, and games don't start.",
                             say="See what this card needs, then set it up and restart.",
                             commands=["bromigos hw setup --dry-run", "bromigos hw setup"], look="a driver runs the card"))
    if not cards and not found:
        raise Skip("no graphics card here")
    return found or [finding("graphics.driver", "ok", "Every graphics card has its driver")]


def iso_ms(text):
    at = log_time(f"[{text}]") if text else None
    return at if at and at > 0 else None


SIGN_IN_OLD = 7 * DAY           # how long "the service took it" counts for a sign-in nothing used since


def noted_sign_ins(env):
    """(findings, the ones that are well) of bromigOS's own note."""
    found, good = [], []
    path, now = os.path.join(env.state_home, "bromigos/sign-ins.json"), env.now_ms()
    notes = A.read_json(path)
    if not isinstance(notes, dict):
        if os.path.lexists(path):
            return [unknown("sign-ins.notes", "Whether a bromigOS sign-in ran out can't be told", "The note of how each one stands can't be read.",
                            where=path, say="Remove the note. Each sign-in writes its line again when it is next used.", commands=[f"rm {shlex.quote(path)}"])], []
        notes = {}
    for provider, rows in sorted(notes.items()):
        for name, row in sorted(rows.items()) if isinstance(rows, dict) and rows else (("default", None),):
            row = row if isinstance(row, dict) else {}
            title = f"{row['title'] if row.get('title') and isinstance(row['title'], str) else provider}{'' if name == 'default' else f' ({name})'}"
            at, until = milliseconds(row.get("at")), milliseconds(row.get("until"))
            # `until` is always written, None for a sign-in that renews itself: without it nobody knows whether it ended
            half = row.get("state") != "signed-in" or "until" not in row or until is None and row["until"] is not None
            if row.get("state") == "ended" or row.get("state") == "signed-in" and until is not None and until <= now:
                found.append(finding(f"sign-ins.{provider}.{name}", "warn", f"Your {title} sign-in ran out", "your login keyring",
                                     at if row["state"] == "ended" else until,
                                     detail="The service no longer takes it. What needs it stands still until you sign in again.",
                                     say="Sign in again.", commands=["bromigos login"] if provider == "bromigos" and name == "default" else
                                     [f"bromigos account login {shlex.quote(provider)}" + ("" if name == "default" else f" --as {shlex.quote(name)}")],
                                     look="the service takes the new sign-in"))
            elif not half and fresh(at, now, SIGN_IN_OLD):
                good.append(title)
            else:
                why = "Its line in the note says nothing the doctor knows." if half else \
                    "Nothing says when the service last took it." if at is None or at > now else \
                    f"The service last renewed it {A.ago(now - at)}, and it can have ended since."
                found.append(unknown(f"sign-ins.{provider}.{name}", f"Whether your {title} sign-in ran out can't be told", why, where=path,
                                     say="Use it once, or see your sign-ins yourself.", commands=["bromigos account list"]))
    if not found and not good:
        found.append(unknown("sign-ins.all", "Whether a bromigOS sign-in ran out can't be told",
                             "No sign-in has written down yet how it stands, and the doctor never opens one to see.",
                             say="See your sign-ins yourself.", commands=["bromigos account list"]))
    return found, good


def sign_ins(look):
    """Only what is written down without opening a sign-in: bromigOS's note of how each one stands
    (bromigos_account), and what Tailscale says about its own."""
    env = look.env
    found, good = noted_sign_ins(env)
    asked = tailscale(env)
    if asked is not None:
        said, why = asked
        me = said.get("Self") or {}             # this computer's own line: without one the answer is half
        state, expires = said.get("BackendState"), me.get("KeyExpiry")
        ends = iso_ms(expires) if isinstance(expires, str) else None
        left = ends - env.now_ms() if ends else None
        if state == "NeedsLogin" or (left is not None and left <= 0):
            found.append(finding("sign-ins.tailscale", "warn", "This computer's Tailscale sign-in ran out", "Tailscale",
                                 ends if left is not None and left <= 0 else None,
                                 detail="Your private network isn't reached until you sign in again.", say="Sign in again.",
                                 commands=["sudo tailscale up"], look="Tailscale says it runs"))
        elif state == "Running" and left is not None and left < 7 * DAY:
            found.append(finding("sign-ins.tailscale", "warn", f"This computer's Tailscale sign-in runs out in {max(1, left // DAY)} "
                                 f"day{'s' if left // DAY > 1 else ''}", "Tailscale", detail="After that your private network isn't reached.",
                                 say="Sign in again before then.", commands=["sudo tailscale up --force-reauth"],
                                 look="Tailscale names a later day"))
        elif state == "Running" and me and (ends or expires is None):      # without a day it never ends
            good.append("Tailscale")
        elif state != "Stopped":                                # turned off by a person: nothing to sign in to
            found.append(unknown("sign-ins.tailscale", "Whether this computer's Tailscale sign-in ran out can't be told",
                                 why or ("It doesn't say when it ends." if state == "Running" else f"Tailscale says `{state}`."), where="Tailscale",
                                 say="Ask it yourself.", commands=["tailscale status"]))
    return found or [finding("sign-ins.all", "ok", f"No sign-in ran out, of those that say so: {', '.join(good)}")]


COVERED = {"disk.full", "systemd.failed", "update.restart", "update.held"}
LOOKED_AT = {"disk.smart": "the drives are healthy", "disk.scrub": "the files on the drives are whole", "backup.restic": "the backups ran",
             "power.ups": "the UPS is well", "update.waiting": "updates wait", "game.steam": "Steam is well"}
NEEDED = ("disk.smart", "disk.scrub", "backup.restic", "power.ups")         # the system pass always has a line of each
ONCE = {c.name for c in C.REGISTRY if c.boot_only}                          # looked at once after a start: never old


def standing(look):
    """What `bromigos alerts`' passes found and the checks above didn't look at: most of it needs root."""
    found, now = [], look.env.now_ms()
    looked = {c.get("check"): c.get("ran_at") for c in look.merged["checks"] if c.get("state") == "ran"}
    for a in look.standing.values():
        if a.get("check") in COVERED or a["severity"] == "info":
            continue
        fx = a["fix"] if isinstance(a.get("fix"), dict) else {}
        seen = looked.get(a.get("check"))           # None: it couldn't look since, so what it found may be over
        found.append(finding(f"alerts.{a['id']}", STATUS_OF[a["severity"]], a.get("title") or a["id"], a.get("subject") or "this computer",
                             a.get("since") if isinstance(a.get("since"), int) else None,
                             "sure" if fresh(seen, now) else "likely", detail=a.get("detail") or "",
                             say=fx.get("note") or "See what it read.", commands=fx.get("commands") or ["bromigos alerts"],
                             look="the next pass of `bromigos alerts` no longer lists it"))
    for path in look.unread:
        found.append(unknown(f"alerts.file.{os.path.basename(path).split('.')[0]}", "Not everything the alerts wrote down can be read",
                             "The file is there, and it or a line of it is broken. The next pass writes it again.", where=path,
                             say="Look now.", commands=["sudo bromigos alerts check --system" if path == look.env.doc_path("system") else "bromigos alerts check"]))
    at = look.merged.get("system_checked_at")
    came = fresh(at, now)
    rows = [(c["scope"], c["check"], c) for c in look.merged["checks"] if c.get("check")]     # without one: `unread` says so
    if came:            # the pass came, but was each of these looked at in it? A pass of one check leaves the others' lines as they were
        rows += [("system", name, {}) for name in NEEDED if ("system", name) not in {r[:2] for r in rows}]
    for scope, name, c in rows:
        state, seen = c.get("state"), c.get("ran_at")
        if name in COVERED:
            continue
        if state == "failed":
            why = str(c.get("error") or "The check gave no reason.")
        elif state in ("ran", "skipped") and (name in ONCE or fresh(seen, now) or scope == "system" and not came):
            continue                                                        # a whole pass that is old has one line, below
        else:
            why = f"It was last looked at {A.ago(now - seen)}." if isinstance(seen, int) and seen <= now else "Nothing says when it was last looked at."
        found.append(unknown(f"alerts.{name}", f"Whether {LOOKED_AT.get(name, f'`{name}` is well')} can't be told", why,
                             say="Look again, and read what it says.",
                             commands=["sudo bromigos alerts check --system" if scope == "system" else "bromigos alerts check"]))
    if not came and isinstance(at, int):
        found.append(unknown("alerts.system", f"The drives, backups and UPS were last checked {A.ago(now - at)}" if at <= now else
                             "When the drives, backups and UPS were last checked can't be told",
                             "bromigOS looks at them every 15 minutes, and something keeps it from that." if at <= now else
                             "The time written down lies ahead: the clock was changed.", say="Look now.",
                             commands=["sudo bromigos alerts check --system", "systemctl status bromigos-alerts.timer"]))
    elif not came and look.env.doc_path("system") not in look.unread:
        found.append(unknown("alerts.system", "The drives, backups and UPS weren't checked yet",
                             "bromigOS looks at them as root, two minutes after a start and then every 15 minutes.",
                             say="Look now.", commands=["sudo bromigos alerts check --system"]))
    return found or [finding("alerts.all", "ok", "The drives, backups and UPS need nothing")]


CHECKS = [("disk", "disk space", disk), ("services", "services", services), ("updates", "updates", updates),
          ("held", "packages held back", held), ("network", "network and names", network), ("sound", "sound", sound),
          ("graphics", "graphics driver", graphics), ("sign-ins", "sign-ins", sign_ins), ("alerts", "drives and backups", standing)]
NAMES = {id: name for id, name, _ in CHECKS}


# ------------------------------------------------------------------ running them

def _one(look, id, name, fn):
    try:
        return {"check": id, "state": "ran", "why": None}, fn(look)
    except Skip as e:
        return {"check": id, "state": "skipped", "why": str(e)}, []
    except Failed as e:
        why = str(e)
    except Exception as e:  # a check's own fault never hides the others
        why = f"the check broke: {type(e).__name__}: {e}"[:300]
    return {"check": id, "state": "failed", "why": why}, [unknown(f"{id}.check", f"{name[0].upper()}{name[1:]}: can't be told", why)]


ORDER = {s: i for i, s in enumerate(STATUSES)}


def run(env, only=None):
    look = Look(env)
    todo = [c for c in CHECKS if not only or c[0] in only]
    with cf.ThreadPoolExecutor(len(todo)) as pool:
        got = list(pool.map(lambda c: _one(look, *c), todo))
    findings = [f for _, rows in got for f in rows]
    return document([row for row, _ in got], findings, env.now_ms())


def document(checks, findings, now):
    return {"schema": SCHEMA, "checked_at": now, "checks": checks,
            "summary": {s: sum(f["status"] == s for f in findings) for s in STATUSES},
            "findings": sorted(findings, key=lambda f: ORDER[f["status"]])}


def proved(env, f):
    """Whether the very thing a repaired finding named is well now, asked by itself: True, False, or None when it
    can't be told. That a finding is gone proves nothing, since another fault can keep its check from getting there."""
    if f["where"].endswith(".service"):
        state = C._show(env, f["where"], ["ActiveState"], user=True).get("ActiveState")
        return state == "active" if state else None
    if f["id"] == "sound.output":
        outputs = sound_outputs(env)
        return None if outputs is None else bool(outputs)
    return None


def fix(env, doc, sleep=time.sleep):
    """Run the repairs SAFE names for what was found, look again, and say of each finding whether it
    helped. Returns the new document, with `fixed`: what was run."""
    wanted = [f for f in doc["findings"] if f["safe_to_automate"] and f["action"] in SAFE]
    ran = []
    for action in sorted({f["action"] for f in wanted}):
        rc, _, err = env.run(SAFE[action], timeout=40)
        ran.append({"command": " ".join(SAFE[action]), "ok": rc == 0, "said": err.strip()[:300],
                    "for": [f["id"] for f in wanted if f["action"] == action]})
    for turn in range(SETTLE_TRIES if ran else 0):
        sleep(SETTLE_S)
        for f in wanted:
            f["proof"]["helped"] = proved(env, f)
        if all(f["proof"]["helped"] for f in wanted):
            break
    after = run(env, {c["check"] for c in doc["checks"]}) if ran else doc
    for f in wanted:
        # the last word is the last look's: what is listed again wasn't helped, and the rest is asked once more after it
        still = next((x for x in after["findings"] if x["id"] == f["id"] and x["status"] in ("warn", "fail")), None)
        f["proof"]["helped"] = False if still else proved(env, f)
        if still:
            still["proof"]["helped"] = False
    return dict(after, fixed=[dict(r, helped=[f["proof"]["helped"] for f in wanted if f["id"] in r["for"]]) for r in ran],
                before=wanted)


def public(doc):
    """The document as --json prints it: without the name of the repair, which is this program's own."""
    strip = lambda rows: [{k: v for k, v in f.items() if k != "action"} for f in rows]  # noqa: E731
    return dict(doc, findings=strip(doc["findings"]), **({"before": strip(doc["before"])} if "before" in doc else {}))


# ------------------------------------------------------------------ as text

WORDS = {"fail": "PROBLEM", "warn": "LOOK", "unknown": "UNKNOWN", "ok": "ok"}
SURE = {"sure": "sure", "likely": "likely, not sure", "unknown": "not known"}
HELPED = {True: "it helped", False: "it didn't help", None: "whether it helped can't be told"}


def clean(text):
    """One line, without what could steer a terminal: a service's name is somebody else's text."""
    return "".join(ch if ch.isprintable() else " " for ch in str(text)).strip()


def plain(doc, now_ms):
    out, pad = [], " " * 9
    for r in doc.get("fixed", ()):
        out.append(f"Ran: {r['command']}" + ("" if r["ok"] else f" (it failed: {clean(r['said']) or 'no reason given'})"))
        for id, helped in zip(r["for"], r["helped"]):
            what = next(f["what"] for f in doc["before"] if f["id"] == id)
            out.append(f"     {clean(what)}: {HELPED[helped]}")
    if "fixed" in doc:
        out += [] if out else ["Nothing found here has a fix that is safe to run by itself."]
        out.append("")
    for f in doc["findings"]:
        if f["status"] == "ok":
            continue
        out.append(f"{WORDS[f['status']]:<8} {clean(f['what'])}")
        since = A.ago(now_ms - f["since"]) if f["since"] else "not known"
        out.append(f"{pad}Where: {clean(f['where'])}. Since: {since}. Confidence: {SURE[f['confidence']]}.")
        if f["detail"]:
            out.append(pad + clean(f["detail"]))
        if f["fix"]:
            out.append(f"{pad}Fix: {clean(f['fix']['say'])}")
            out += [f"{pad}  $ {clean(c)}" for c in f["fix"]["commands"]]
        out.append(f"{pad}Safe to automate: " + ("yes, `bromigos doctor --fix` does it." if f["safe_to_automate"] else "no, it's yours to do."))
        if f["proof"]:
            out.append(f"{pad}It helped when: {clean(f['proof']['look'])}.")
        out.append("")
    fine = [clean(f["what"]) for f in doc["findings"] if f["status"] == "ok"]
    out += [f"{WORDS['ok']:<8} {x}" for x in fine]
    s = doc["summary"]
    wrong = s["fail"] + s["warn"]
    out.append(f"{'Nothing' if not wrong else wrong} to look at" + (f", {s['unknown']} that can't be told" if s["unknown"] else "") + ".")
    return "\n".join(out)


def main(argv=None, env=None):
    p = argparse.ArgumentParser(prog="bromigos doctor", description="Check this computer: each problem in plain words, with its fix.")
    p.add_argument("--fix", action="store_true", help="run the fixes that are safe, then look again and say what helped")
    p.add_argument("--only", action="append", choices=sorted(NAMES), help="one check (again for more)")
    p.add_argument("--json", action="store_true", help="the findings as one JSON document")
    a = p.parse_args(argv)
    env = env or A.Env()
    doc = run(env, set(a.only or ()))
    if a.fix:
        doc = fix(env, doc)
    text = json.dumps(public(doc), indent=1, ensure_ascii=False) if a.json else plain(doc, env.now_ms())
    print(text.encode("utf-8", "replace").decode())         # half a character in somebody's name stops nothing
    return 1 if doc["summary"]["fail"] or doc["summary"]["warn"] else 0


if __name__ == "__main__":
    sys.exit(main())

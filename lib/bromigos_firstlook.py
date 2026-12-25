"""The first look at this computer (the desktop's welcome tour, its last page and
`bromigos welcome --health`): four health cards and the people who use it.

    look = read()        {"cards": [card, card, card, card], "people": [person, ...]}

A card is {"id", "title", "state", "word", "line", "command"}, always in the order System,
Storage, Apps, Virtual machines:

  state     ok          Fine          nothing needs you
            attention   Look at this  something to keep an eye on
            problem     Needs you     something is wrong now
            none        Not here      this computer doesn't have it (no apps, no virtualisation)
            unknown     Can't tell    a reading failed: never shown as Fine
  line      one sentence, why
  command   the command that shows the same in full, for a terminal

Where each card reads, all read-only:

  System            /proc/meminfo, /proc/loadavg, /proc/uptime and `systemctl --failed`
  Storage           the free space of / and /home (statvfs), and each drive's verdict from the
                    history the system checks keep (bromigos_drives.report, the same document
                    `bromigos storage health --json` prints)
  Apps              `bromigos lab apps --json`: the tile array docs/lab.md describes
                    ("The tile JSON"); its `state` is ok, starting, updating, degraded, down or unknown
  Virtual machines  /dev/kvm and the processor's vmx/svm flag; libvirt's machines from
                    `virsh -c qemu:///system list --all --name` and `... --state-running --name`
                    (one name a line), and `--state-other` for crashed or stuck ones (not running, paused or shut off)

A person is {"user", "name", "role", "words", "you"}: this computer's own accounts from
/etc/passwd (uid 1000 to 59999 with a login shell) and the server's `lab` account; `role` is
admin (in the wheel group: may use sudo), lab (the account the lab's machines sign in with)
or person. Nothing about them leaves this computer.

Every file is read under `root` and every command goes through `run`, so the tests stand in
for both (desktop/tests/test_welcome_health.py).
"""
import json
import os
import pwd
import subprocess

ORDER = ("system", "storage", "apps", "vms")
TITLES = {"system": "System", "storage": "Storage", "apps": "Apps", "vms": "Virtual machines"}
WORDS = {"ok": "Fine", "attention": "Look at this", "problem": "Needs you", "none": "Not here", "unknown": "Can't tell"}
COMMANDS = {"system": "systemctl --failed", "storage": "bromigos storage health", "apps": "bromigos lab apps",
            "vms": "virsh -c qemu:///system list --all"}

# The lines between Fine, Look at this and Needs you. Each with why:
MEM_LOW = 0.10        # under a tenth of memory available: the next big app starts swapping
MEM_CRITICAL = 0.03   # under 3%: the kernel is about to stop programs to free memory
LOAD_BUSY = 2.0       # a load over twice the processors for a minute: things wait their turn
DISK_FULL = 0.85      # 85% used: updates and snapshots need room, and btrfs slows when nearly full
DISK_CRITICAL = 0.95  # 95%: an update or a download can fail now
DRIVE_PROBLEM = ("replace", "worse")       # bromigos_drives' alarms that need a person now
DRIVE_WATCH = ("checking", "watch")
APP_PROBLEM = ("down",)
APP_WATCH = ("degraded", "unknown")
SHELLS_OFF = ("nologin", "false")
LAB_USER = "lab"      # the account a Lab node's machines sign in with (docs/iso.md, the Access step)


def run(argv, timeout=20):
    """(returncode, stdout); 127 when the command isn't here or didn't answer in time."""
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""


def card(cid, state, line):
    return {"id": cid, "title": TITLES[cid], "state": state, "word": WORDS[state], "line": line,
            "command": COMMANDS[cid]}


def size(n):
    """Bytes in plain words: 1.2 TB, 512 GB, 3.4 GB, 800 MB."""
    for unit, scale in (("TB", 10 ** 12), ("GB", 10 ** 9), ("MB", 10 ** 6)):
        if n >= scale:
            v = n / scale
            return f"{v:.1f} {unit}" if v < 10 else f"{v:.0f} {unit}"
    return f"{n} bytes"


def plural(n, one, many=None):
    return f"{n} {one if n == 1 else (many or one + 's')}"


def names(items, most=2):
    items = list(items)
    shown = ", ".join(items[:most])
    return shown + (f" and {len(items) - most} more" if len(items) > most else "")


class Machine:
    """Where the readings come from: files under `root`, commands through `run`, statvfs
    through `usage` and the drive history through `drives`."""

    def __init__(self, root="/", run=run, usage=None, drives=None, user=None):
        self.root = root
        self.run = run
        self.usage = usage or self._usage
        self.drives = drives or self._drives
        self.user = user if user is not None else _me()

    def path(self, p):
        return os.path.join(self.root, p.lstrip("/"))

    def text(self, p):
        try:
            with open(self.path(p), errors="replace") as f:
                return f.read()
        except OSError:
            return None

    def exists(self, p):
        return os.path.exists(self.path(p))

    def _usage(self, p):
        """(total, free, device) of the file system at p, or None."""
        try:
            st = os.statvfs(self.path(p))
            return st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize, os.stat(self.path(p)).st_dev
        except OSError:
            return None

    def _drives(self):
        """bromigos_drives.report(): every drive the system checks know, worst first; None
        when that code isn't installed."""
        try:
            import bromigos_alerts as alerts
            import bromigos_drives as drives
        except ImportError:
            return None
        try:
            return drives.report(alerts.Env())
        except Exception:                     # noqa: BLE001 - a history it can't read: can't tell
            return None


def _me():
    try:
        return pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        return ""


# ------------------------------------------------------------------ the four cards

def system(m):
    mem = {}
    for row in (m.text("/proc/meminfo") or "").splitlines():
        k, _, v = row.partition(":")
        parts = v.split()
        if parts and parts[0].isdigit():
            mem[k.strip()] = int(parts[0]) * 1024
    total, avail = mem.get("MemTotal"), mem.get("MemAvailable")
    if not total or avail is None:
        return card("system", "unknown", "Couldn't read this computer's memory.")
    rc, out = m.run(["systemctl", "--failed", "--no-legend", "--plain"])
    failed = [row.split()[0] for row in out.splitlines() if row.split()] if rc == 0 else None
    try:
        load1 = float((m.text("/proc/loadavg") or "").split()[0])
    except (IndexError, ValueError):
        load1 = None
    cpus = os.cpu_count() or 1
    used = f"{size(total - avail)} of {size(total)} memory in use"
    if failed:
        return card("system", "problem", f"{plural(len(failed), 'service')} stopped with an error: {names(failed)}.")
    if avail / total < MEM_CRITICAL:
        return card("system", "problem", f"Memory is almost full: {size(avail)} free of {size(total)}.")
    if avail / total < MEM_LOW:
        return card("system", "attention", f"Memory is getting full: {size(avail)} free of {size(total)}.")
    if load1 is not None and load1 > LOAD_BUSY * cpus:
        return card("system", "attention", f"Very busy: more work than its {plural(cpus, 'processor')} keep up with; {used}.")
    if failed is None:
        return card("system", "unknown", f"Couldn't ask the service manager; {used}.")
    up = ""
    try:
        secs = float((m.text("/proc/uptime") or "").split()[0])
        days, hours = int(secs // 86400), int(secs % 86400 // 3600)
        up = f", up {plural(days, 'day')}" if days else f", up {plural(hours, 'hour')}" if hours else ""
    except (IndexError, ValueError):
        pass
    return card("system", "ok", f"Every service is running; {used}{up}.")


def storage(m):
    seen, spaces = set(), []
    for mount in ("/", "/home"):
        u = m.usage(mount)
        if u and u[0] > 0 and u[2] not in seen:
            seen.add(u[2])
            spaces.append((mount, u[0], u[1]))
    doc = m.drives()
    drives = [d for d in (doc or {}).get("drives", []) if isinstance(d, dict) and d.get("present")]
    if not spaces:
        return card("storage", "unknown", "Couldn't read how much room is left.")
    full = max(spaces, key=lambda s: 1 - s[2] / s[1])
    mount, total, free = full
    where = "" if len(spaces) == 1 else (" on the system disk" if mount == "/" else " in your home folder")
    room = f"{size(free)} free of {size(total)}{where}"
    bad = [d for d in drives if d.get("verdict") in DRIVE_PROBLEM]
    watch = [d for d in drives if d.get("verdict") in DRIVE_WATCH]
    if bad:
        d = bad[0]
        return card("storage", "problem", f"{d.get('model') or 'A drive'}: {d.get('words') or d['verdict']}. {room}.")
    if 1 - free / total >= DISK_CRITICAL:
        return card("storage", "problem", f"Almost full: {room}.")
    if watch:
        d = watch[0]
        return card("storage", "attention", f"{d.get('model') or 'A drive'}: {d.get('words') or d['verdict']}. {room}.")
    if 1 - free / total >= DISK_FULL:
        return card("storage", "attention", f"Getting full: {room}.")
    healthy = [d for d in drives if d.get("verdict") == "healthy"]
    said = f"; {plural(len(healthy), 'drive')} healthy" if healthy and len(healthy) == len(drives) else ""
    return card("storage", "ok", f"{room[0].upper()}{room[1:]}{said}.")


def apps(m):
    rc, out = m.run(["bromigos", "lab", "apps", "--json"])
    if rc == 127:
        return card("apps", "none", "No server apps on this computer.")
    try:
        tiles = json.loads(out) if rc == 0 else None
    except ValueError:
        tiles = None
    if not isinstance(tiles, list):
        return card("apps", "unknown", "Couldn't read the apps.")
    on = [t for t in tiles if isinstance(t, dict) and t.get("installed")]
    if not on:
        return card("apps", "none", "No server apps yet: add one with bromigos lab apps add.")
    label = lambda t: str(t.get("app") or t.get("job") or t.get("id") or "An app")  # noqa: E731
    down = [label(t) for t in on if t.get("state") in APP_PROBLEM]
    shaky = [label(t) for t in on if t.get("state") in APP_WATCH]
    if down:
        return card("apps", "problem", f"{names(down)} {'is' if len(down) == 1 else 'are'} down; {len(on) - len(down)} of {len(on)} running.")
    if shaky:
        return card("apps", "attention", f"{names(shaky)} {'is' if len(shaky) == 1 else 'are'} running but not answering.")
    return card("apps", "ok", f"{plural(len(on), 'app')} running: {names([label(t) for t in on], 3)}.")


def _virsh(m, *flags):
    """The names virsh lists; 127 when virsh isn't installed, None when it didn't answer (exit 1:
    libvirtd isn't running or refused)."""
    rc, out = m.run(["virsh", "-c", "qemu:///system", "list", *flags, "--name"])
    if rc == 127:
        return 127
    return [n.strip() for n in out.splitlines() if n.strip()] if rc == 0 else None


def vms(m):
    flags = set()
    for row in (m.text("/proc/cpuinfo") or "").splitlines():
        if row.startswith("flags"):
            flags.update(row.partition(":")[2].split())
    kvm = m.exists("/dev/kvm")
    if not kvm:
        if "hypervisor" in flags:
            return card("vms", "none", "This computer is itself a virtual machine; it doesn't run others.")
        if flags & {"vmx", "svm"}:
            return card("vms", "attention", "Virtualisation is off: turn on VT-x or AMD-V in the firmware settings.")
        return card("vms", "none", "This processor can't run virtual machines at full speed.")
    every = _virsh(m, "--all")
    if every == 127:
        return card("vms", "none", "Ready for virtual machines; none are set up (libvirt isn't installed).")
    if every is None:
        return card("vms", "unknown", "Couldn't ask libvirt: is its service running?")
    running = _virsh(m, "--state-running")
    other = _virsh(m, "--state-other")
    running = running if isinstance(running, list) else []
    other = other if isinstance(other, list) else []
    if other:
        return card("vms", "problem", f"{names(other)} crashed or got stuck.")
    if not every:
        return card("vms", "ok", "Ready for virtual machines; none are set up yet.")
    return card("vms", "ok", f"{len(running)} of {plural(len(every), 'virtual machine')} running.")


# ------------------------------------------------------------------ the people

def people(m):
    wheel = set()
    for row in (m.text("/etc/group") or "").splitlines():
        f = row.split(":")
        if len(f) >= 4 and f[0] == "wheel":
            wheel = {u for u in f[3].split(",") if u}
    out = []
    for row in (m.text("/etc/passwd") or "").splitlines():
        f = row.split(":")
        if len(f) < 7 or not f[2].isdigit():
            continue
        user, uid, gecos, shell = f[0], int(f[2]), f[4], f[6]
        if user == LAB_USER:
            role, words = "lab", "Your lab's machines sign in with it"
        elif 1000 <= uid < 60000 and os.path.basename(shell) not in SHELLS_OFF:
            role, words = ("admin", "Administrator: can change anything") if user in wheel else \
                ("person", "Can sign in and use this computer")
        else:
            continue
        name = gecos.split(",")[0].strip() or user
        out.append({"user": user, "name": name, "role": role, "words": words, "you": user == m.user})
    out.sort(key=lambda p: (not p["you"], p["role"] == "lab", p["name"].lower()))
    return out


def read(m=None):
    m = m or Machine()
    cards = []
    for cid, fn in (("system", system), ("storage", storage), ("apps", apps), ("vms", vms)):
        try:
            cards.append(fn(m))
        except Exception:                     # noqa: BLE001 - one reading failing never hides the others
            cards.append(card(cid, "unknown", "Couldn't read this."))
    return {"cards": cards, "people": people(m)}

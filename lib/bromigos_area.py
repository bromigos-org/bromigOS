"""bromigos_area: the area a builder runs in on this computer (docs/builders.md, "A builder's own area").

On 21 December 2026 a test run on this kind of computer sent `kill -9` to process group 1, which is every process
its user has, and the login ended; an hour later a "stop everything in my cgroup" ended the terminal it ran in, and
a script that filled 21 GB took the desktop with it. A builder runs whatever a repository's tests are, so none of
that may reach the person's login. Each builder, and everything it starts, gets:

  processes   a process namespace of its own (bubblewrap): `kill -1`, group 1 or any number reaches the builder's own
              processes and no other. When it ends, everything it started ends with it.
  no way out  of /run only what a build needs is there: name resolution and Docker's socket. The user's runtime folder
              (systemd's user manager, the session bus, the compositor's and the terminal's sockets, the SSH agent),
              the system bus and systemd's own sockets are not. Of /dev, no keyboard, no screen and nobody's terminal.
              /sys, with the cgroup files, can't be written. No sudo. Missing by path, since a program finds them
              without their variables.
  limits      a systemd user scope with a limit on memory, swap and processes, in one slice for all builders with a limit
              of its own. Every number is a share of this computer (`limits`). Past its memory the kernel ends the largest
              process in the scope ("Killed"), not the builder and nothing outside.
  its /tmp    a folder of its own on disk, as /tmp, /var/tmp and TMPDIR, removed when the builder ends.

It keeps accidents away from the person's session. It isn't a jail for hostile code: the builder still has the
person's files and network, and a container it starts through Docker runs outside the area. A computer where the area
can't be made starts no builder.

    area = Area(environ)
    area.check()                        raises NoArea, with why, unless a builder can have its area here
    area.command(name, argv, ...)       the command that runs argv in an area of its own
    area.tidy(name)                     remove what the ended builder left in its /tmp

Standard library only.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess

SLICE = "bromigosbuilders.slice"        # no dash: a dash would nest it, and its CPU weight wouldn't count beside the desktop's
GIB = 1 << 30
# Shares of this computer, in percent (set 23 December 2026 with the area itself). One builder: enough for a build or
# a test suite, on a 32 GB computer 6 GB. All builders: under half, so the desktop keeps the larger part.
ONE_MEMORY, ALL_MEMORY = 20, 45
ONE_SWAP, ALL_SWAP = 3, 6
ONE_TASKS, ALL_TASKS = 2, 5             # of the processes and threads this kernel allows
LEAST_MEMORY = 2 * GIB                  # what one builder needs to work at all, whatever its share is
LEAST_TASKS = 1000
CPU_WEIGHT = 20                         # beside the desktop's 100: a builder gets what is left when the person works
# The one name on the session bus a builder keeps: the login keyring, where ghost may keep its own keys.
KEYRING = "org.freedesktop.secrets"
# What a builder sees of /run and /dev beside a program's basic devices. Everything else there is left out.
RUN = ("/run/systemd/resolve", "/run/docker.sock", "/run/nscd")
DEVICES = ("/dev/kvm", "/dev/dri", "/dev/fuse", "/dev/net/tun")
OWN_FOLDERS = ("proc", "dev", "run", "tmp", "lost+found")      # not the computer's: the area's own, or none
HIDDEN = ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "SSH_AUTH_SOCK", "SSH_AGENT_PID", "GPG_AGENT_INFO", "HYPRLAND_INSTANCE_SIGNATURE",
          "SWAYSOCK", "I3SOCK", "NOTIFY_SOCKET", "INVOCATION_ID", "JOURNAL_STREAM", "DBUS_SYSTEM_BUS_ADDRESS", "DBUS_SESSION_BUS_ADDRESS",
          "TMUX", "HERDR_ENV", "HERDR_SOCKET_PATH")

# The bus with the keyring alone runs beside the area and goes with it; the area's exit status lands in a file of its own.
SCRIPT = """out="$1"; bus="$2"; shift 2
if [ -n "$bus" ]; then
  xdg-dbus-proxy "$DBUS_SESSION_BUS_ADDRESS" "$bus" --filter --talk=%s & proxy=$!
  n=0; while [ ! -S "$bus" ] && [ $n -lt 100 ]; do sleep 0.05; n=$((n + 1)); done
fi
"$@"; code=$?
[ -z "$bus" ] || kill "$proxy" 2>/dev/null
(umask 077; echo $code > "$out")         # the host reads no file the group may write, whatever the person's umask
""" % KEYRING


class NoArea(Exception):
    """Why a builder can't have an area of its own on this computer, in words."""


def _number(path):
    try:
        with open(path, encoding="utf-8") as f:
            return int(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def memory_total():
    """This computer's memory in bytes, or None."""
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            return next(int(row.split()[1]) * 1024 for row in f if row.startswith("MemTotal:"))
    except (OSError, ValueError, StopIteration):
        return None


def tasks_total():
    """How many processes and threads this kernel allows, or None."""
    found = [n for n in (_number("/proc/sys/kernel/threads-max"), _number("/proc/sys/kernel/pid_max")) if n]
    return min(found) if found else None


def limits(memory=None, tasks=None):
    """{"one": {...}, "all": {...}}: systemd's properties for one builder's scope and for the slice they share, from
    this computer's size. Raises NoArea when that isn't known or is too small for one builder."""
    memory = memory_total() if memory is None else memory
    tasks = tasks_total() if tasks is None else tasks
    if not memory or not tasks:
        raise NoArea("this computer's memory or its process limit can't be read, so a builder can't be given a share of it")
    everyone = memory * ALL_MEMORY // 100
    if everyone < LEAST_MEMORY:
        raise NoArea(f"a builder needs {LEAST_MEMORY // GIB} GB and builders may use {ALL_MEMORY}% of this computer's memory, "
                     f"which is {everyone / GIB:.1f} GB")
    one = max(LEAST_MEMORY, memory * ONE_MEMORY // 100)
    return {"one": {"MemoryMax": one, "MemorySwapMax": memory * ONE_SWAP // 100,
                    "TasksMax": max(LEAST_TASKS, tasks * ONE_TASKS // 100), "OOMPolicy": "continue"},
            "all": {"MemoryMax": everyone, "MemorySwapMax": memory * ALL_SWAP // 100,
                    "TasksMax": max(2 * LEAST_TASKS, tasks * ALL_TASKS // 100), "CPUWeight": CPU_WEIGHT}}


def _under(path, folder):
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def _private(path):
    """A folder only this user can open, made when missing."""
    os.makedirs(path, mode=0o700, exist_ok=True)
    st = os.lstat(path)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        raise NoArea(f"{path} isn't a folder of this user's")
    os.chmod(path, 0o700)
    return path


class Area:
    """The areas of this computer's builders. `root`: the folder on disk that holds their /tmp."""

    def __init__(self, root, environ=os.environ, run=subprocess.run):
        self.root = root
        self.environ = environ
        self.run_ = run

    # -- where things are

    def runtime(self):
        return self.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"

    def tmp(self, name):
        """Its /tmp, on disk."""
        return os.path.join(self.root, "tmp", name)

    def run_dir(self, name):
        """Its sockets, which the host reaches from outside: <runtime>/bromigos-builders/<name>/."""
        return os.path.join(self.runtime(), "bromigos-builders", name)

    def ghost_dir(self, name):
        """What the builder sees as its $XDG_RUNTIME_DIR/ghost-shift."""
        return os.path.join(self.run_dir(name), "ghost")

    # -- can it be made here

    def check(self):
        """Raise NoArea unless a builder can have an area of its own on this computer: said, never worked around."""
        path = self.environ.get("PATH")
        for program, package in (("bwrap", "bubblewrap"), ("systemd-run", "systemd"), ("systemctl", "systemd")):
            if shutil.which(program, path=path) is None:
                raise NoArea(f"it needs {program} (the package {package})")
        if not os.path.exists(os.path.join(self.runtime(), "systemd", "private")):
            raise NoArea("there is no systemd user manager here to hold its memory limit")
        limits()
        got = self.run_([*self.walls(keep=()), "--", "true"], capture_output=True, text=True, timeout=30, env=dict(self.environ))
        if got.returncode != 0:
            said = " ".join((got.stderr or "").split())[:200] or f"exit status {got.returncode}"
            raise NoArea(f"bubblewrap can't make it: {said}")

    def share(self):
        """The slice every builder is in gets its limits (systemd keeps them until the computer restarts)."""
        got = self.run_(["systemctl", "--user", "set-property", "--runtime", SLICE, *[f"{k}={v}" for k, v in limits()["all"].items()]],
                        capture_output=True, text=True, timeout=30, env=dict(self.environ))
        if got.returncode != 0:
            raise NoArea(f"systemd didn't take the builders' shared limit: {' '.join((got.stderr or '').split())[:200]}")

    @staticmethod
    def held(cgroup, root="/sys/fs/cgroup"):
        """Raise NoArea unless this scope (a cgroup's path) and the slice above it do hold a memory and a process limit."""
        for where in (cgroup, os.path.dirname(cgroup)):
            for name in ("memory.max", "pids.max"):
                if _number(os.path.join(root, where.lstrip("/"), name)) is None:        # missing, or "max"
                    raise NoArea(f"its limit isn't in force ({name} of {os.path.basename(where)})")

    # -- the area

    def walls(self, name=None, keep=(), binds=(), bus=False):
        """bubblewrap's command up to `--`. `keep`: paths the builder needs even when they are under /tmp or /run, which are its
        own; `binds`: (outside, inside) folders of its own; `bus`: the keyring's bus is there."""
        # A root folder of its own that holds the computer's folders: in a user namespace everything of root's looks like
        # another user's, and programs that check who can change the way to a file refuse such a "/".
        out = ["bwrap", "--die-with-parent", "--new-session", "--unshare-pid", "--unshare-ipc", "--perms", "0755", "--tmpfs", "/"]
        for entry in sorted(os.listdir("/")):
            path = "/" + entry
            if os.path.islink(path):
                out += ["--symlink", os.readlink(path), path]
            elif entry not in OWN_FOLDERS:
                out += ["--ro-bind-try" if entry == "sys" else "--bind-try", path, path]
        out += ["--proc", "/proc", "--dev", "/dev"]
        for path in DEVICES + RUN:
            if os.path.exists(path):
                out += ["--dev-bind-try", path, path]
        if name:
            out += ["--bind", self.tmp(name), "/tmp", "--bind", self.tmp(name), "/var/tmp"]
        else:
            out += ["--tmpfs", "/tmp"]
        back = sorted({os.path.realpath(p) for p in keep if p and os.path.exists(p)}, key=len)
        gone = [os.path.realpath(p) for p in ("/tmp", "/var/tmp", "/run")]
        for i, p in enumerate(back):
            if any(_under(p, g) for g in gone) and not any(_under(p, q) for q in back[:i]) and p not in gone:
                out += ["--bind", p, p]
        for path in sorted({f"/run/user/{os.getuid()}", os.path.realpath(self.runtime())}, key=len):
            out += ["--perms", "0700", "--tmpfs", path]
        if name:
            runtime = os.path.realpath(self.runtime())
            out += ["--bind", self.ghost_dir(name), os.path.join(runtime, "ghost-shift")]
            for outside, inside in binds:
                out += ["--bind", outside, inside]
            for key in HIDDEN:
                out += ["--unsetenv", key]
            out += ["--setenv", "TMPDIR", "/tmp", "--setenv", "XDG_RUNTIME_DIR", runtime]
            if bus:
                at = os.path.join(runtime, "bus")
                out += ["--bind-try", os.path.join(self.run_dir(name), "bus"), at, "--setenv", "DBUS_SESSION_BUS_ADDRESS", f"unix:path={at}"]
        return [*out, "--remount-ro", "/"]

    def has_bus(self):
        """Whether the login keyring can be handed in: a session bus, and the filter that lets nothing else through."""
        return bool(self.environ.get("DBUS_SESSION_BUS_ADDRESS")) and shutil.which("xdg-dbus-proxy", path=self.environ.get("PATH")) is not None

    def make(self, name, binds=()):
        """The folders of an area, before it starts."""
        for path in (os.path.join(self.root, "tmp"), self.tmp(name), os.path.dirname(self.run_dir(name)), self.run_dir(name),
                     self.ghost_dir(name), *[outside for outside, _inside in binds]):
            _private(path)
        for _outside, inside in binds:
            os.makedirs(inside, mode=0o700, exist_ok=True)
        for left in (os.path.join(self.run_dir(name), "bus"), os.path.join(self.ghost_dir(name), "control.sock")):
            try:
                os.unlink(left)             # a socket from this builder's last run
            except FileNotFoundError:
                pass

    def inside(self, name, argv, out, keep=(), binds=()):
        """The command that runs argv in the area (its folders made first) and writes its exit status to `out`."""
        self.make(name, binds)
        bus = self.has_bus()
        return ["sh", "-c", SCRIPT, "sh", out, os.path.join(self.run_dir(name), "bus") if bus else "",
                *self.walls(name, keep=keep, binds=binds, bus=bus), "--", *argv]

    @staticmethod
    def scoped(unit, command):
        """The command in a systemd user scope of its own, with one builder's limits, in the builders' slice."""
        # --expand-environment=no: the command is passed as it is, never with the host's ${...} filled in.
        return ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--expand-environment=no", f"--unit={unit}", f"--slice={SLICE}",
                *[x for k, v in limits()["one"].items() for x in ("-p", f"{k}={v}")], "--", *command]

    def tidy(self, name):
        """Remove an ended builder's /tmp and its sockets' folder. Read-only folders in it (a module cache) go too."""
        def opened(function, path, _error):
            try:
                os.chmod(os.path.dirname(path), 0o700)
                if not os.path.islink(path):
                    os.chmod(path, 0o700)
                function(path)
            except OSError:
                pass
        for path in (self.tmp(name), self.run_dir(name)):
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, onerror=opened)

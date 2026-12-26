"""The area a builder runs in (lib/bromigos_area.py; docs/builders.md): its limits, its walls, and on a real systemd user
manager that a login beside it lives. In a file of its own, which loads the builders' two modules and nothing else of
VECTOR's: CI runs the real ones in a job on a machine (tools/ci/forge_checks.py), and only when one of these files changes.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_area.py
"""
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "lib"))

import bromigos_area as A  # noqa: E402
import bromigos_builders as B  # noqa: E402

# 21 Dec 2026: a test of the builders reached a real os.killpg(1, SIGKILL) (kill -9 -1: every process the owner had), and another
# ran a real host whose "stop everything in my cgroup" stopped the owner's terminal. While this module runs, a real
# signal (os.kill, os.killpg, signal.pidfd_send_signal; signal 0 too) reaches only a process this test process started:
# a descendant of it. Anything else fails the test loudly and is never sent.
_REAL = {}


def _parent_of(pid):
    try:
        with open(f"/proc/{int(pid)}/stat", encoding="utf-8") as f:
            return int(f.read().rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return None


def _descendant(pid, me=None):
    me = me or os.getpid()
    for _ in range(64):
        pid = _parent_of(pid)
        if pid == me:
            return True
        if pid is None or pid <= 1:
            return False
    return False


def _pidfd_pid(fd):
    try:
        with open(f"/proc/self/fdinfo/{int(fd)}", encoding="utf-8") as f:
            return next((int(row.split()[1]) for row in f if row.startswith("Pid:")), None)
    except (OSError, ValueError):
        return None


def _guard(name, real, target=lambda pid: pid, descendant=_descendant):
    """`real`, sent only to a descendant of this test process; anything else raises AssertionError, never sent."""
    def send(first, sig, *rest):
        pid = target(first)
        if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 1 or not descendant(pid):
            raise AssertionError(f"a test sent a real {name} (pid {pid!r}, signal {sig!r}) to a process it didn't start")
        return real(first, sig, *rest)
    return send


def setUpModule():
    _REAL.update(kill=os.kill, killpg=os.killpg, pidfd_send_signal=B.signal.pidfd_send_signal)
    os.kill = _guard("os.kill", _REAL["kill"])
    os.killpg = _guard("os.killpg", _REAL["killpg"], descendant=lambda pid: False)     # never: a group may hold anyone
    B.signal.pidfd_send_signal = _guard("pidfd_send_signal", _REAL["pidfd_send_signal"], target=_pidfd_pid)


def tearDownModule():
    os.kill, os.killpg, B.signal.pidfd_send_signal = _REAL["kill"], _REAL["killpg"], _REAL["pidfd_send_signal"]


def needs_user_manager(test):
    """A real systemd user manager, and only where asked for (CI's own job sets BROMIGOS_TEST_USER_MANAGER=1): never on a
    person's computer by accident, even one with a user manager."""
    asked = os.environ.get("BROMIGOS_TEST_USER_MANAGER") == "1"
    manager = os.path.exists(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/nowhere", "systemd", "private"))
    return unittest.skipUnless(asked and manager,
                               "needs BROMIGOS_TEST_USER_MANAGER=1 and a systemd user manager: runs in CI's own job")(test)


def needs_bubblewrap(test):
    """Real walls: where bubblewrap can make them (not in a container that forbids user namespaces). CI's own job has it."""
    try:
        works = subprocess.run(["bwrap", "--unshare-pid", "--ro-bind", "/", "/", "--proc", "/proc", "true"], capture_output=True).returncode == 0
    except OSError:
        works = False
    return unittest.skipUnless(works, "needs bubblewrap and user namespaces: runs in CI's own job")(test)


# Under a shell, as a test runs: killpg(1) is the C library's kill(-1), which reaches every process but the one that sends it.
KILLERS = {what: ["sh", "-c", '"$0" -c "$1"; echo not reached', sys.executable, f"import os, signal; {call}"]
           for what, call in (("group 1", "os.killpg(1, signal.SIGKILL)"), ("every process", "os.kill(-1, signal.SIGKILL)"),
                              ("its own group", "os.kill(0, signal.SIGKILL)"))}
EATER = "x = []\nwhile True: x.append(bytearray(b'x') * (16 << 20))"


class TheArea(unittest.TestCase):
    """lib/bromigos_area.py. 21 December 2026: a test's kill of group 1 ended a person's login, a script's 21 GB the desktop."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.realpath(tmp.name)
        self.work = os.path.join(self.root, "work")
        self.out = os.path.join(self.root, "exit")
        os.mkdir(self.work)
        os.mkdir(os.path.join(self.root, "run"), 0o700)
        self.environ = {**os.environ, "XDG_RUNTIME_DIR": os.path.join(self.root, "run"), "DISPLAY": ":0", "SSH_AUTH_SOCK": "/x"}
        self.environ.pop("DBUS_SESSION_BUS_ADDRESS", None)
        self.area = A.Area(os.path.join(self.root, "builders"), self.environ)

    def test_every_limit_is_a_share_of_this_computer(self):
        big, small = A.limits(64 * A.GIB, 500000), A.limits(8 * A.GIB, 60000)
        self.assertEqual([round(big[who]["MemoryMax"] / A.GIB, 1) for who in ("one", "all")], [12.8, 28.8])
        self.assertEqual([round(small[who]["MemoryMax"] / A.GIB, 1) for who in ("one", "all")], [2.0, 3.6], "one builder has at least 2 GB")
        self.assertEqual([big["one"]["TasksMax"], big["all"]["TasksMax"], small["one"]["TasksMax"]], [10000, 25000, 1200])
        for size in (4 * A.GIB, 0):
            with self.assertRaises(A.NoArea):
                A.limits(size, 60000)
        with unittest.mock.patch.object(A, "memory_total", return_value=16 * A.GIB):      # not the test machine's: it may be too small for a builder
            argv = A.Area.scoped("bromigos-builder-x.scope", ["sh", "-c", "echo ${HOME}"])
        self.assertEqual(argv[:6], ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--expand-environment=no"])
        self.assertEqual(argv[-3:], ["sh", "-c", "echo ${HOME}"], "as written")
        self.assertIn("--slice=bromigosbuilders.slice", argv)
        for name in ("MemoryMax", "MemorySwapMax", "TasksMax", "OOMPolicy=continue"):
            self.assertTrue([a for a in argv if a.startswith(name)], name)

    def test_where_it_cant_be_made_it_says_why(self):
        for environ, words in (({"PATH": "/nowhere"}, "bubblewrap"), ({"PATH": os.environ["PATH"], "XDG_RUNTIME_DIR": self.root}, "user manager")):
            if words == "user manager" and not all(A.shutil.which(p) for p in ("bwrap", "systemd-run", "systemctl")):
                continue
            with self.assertRaises(A.NoArea) as said:
                A.Area(self.root, environ).check()
            self.assertIn(words, str(said.exception))

    def test_a_limit_that_isnt_in_force_is_refused(self):
        scope = os.path.join(self.root, "all.slice", "one.scope")
        os.makedirs(scope)
        for where in (scope, os.path.dirname(scope)):
            for name in ("memory.max", "pids.max"):
                pathlib.Path(where, name).write_text("1000\n")
        A.Area.held("/all.slice/one.scope", self.root)
        for where, value in ((scope, "max\n"), (os.path.dirname(scope), "max\n")):
            pathlib.Path(where, "memory.max").write_text(value)
            with self.assertRaises(A.NoArea):
                A.Area.held("/all.slice/one.scope", self.root)
            pathlib.Path(where, "memory.max").write_text("1000\n")

    def test_tidy_removes_read_only_folders_and_follows_no_link(self):
        kept = pathlib.Path(self.root, "kept")
        kept.mkdir()
        (kept / "file").write_text("x")
        self.area.make("b1")
        cache = pathlib.Path(self.area.tmp("b1"), "cache", "deep")
        cache.mkdir(parents=True)
        (cache / "f").write_text("x")
        os.symlink(kept, cache / "link")
        cache.chmod(0o555)
        cache.parent.chmod(0o555)
        self.area.tidy("b1")
        self.assertFalse(os.path.exists(self.area.tmp("b1")) or os.path.exists(self.area.run_dir("b1")))
        self.assertTrue((kept / "file").exists())

    def inside(self, *argv, **kw):
        """argv in a real area (no scope): (its output, its exit status as the area wrote it)."""
        command = self.area.inside("b1", list(argv), self.out, keep=[self.work], **kw)
        got = subprocess.run(command, cwd=self.work, env=self.environ, capture_output=True, text=True, start_new_session=True, timeout=60,
                             umask=0o002)            # some systems' own default
        with open(self.out, encoding="utf-8") as f:
            return got.stdout + got.stderr, f.read().strip()

    @needs_bubblewrap
    def test_a_kill_of_everything_ends_the_builder_alone(self):
        outside = subprocess.Popen(["sleep", "60"])     # in this test's own process group
        try:
            for what, argv in KILLERS.items():
                said, status = self.inside(*argv)
                self.assertNotIn("not reached", said, what)
                self.assertEqual(status, "137", what)
                self.assertEqual(stat.S_IMODE(os.stat(self.out).st_mode), 0o600, "the host reads no file the group may write")
                self.assertIsNone(outside.poll(), f"a kill of {what} reached a process outside")
        finally:
            outside.kill()
            outside.wait()

    @needs_bubblewrap
    def test_what_it_sees_and_what_it_doesnt(self):
        ghost = os.path.join(self.root, "state", "ghost-shift")
        look = """import json, os, subprocess
runtime = os.environ["XDG_RUNTIME_DIR"]
subprocess.Popen(["sleep", "300"], start_new_session=True)
open("/tmp/mine", "w").close(); open("/var/tmp/too", "w").close(); open("made", "w").close(); open(%r + "/state", "w").close()
def writes(path):
    try:
        open(path, "a").close(); return True
    except OSError:
        return False
print(json.dumps({"runtime": os.listdir(runtime), "usual": os.path.isdir("/run/user/%%d" %% os.getuid()) and os.listdir("/run/user/%%d" %% os.getuid()),
  "run": sorted(os.listdir("/run")), "systemd": os.path.exists("/run/systemd/private"), "bus": os.path.exists("/run/dbus"), "root": os.stat("/").st_uid,
  "cgroup": writes("/sys/fs/cgroup/cgroup.procs"), "pids": len([p for p in os.listdir("/proc") if p.isdigit()]), "tmp": sorted(os.listdir("/tmp")),
  "input": os.path.exists("/dev/input"), "env": {k: os.environ.get(k) for k in ("DISPLAY", "SSH_AUTH_SOCK", "DBUS_SESSION_BUS_ADDRESS", "TMPDIR")}}))""" % ghost
        said, status = self.inside(sys.executable, "-c", look, binds=[(os.path.join(self.root, "own-ghost"), ghost)])
        self.assertEqual(status, "0", said)
        got = json.loads(said)
        self.assertEqual(got["runtime"], ["ghost-shift"], "of the runtime folder, its own ghost's alone")
        self.assertIn(got["usual"], ([], ["ghost-shift"]), "the login's own folder is empty")
        self.assertLessEqual(set(got["run"]), {"user", "systemd", "docker.sock", "nscd"})
        self.assertEqual((got["systemd"], got["bus"], got["cgroup"], got["input"]), (False, False, False, False))
        self.assertEqual(got["root"], os.getuid())
        self.assertLess(got["pids"], 6, "its own processes alone")
        self.assertLessEqual({"mine", "too"}, set(got["tmp"]))
        self.assertEqual(got["env"], {"DISPLAY": None, "SSH_AUTH_SOCK": None, "DBUS_SESSION_BUS_ADDRESS": None, "TMPDIR": "/tmp"})
        self.assertFalse(os.path.exists("/tmp/mine"))
        self.assertTrue(os.path.exists(os.path.join(self.area.tmp("b1"), "mine")), "on disk, in the builders' folder")
        self.assertTrue(os.path.exists(os.path.join(self.work, "made")), "its work stays, though it is under /tmp here")
        self.assertEqual((os.listdir(ghost), os.listdir(os.path.join(self.root, "own-ghost"))), ([], ["state"]), "a ghost state of its own")
        time.sleep(0.2)
        mine = [p for p in B._all_pids() if _descendant(p) and b"300" in pathlib.Path(f"/proc/{p}/cmdline").read_bytes()]
        self.assertEqual(mine, [], "what it left running in a session of its own ended with it")

    @needs_user_manager
    @needs_bubblewrap
    def test_on_a_real_user_manager_the_login_survives_and_the_builder_outlives_its_host(self):
        """A stand-in login (a user service) beside a stand-in host with the shipped unit's KillMode, which starts real
        builders in real areas: three that kill everything they can and one that eats memory. The login and the host
        live; the eater's own shell goes on past its memory limit; the host is stopped and that builder runs on, is
        found by the next host's runner, stopped by it, and leaves nothing. Every unit has a name no other run has."""
        environ = dict(os.environ)
        area = A.Area(os.path.join(self.root, "builders"), environ)
        area.check()
        mark = B.new_id("")
        login, unit = f"bromigos-test-login-{mark}.service", f"bromigos-test-host-{mark}.service"
        jobs = {B.new_id("bld_"): argv for argv in KILLERS.values()}
        eater = B.new_id("bld_")
        jobs[eater] = ["sh", "-c", f"{sys.executable} -c \"$1\"; echo \"$? ${{2}}\" > eaten; exec sleep 100", "sh", EATER, "keep ${HOME} as written"]
        host = pathlib.Path(self.root, "host.py")
        host.write_text("\n".join([
            "import os, sys, time",
            f"sys.path.insert(0, {str(pathlib.Path(B.__file__).parent)!r})",
            "import bromigos_area as A, bromigos_builders as B",
            "real = A.limits()",
            "real['one'].update(MemoryMax=256 << 20, MemorySwapMax=0)      # small, so the test is quick",
            "A.limits = lambda: real",
            f"area = A.Area({area.root!r})",
            f"reg = B.Registry({os.path.join(self.root, 'builders.json')!r})",
            f"runner = B.ShellRunner(area, {self.root!r}, {os.path.join(self.root, 'state')!r}, keep=[{self.root!r}])",
            f"for bid, argv in {jobs!r}.items():",
            f"    rec = {{'builder_id': bid, 'card': 'EXA-9', 'worktree': {self.work!r}, 'company': 'example-co', 'state': 'working'}}",
            "    rec.update(runner.launch(rec, argv, dict(os.environ)))",
            "    reg.put(rec)",
            "time.sleep(120)",
        ]))
        shipped = (REPO / "packaging" / "bromigos-core" / "bromigos-builders-host.service.d" / "10-keep-builders.conf").read_text()
        kill_mode = next(row.split("=", 1)[1].strip() for row in shipped.splitlines() if row.startswith("KillMode="))
        user = lambda *a: subprocess.run(a, capture_output=True, text=True)  # noqa: E731
        active = lambda name: user("systemctl", "--user", "is-active", "--quiet", name).returncode == 0  # noqa: E731
        try:
            self.assertEqual(user("systemd-run", "--user", "--quiet", f"--unit={login}", "sleep", "300").returncode, 0)
            started = user("systemd-run", "--user", "--quiet", f"--unit={unit}", "-p", f"KillMode={kill_mode}",
                           "-p", "UMask=0002", sys.executable, str(host))
            self.assertEqual(started.returncode, 0, started.stderr)
            registry, eaten = os.path.join(self.root, "builders.json"), pathlib.Path(self.work, "eaten")
            for _ in range(600):
                recs = B.Registry(registry).load() if os.path.exists(registry) else {}
                if len(recs) == len(jobs) and eaten.exists() and eaten.read_text():
                    break
                time.sleep(0.1)
            self.assertEqual(set(recs), set(jobs), user("journalctl", "--user", "-u", unit, "-n", "30").stdout)
            self.assertEqual(eaten.read_text(), "137 keep ${HOME} as written\n", "what ate the memory was ended, its builder went on")
            runner = B.ShellRunner(area, self.root)
            for bid in jobs:
                if bid != eater:
                    self.assertEqual(runner.poll(recs[bid])[0], "failed")
                    self.assertIn("137", runner.poll(recs[bid])[1])
            self.assertTrue(active(login), "the login lives")
            self.assertTrue(active(unit), "and the host")
            where = B._cgroup_of(recs[eater]["pid"])
            self.assertTrue(where.endswith(f"/{A.SLICE}/bromigos-builder-{eater}.scope"), where)
            A.Area.held(where)
            self.assertEqual(user("systemctl", "--user", "stop", unit).returncode, 0)
            self.assertFalse(active(unit))
            time.sleep(0.3)
            self.assertEqual(runner.poll(recs[eater]), ("working", "working"), "it outlives its host, and the next one finds it")
            os.kill, guarded = _REAL["kill"], os.kill       # the builder is systemd's child here, not this test's
            real, B.signal.pidfd_send_signal = B.signal.pidfd_send_signal, _REAL["pidfd_send_signal"]
            try:
                runner.stop(recs[eater])
            finally:
                os.kill, B.signal.pidfd_send_signal = guarded, real
            for _ in range(100):
                if not runner._alive(recs[eater]) and not os.path.exists("/sys/fs/cgroup" + where):
                    break
                time.sleep(0.05)
            self.assertFalse(runner._alive(recs[eater]))
            self.assertFalse(os.path.exists("/sys/fs/cgroup" + where), "nothing of it runs on")
            self.assertTrue(active(login))
        finally:
            user("systemctl", "--user", "stop", unit, login, *[f"bromigos-builder-{bid}.scope" for bid in jobs])


if __name__ == "__main__":
    unittest.main()

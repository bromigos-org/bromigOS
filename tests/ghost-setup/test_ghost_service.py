"""ghost.service (docs/ghosts.md, "A ghost from login"): the systemd user unit bromigos-ghost
ships, and the update's migration that turns it on once per user.

systemd's own tools judge the unit, offline, with no manager running:
- `systemd-analyze verify --user` parses it as the user manager would load it;
- `systemctl --global --root=<dir> enable` enables it into a stand-in root, which only works
  when its [Install] section really hooks it into login (default.target.wants).

The migration runs with bash and a stand-in `systemctl` on PATH. The stand-in hands what it
can to the real systemctl, against a throwaway home and with no bus it could reach: every call
when there is no user session (STANDIN_NO_BUS), and `enable` always (without `--now`: starting
needs a running manager). So it is systemd itself that links the unit for the next login, or
refuses one it can't find. With a session it answers `daemon-reload` as a running manager does.
Recorded from systemd 255 (`systemctl --version`), on 2026-12-26, with no user manager running
and a throwaway HOME:

    $ systemctl --user daemon-reload
    Failed to connect to bus: No such file or directory          (exit 1)
    $ systemctl --user daemon-reload extra
    Too many arguments.                                          (exit 1)
    $ systemctl --user enable ghost.service                      (unit in the search path)
    Created symlink ~/.config/systemd/user/default.target.wants/ghost.service -> ...  (exit 0)
    $ systemctl --user enable --now ghost.service                (the same, then)
    Failed to connect to bus: No such file or directory          (exit 1, the link made)
    $ systemctl --user enable ghost.service                      (unit not installed)
    Failed to enable unit, unit ghost.service does not exist.    (exit 1)

Nothing reaches a real user's systemd.

    python -m unittest discover -s tests/ghost-setup -p 'test_ghost_service.py'
"""
import configparser
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PKG = os.path.join(ROOT, "packaging", "bromigos-ghost")
UNIT = os.path.join(PKG, "ghost.service")
MIGRATION = os.path.join(ROOT, "migrations", "20261226120000-ghost-service.sh")

SYSTEMCTL = shutil.which("systemctl")            # the real one: systemd is in Arch's base
SYSTEMD_ANALYZE = shutil.which("systemd-analyze")
SYSTEMD_USER_UNITS = "/usr/lib/systemd/user"       # systemd's own user units (and an installed ghost's)


def setUpModule():
    # systemd's own tools are the judge here: without them nothing is checked, so say so
    missing = [n for n, p in (("systemctl", SYSTEMCTL), ("systemd-analyze", SYSTEMD_ANALYZE)) if not p]
    if missing:
        raise RuntimeError(f"these tests need systemd installed ({', '.join(missing)} not on PATH)")


# The stand-in: only `--user`, and only the verbs the migration uses. It refuses to run unless
# HOME is the test's own, and the real systemctl it calls never sees a bus (no
# DBUS_SESSION_BUS_ADDRESS, a runtime dir that doesn't exist) and finds units only where the
# test put them (SYSTEMD_UNIT_PATH: the user's config folder, as systemd orders it, then the
# test's unit folder), never in this machine's own folders, where a ghost.service may be
# installed.
STANDIN_SYSTEMCTL = """#!/bin/sh
printf '%s\\n' "$*" >> "$STANDIN_LOG"
[ "$1" = --user ] || { echo "stand-in: only systemctl --user is served" >&2; exit 1; }
case "$HOME" in "$STANDIN_TMP"/*) ;; *) echo "stand-in: HOME isn't the test's" >&2; exit 1 ;; esac
real() {
    env -u DBUS_SESSION_BUS_ADDRESS XDG_RUNTIME_DIR="$STANDIN_TMP/no-runtime-dir" \\
        SYSTEMD_UNIT_PATH="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user:$STANDIN_UNITS" \\
        "$REAL_SYSTEMCTL" "$@"
}
# no user session: the real systemctl answers every call itself
[ -n "${STANDIN_NO_BUS:-}" ] && { real "$@"; exit $?; }
shift
case "$1" in
    # a running user manager reloads and exits 0 (systemctl(1)); an argument after it is
    # refused first, as systemd 255 does: "Too many arguments."
    daemon-reload)
        [ $# -eq 1 ] || { echo "Too many arguments." >&2; exit 1; }
        exit 0 ;;
    # the real enable, which makes the same link with or without a manager; --now's start
    # needs a running manager, so it is left out
    enable)
        shift
        [ "$1" = --now ] && shift
        real --user enable "$@"; exit $? ;;
    *) echo "Unknown command verb '$1'." >&2; exit 1 ;;
esac
"""


def unit():
    # systemd unit files are ini-shaped; keys may repeat, so keep them all
    c = configparser.ConfigParser(strict=False, interpolation=None)
    c.optionxform = str
    with open(UNIT) as f:
        c.read_file(f)
    return c


class Unit(unittest.TestCase):
    def verify(self, text):
        """What systemd-analyze says of a unit with this text, as (exit code, lines said).

        verify also checks that ExecStart's program exists: the package's /usr/bin/ghost isn't
        installed here, so a stand-in program takes its place; the rest is the text given."""
        with tempfile.TemporaryDirectory(prefix="bromigos-ghost-verify-") as tmp:
            ghost = os.path.join(tmp, "ghost")
            with open(ghost, "w") as f:
                f.write("#!/bin/sh\nexit 0\n")
            os.chmod(ghost, 0o755)
            copy = os.path.join(tmp, "ghost.service")
            with open(copy, "w") as f:
                f.write(text.replace("ExecStart=/usr/bin/ghost ", f"ExecStart={ghost} "))
            os.mkdir(os.path.join(tmp, "run"), 0o700)
            r = subprocess.run([SYSTEMD_ANALYZE, "verify", "--user", copy], capture_output=True, text=True,
                               env={"PATH": "/usr/bin:/bin", "HOME": tmp, "XDG_RUNTIME_DIR": os.path.join(tmp, "run")})
        return r.returncode, [l for l in (r.stdout + r.stderr).splitlines() if l and "system bus" not in l]

    def test_systemd_loads_it_without_a_complaint(self):
        with open(UNIT) as f:
            text = f.read()
        self.assertIn("ExecStart=/usr/bin/ghost serve\n", text)
        self.assertEqual(self.verify(text), (0, []))

    def test_systemd_would_complain_of_a_wrong_setting(self):
        # the check above can fail: systemd names a restart rule or a folder it can't use
        with open(UNIT) as f:
            text = f.read()
        code, said = self.verify(text.replace("Restart=on-failure", "Restart=sometimes"))
        self.assertTrue(any("sometimes" in l and "ignoring" in l for l in said), said)
        code, said = self.verify(text.replace("WorkingDirectory=%h", "WorkingDirectory=%Q"))
        self.assertNotEqual(code, 0, said)

    def test_it_serves_the_home_folder_and_restarts_on_failure(self):
        c = unit()["Service"]
        self.assertEqual(c["WorkingDirectory"], "%h")   # systemd.unit(5): %h is the user's home
        self.assertEqual(c["Restart"], "on-failure")

    def test_enabling_it_hooks_it_into_login(self):
        with tempfile.TemporaryDirectory(prefix="bromigos-ghost-enable-") as root:
            units = os.path.join(root, "usr", "lib", "systemd", "user")
            os.makedirs(units)
            shutil.copy(UNIT, units)
            r = subprocess.run([SYSTEMCTL, "--global", f"--root={root}", "enable", "ghost.service"],
                               capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            wants = os.path.join(root, "etc", "systemd", "user", "default.target.wants", "ghost.service")
            self.assertEqual(os.readlink(wants), "/usr/lib/systemd/user/ghost.service")

    def test_the_package_installs_it_as_a_user_unit_with_its_checksum(self):
        with open(os.path.join(PKG, "PKGBUILD")) as f:
            pkgbuild = f.read()
        self.assertIn('install -Dm0644 -t "$pkgdir/usr/lib/systemd/user/" "$srcdir/ghost.service"', pkgbuild)
        sources, sums = pkgbuild_arrays(pkgbuild)
        self.assertEqual(len(sources), len(sums))
        with open(UNIT, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(sums[sources.index("ghost.service")], digest)

    def test_a_pkgbuild_that_fails_to_load_fails_here(self):
        # the arrays are read only from a PKGBUILD bash loads whole: an error stops it
        with self.assertRaises(subprocess.CalledProcessError) as e:
            pkgbuild_arrays("source=('a')\nsha256sums=('b')\nno-such-command-here\n")
        self.assertIn("no-such-command-here", e.exception.stderr)

    def test_moving_the_pin_keeps_the_unit_and_its_checksum(self):
        # the release schedule moves _commit, pkgver, pkgrel and the tarball's checksum
        # (tools/release/schedule.py, bump_pkgbuild); the unit's lines stay as they are
        sys.path.insert(0, os.path.join(ROOT, "tools", "release"))
        self.addCleanup(sys.path.remove, os.path.join(ROOT, "tools", "release"))
        import schedule
        with open(os.path.join(PKG, "PKGBUILD")) as f:
            moved = schedule.bump_pkgbuild(f.read(), "9.9.9", "c" * 40, "d" * 64, "2027-01-01")
        sources, sums = pkgbuild_arrays(moved)
        self.assertEqual(sums[0], "d" * 64)
        with open(UNIT, "rb") as f:
            self.assertEqual(sums[sources.index("ghost.service")], hashlib.sha256(f.read()).hexdigest())


def pkgbuild_arrays(text):
    """The PKGBUILD's source and sha256sums arrays, as bash (and so makepkg) reads them."""
    with tempfile.NamedTemporaryFile("w", suffix=".PKGBUILD", delete=False) as f:
        f.write(text)
    try:
        out = subprocess.run(
            ["bash", "-c", 'set -e; source "$1"; printf "%s\\n" "${source[@]}"; echo --; '
                           'printf "%s\\n" "${sha256sums[@]}"', "_", f.name],
            capture_output=True, text=True, check=True).stdout
    finally:
        os.remove(f.name)
    sources, sums = (part.split() for part in out.split("--\n"))
    return sources, sums


class Migration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="bromigos-ghost-service-test-")
        self.addCleanup(self.tmp.cleanup)
        bindir = os.path.join(self.tmp.name, "bin")
        os.mkdir(bindir)
        self.standin = os.path.join(bindir, "systemctl")
        with open(self.standin, "w") as f:
            f.write(STANDIN_SYSTEMCTL)
        os.chmod(self.standin, 0o755)
        self.log = os.path.join(self.tmp.name, "systemctl.log")
        home = os.path.join(self.tmp.name, "home")
        os.mkdir(home)
        self.units = os.path.join(self.tmp.name, "usr", "lib", "systemd", "user")
        os.makedirs(self.units)
        shutil.copy(UNIT, self.units)   # bromigos-ghost installed
        # systemd's own default.target, which the unit's [Install] names
        shutil.copy(os.path.join(SYSTEMD_USER_UNITS, "default.target"), self.units)
        # where the user manager looks at login for what default.target wants
        self.wants = os.path.join(home, ".config", "systemd", "user", "default.target.wants", "ghost.service")
        self.env = {
            "PATH": bindir + os.pathsep + "/usr/bin:/bin",
            "HOME": home,
            "XDG_CONFIG_HOME": os.path.join(home, ".config"),
            "XDG_STATE_HOME": os.path.join(home, ".local", "state"),
            "STANDIN_LOG": self.log,
            "STANDIN_TMP": self.tmp.name,
            "STANDIN_UNITS": self.units,
            "REAL_SYSTEMCTL": SYSTEMCTL,
            "BROMIGOS_GHOST_UNIT": os.path.join(self.units, "ghost.service"),   # as installed
        }

    def run_it(self, **env):
        r = subprocess.run(["bash", MIGRATION], env={**self.env, **env}, capture_output=True, text=True)
        calls = []
        if os.path.exists(self.log):
            with open(self.log) as f:
                calls = f.read().splitlines()
        return r, calls

    def test_the_update_enables_and_starts_it(self):
        r, calls = self.run_it()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls, ["--user daemon-reload", "--user enable --now ghost.service"])
        self.assertIn("enabled ghost.service", r.stdout)
        self.assertEqual(os.readlink(self.wants), os.path.join(self.units, "ghost.service"))

    def test_with_no_user_session_it_is_linked_for_the_first_login(self):
        # an install before anyone logged in: systemd refuses the reload, then links the unit
        # itself, with no manager; the user manager starts default.target's wants at login
        r, calls = self.run_it(STANDIN_NO_BUS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls, ["--user daemon-reload", "--user enable ghost.service"])
        self.assertIn("Failed to connect to", r.stdout)          # systemd's words, passed on
        self.assertIn("starts at your next login", r.stdout)
        self.assertEqual(os.readlink(self.wants), os.path.join(self.units, "ghost.service"))
        # and the real systemctl, asked the way the login's manager reads it, says enabled
        state = subprocess.run([self.standin, "--user", "is-enabled", "ghost.service"],
                               env={**self.env, "STANDIN_NO_BUS": "1"}, capture_output=True, text=True)
        self.assertEqual((state.returncode, state.stdout.strip()), (0, "enabled"), state.stderr)

    def test_a_unit_systemd_cant_find_is_refused_and_waits(self):
        # the migration's own check passes (the file it looks for is there), but systemd has no
        # such unit in its search path: systemd's refusal, not the stand-in's, sends it back
        os.remove(os.path.join(self.units, "ghost.service"))
        for no_bus in ("", "1"):
            with self.subTest(no_bus=bool(no_bus)):
                r, _ = self.run_it(BROMIGOS_GHOST_UNIT=UNIT, STANDIN_NO_BUS=no_bus)
                self.assertEqual(r.returncode, 75, r.stdout + r.stderr)
                self.assertIn("ghost.service does not exist", r.stdout)
                self.assertFalse(os.path.lexists(self.wants))

    def test_the_machines_own_units_are_out_of_reach(self):
        # a unit systemd itself installs on this machine is not found: so neither is a
        # ghost.service bromigos-ghost installed here
        self.assertTrue(os.path.exists(os.path.join(SYSTEMD_USER_UNITS, "systemd-exit.service")))
        for no_bus in ("", "1"):
            with self.subTest(no_bus=bool(no_bus)):
                r = subprocess.run([self.standin, "--user", "enable", "systemd-exit.service"],
                                   env={**self.env, "STANDIN_NO_BUS": no_bus}, capture_output=True, text=True)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("systemd-exit.service does not exist", r.stderr)

    def test_without_the_unit_it_waits_for_a_later_update(self):
        r, calls = self.run_it(BROMIGOS_GHOST_UNIT=os.path.join(self.tmp.name, "absent.service"))
        self.assertEqual(r.returncode, 75)   # migrate.rs: DEFERRED, not recorded
        self.assertEqual(calls, [])

    def test_the_stand_in_refuses_what_systemctl_refuses(self):
        def said(cmd, **env):
            r = subprocess.run(cmd, env={**self.env, **env}, capture_output=True, text=True)
            return r.returncode, r.stderr.strip()

        # an argument after daemon-reload: refused before any bus (recorded above)
        self.assertEqual(said([self.standin, "--user", "daemon-reload", "extra"]), (1, "Too many arguments."))
        # never a home that isn't the test's
        code, _ = said([self.standin, "--user", "daemon-reload"], HOME="/")
        self.assertEqual(code, 1)
        # with no session it is the real systemctl, with no bus it could reach, that answers
        nobus = {"STANDIN_NO_BUS": "1"}
        real = subprocess.run(
            ["env", "-u", "DBUS_SESSION_BUS_ADDRESS",
             "XDG_RUNTIME_DIR=" + os.path.join(self.tmp.name, "no-runtime-dir"), SYSTEMCTL, "--user", "daemon-reload"],
            env=self.env, capture_output=True, text=True)
        self.assertEqual(said([self.standin, "--user", "daemon-reload"], **nobus), (real.returncode, real.stderr.strip()))
        self.assertEqual(real.returncode, 1, real.stderr)
        self.assertIn("Failed to connect to", real.stderr)


if __name__ == "__main__":
    unittest.main()

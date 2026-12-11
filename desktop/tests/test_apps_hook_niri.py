"""The `apps` theme-set hook links niri's rendered colours to ~/.config/niri/bromigos.kdl,
for config.kdl to include: only where niri is installed and nothing is at that path yet.
A niri running in this session (its socket in NIRI_SOCKET) is asked to load its config
again, with `niri msg action load-config-file`; no niri is ever started."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fake_niri import ARGV, REQUEST, FakeNiriSocket  # noqa: E402

HOOK = HERE.parent / "hooks" / "theme-set.d" / "apps"
FAKE_NIRI = HERE / "fake_niri.py"
RENDERED = 'layout {\n    border {\n        active-color "#39ff14"\n    }\n}\n'


class AppsHookNiri(unittest.TestCase):
    """The hook in a throwaway home, with a PATH that has only what the hook runs."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.theme = self.tmp / "state" / "bromigos" / "theme" / "current"
        self.theme.mkdir(parents=True)
        (self.theme / "niri.kdl").write_text(RENDERED)
        self.cfg = self.tmp / "config"
        self.target = self.cfg / "niri" / "bromigos.kdl"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for tool in ("bash", "mkdir", "ln", "tr", "pgrep", "readlink"):
            (self.bin / tool).symlink_to(shutil.which(tool))
        self.ran = self.tmp / "niri-ran"
        self.env = {"HOME": str(self.tmp), "XDG_CONFIG_HOME": str(self.cfg),
                    "BROMIGOS_THEME_DIR": str(self.theme), "PATH": str(self.bin),
                    "FAKE_NIRI_RAN": str(self.ran)}
        self.niri = None

    def install_niri(self):
        # fake_niri.py: serves only `niri msg action load-config-file`, over NIRI_SOCKET, as
        # niri-ipc 25.11.0 defines it (cited there), refuses anything else, and writes down
        # every run's arguments, so a test sees what the hook asked of niri
        f = self.bin / "niri"
        f.write_text(f"#!/bin/sh\nexec '{sys.executable}' -I '{FAKE_NIRI}' \"$@\"\n")
        f.chmod(0o755)

    def runs(self):
        return self.ran.read_text().splitlines() if self.ran.exists() else []

    def a_running_niri(self):
        # niri's IPC socket, listening: a Unix socket whose path niri puts in NIRI_SOCKET
        path = self.tmp / "niri.sock"
        self.niri = FakeNiriSocket(str(path))
        self.addCleanup(self.niri.close)
        self.env["NIRI_SOCKET"] = str(path)

    def a_stale_socket(self):
        # a socket file left behind by a niri that is gone: there, but nobody listens
        path = self.tmp / "niri.sock"
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(str(path))
        self.addCleanup(s.close)
        self.env["NIRI_SOCKET"] = str(path)

    def niri_run(self, *args):
        return subprocess.run([str(self.bin / "niri"), *args], env=self.env,
                              capture_output=True, text=True)

    def hook(self):
        r = subprocess.run([str(HOOK), "mire"], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def test_links_the_rendered_colours(self):
        self.install_niri()
        self.hook()
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(os.readlink(self.target), str(self.theme / "niri.kdl"))
        self.assertEqual(self.target.read_text(), RENDERED)
        self.assertEqual(self.runs(), [], "the hook ran niri with no niri running")

    def test_a_second_switch_keeps_the_link(self):
        self.install_niri()
        self.hook()
        self.hook()
        self.assertEqual(os.readlink(self.target), str(self.theme / "niri.kdl"))

    def test_a_running_niri_loads_its_config_again(self):
        self.install_niri()
        self.a_running_niri()
        self.hook()
        self.assertEqual(self.runs(), ["msg action load-config-file"])
        self.assertEqual(self.niri.requests, [REQUEST])
        self.assertTrue(self.target.is_symlink())

    def test_a_socket_that_is_gone_runs_nothing(self):
        self.install_niri()
        self.env["NIRI_SOCKET"] = str(self.tmp / "gone.sock")
        self.hook()
        self.assertEqual(self.runs(), [])

    def test_a_failing_reload_does_not_fail_the_hook(self):
        self.install_niri()
        self.a_stale_socket()
        self.assertEqual(self.niri_run(*ARGV).returncode, 1, "the stale socket did not refuse")
        self.ran.unlink()
        r = self.hook()
        self.assertEqual(self.runs(), ["msg action load-config-file"])
        # the old colours stay on screen, so the refusal is shown: niri's status and words
        self.assertIn("niri did not load its config again (exit 1)", r.stderr)
        self.assertIn("error connecting to the niri socket", r.stderr)

    def test_a_reload_niri_takes_says_nothing(self):
        self.install_niri()
        self.a_running_niri()
        self.assertEqual(self.hook().stderr, "")

    def test_a_gradient_in_config_kdl_is_named(self):
        # niri draws a gradient instead of a colour (docs/theming.md), so the hook says
        # which line keeps the theme's colour off screen, and still links and reloads
        self.install_niri()
        self.a_running_niri()
        conf = self.cfg / "niri" / "config.kdl"
        conf.parent.mkdir(parents=True)
        conf.write_text('layout {\n    focus-ring {\n'
                        '        // active-gradient from="#000000" to="#ffffff"\n'
                        '        active-gradient from="#80c8ff" to="#bbddff" angle=45\n'
                        '    }\n    border {\n        inactive-color "#505050"\n'
                        '    }\n}\ninclude "bromigos.kdl"\n')
        r = self.hook()
        self.assertEqual(len(r.stderr.splitlines()), 1, r.stderr)  # not the commented one
        self.assertIn(f"{conf}:4 sets active-gradient", r.stderr)
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(self.niri.requests, [REQUEST])

    def test_a_config_kdl_of_colours_only_says_nothing(self):
        self.install_niri()
        conf = self.cfg / "niri" / "config.kdl"
        conf.parent.mkdir(parents=True)
        conf.write_text('layout {\n    border {\n        active-color "#ffc87f"\n'
                        '    }\n}\ninclude "bromigos.kdl"\n')
        self.assertEqual(self.hook().stderr, "")

    def test_a_file_of_the_users_own_stays(self):
        self.install_niri()
        self.target.parent.mkdir(parents=True)
        self.target.write_text("layout { gaps 4; }\n")
        self.hook()
        self.assertFalse(self.target.is_symlink())
        self.assertEqual(self.target.read_text(), "layout { gaps 4; }\n")

    def test_a_link_of_the_users_own_stays_even_broken(self):
        self.install_niri()
        self.target.parent.mkdir(parents=True)
        self.target.symlink_to(self.tmp / "elsewhere.kdl")
        self.hook()
        self.assertEqual(os.readlink(self.target), str(self.tmp / "elsewhere.kdl"))

    def test_nothing_without_niri(self):
        self.a_running_niri()
        self.hook()
        self.assertFalse(os.path.lexists(self.target))
        self.assertFalse((self.cfg / "niri").exists())

    def test_nothing_from_a_theme_without_niri_kdl(self):
        self.install_niri()
        self.a_running_niri()
        (self.theme / "niri.kdl").unlink()
        self.hook()
        self.assertFalse(os.path.lexists(self.target))
        self.assertEqual(self.runs(), [])


class FakeNiriRefuses(unittest.TestCase):
    """The stand-in refuses what niri-ipc 25.11.0 says niri refuses (fake_niri.py cites it)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def run_niri(self, args, env):
        return subprocess.run([sys.executable, "-I", str(FAKE_NIRI), *args],
                              env=env, capture_output=True, text=True)

    def test_another_action_is_a_usage_error(self):
        for args in (["msg", "action", "reload-config"], ["msg", "load-config-file"], []):
            self.assertEqual(self.run_niri(args, {}).returncode, 2, args)

    def test_no_socket_in_the_environment(self):
        r = self.run_niri(ARGV, {})
        self.assertEqual(r.returncode, 1)
        self.assertIn("NIRI_SOCKET is not set", r.stderr)

    def test_a_socket_nobody_listens_on(self):
        path = self.tmp / "niri.sock"
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(str(path))
        self.addCleanup(s.close)
        self.assertEqual(self.run_niri(ARGV, {"NIRI_SOCKET": str(path)}).returncode, 1)

    def test_the_socket_handles_only_that_request(self):
        path = str(self.tmp / "niri.sock")
        niri = FakeNiriSocket(path)
        self.addCleanup(niri.close)
        self.assertEqual(self.run_niri(ARGV, {"NIRI_SOCKET": path}).returncode, 0)
        c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        c.connect(path)
        c.sendall(b'{"Action":{"ReloadConfig":{}}}\n')
        reply = c.makefile("r").readline()
        c.close()
        self.assertIn('"Err"', reply)
        self.assertEqual(niri.requests, [REQUEST, {"Action": {"ReloadConfig": {}}}])


if __name__ == "__main__":
    unittest.main()

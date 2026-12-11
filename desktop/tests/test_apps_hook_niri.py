"""The `apps` theme-set hook links niri's rendered colours to ~/.config/niri/bromigos.kdl,
for config.kdl to include: only where niri is installed and nothing is at that path yet.
A niri running in this session (its socket in NIRI_SOCKET) is asked to load its config
again, with `niri msg action load-config-file`; no niri is ever started."""

import os
import shutil
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK = HERE.parent / "hooks" / "theme-set.d" / "apps"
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
                    "BROMIGOS_THEME_DIR": str(self.theme), "PATH": str(self.bin)}

    def install_niri(self):
        # A recorder, not a stand-in for niri: it writes down every run's arguments, so a
        # test sees exactly what the hook asked of niri and that nothing else ran.
        f = self.bin / "niri"
        f.write_text(f"#!/bin/sh\necho \"$@\" >> '{self.ran}'\nexit 0\n")
        f.chmod(0o755)

    def runs(self):
        return self.ran.read_text().splitlines() if self.ran.exists() else []

    def a_running_niri(self):
        # niri's IPC socket: a Unix socket whose path niri puts in NIRI_SOCKET
        path = self.tmp / "niri.sock"
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(str(path))
        self.addCleanup(s.close)
        self.env["NIRI_SOCKET"] = str(path)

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
        self.assertTrue(self.target.is_symlink())

    def test_a_socket_that_is_gone_runs_nothing(self):
        self.install_niri()
        self.env["NIRI_SOCKET"] = str(self.tmp / "gone.sock")
        self.hook()
        self.assertEqual(self.runs(), [])

    def test_a_failing_reload_does_not_fail_the_hook(self):
        self.install_niri()
        (self.bin / "niri").write_text(f"#!/bin/sh\necho \"$@\" >> '{self.ran}'\nexit 1\n")
        self.a_running_niri()
        self.hook()
        self.assertEqual(self.runs(), ["msg action load-config-file"])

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


if __name__ == "__main__":
    unittest.main()

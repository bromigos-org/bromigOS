"""Ghost in the graphical installer (bromigOS#1040), the real window in a headless weston of its own
(gui_ghost_probe.py): the desktop's Kind step shows "Install Ghost, the coding agent", on at
first; turning it off and on changes the answers, and choosing the Server card hides it. bromigOS
Server's Run step (server_gui.build_services) shows the Ghost tile for every role, off at first;
turning it on puts bromigos-ghost in the server's package plan, and off takes it out again.

Each control is found among the window's widgets by the words a person reads, and switched by its
own toggle, so a control that isn't built, is hidden, or doesn't reach the answers fails here.
The text installer has the same checks in test_ghost_option.py.

Skipped only where weston isn't installed; where BROMIGOS_REQUIRE_GUI=1 (the ISO check) a missing
weston, GTK 4 or libadwaita fails instead, as in test_gui_cascade.py.

  python -m unittest discover -s iso/test/installer -p test_gui_ghost.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LIB = ROOT / "iso/profile/airootfs/usr/local/lib/bromigos-iso"
sys.path.insert(0, str(LIB))

from bromigos_installer import server  # noqa: E402

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    GTK_MISSING = ""
except (ImportError, ValueError) as e:
    GTK_MISSING = str(e) or type(e).__name__


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


@unittest.skipUnless(shutil.which("weston") or os.environ.get("BROMIGOS_REQUIRE_GUI") == "1", "needs weston")
class GhostInTheWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("weston"):
            raise AssertionError("BROMIGOS_REQUIRE_GUI=1, but weston isn't installed")
        if GTK_MISSING:
            raise AssertionError(f"weston is installed, but GTK 4 or libadwaita for Python isn't: {GTK_MISSING}")
        rt = tempfile.mkdtemp(prefix="bgg.")
        cls.addClassCleanup(shutil.rmtree, rt, True)
        os.chmod(rt, 0o700)
        # the medium's offline repository as both editions find it (render-gui.sh's stand-in: the names only)
        store = os.path.join(rt, "store/bromigos/x86_64")
        os.makedirs(store)
        for p in ("bromigos-1-1-x86_64", "bromigos-desktop-1-1-x86_64", "bromigos-core-1-1-x86_64", "bromigos-lab-1-1-any"):
            Path(store, p + ".pkg.tar.zst").touch()
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
        env.update(XDG_RUNTIME_DIR=rt, HOME=rt, XDG_CONFIG_HOME=rt, GDK_BACKEND="wayland", GSK_RENDERER="cairo",
                   GDK_DEBUG="no-portals", GTK_USE_PORTAL="0", GIO_USE_VFS="local", NO_AT_BRIDGE="1", GTK_A11Y="none",
                   PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=f"{LIB}:{ROOT / 'lib'}:{ROOT / 'desktop/lib'}",
                   BROMIGOS_INSTALLER_PROBE=str(HERE / "fixtures/probe-server.json"),
                   BROMIGOS_EDITION_DIRS=str(LIB.parents[1] / "share/bromigos-iso/editions"),
                   BROMIGOS_ISO_REPO_DIR=os.path.join(rt, "store"), BROMIGOS_REDUCED_MOTION="1", BROMIGOS_NO_USB="1",
                   BROMIGOS_HOMELAB_LIB=str(ROOT / "homelab/lib"),
                   BROMIGOS_PROVISION_CATALOGUE=str(HERE / "fixtures/provision-catalogue.toml"),
                   BROMIGOS_INSTALLER_TPM="0", BROMIGOS_INSTALLER_UPS="0", BROMIGOS_INSTALLER_NVIDIA="0")
        log = open(os.path.join(rt, "weston.log"), "w+")
        cls.addClassCleanup(log.close)
        weston = subprocess.Popen(
            ["weston", "--backend=headless", "--renderer=pixman", "--shell=kiosk", "--width=1280", "--height=800",
             "--socket=wl-ghost", "--no-config", "--idle-time=0"], env=env, stdout=log, stderr=subprocess.STDOUT)
        cls.addClassCleanup(stop, weston)
        for _ in range(100):
            if os.path.exists(os.path.join(rt, "wl-ghost")) or weston.poll() is not None:
                break
            time.sleep(0.1)
        if not os.path.exists(os.path.join(rt, "wl-ghost")):
            log.seek(0)
            raise AssertionError("weston is installed but didn't start:\n" + log.read()[-3000:])
        env["WAYLAND_DISPLAY"] = "wl-ghost"
        out = os.path.join(rt, "ghost.json")
        p = subprocess.run([sys.executable, str(HERE / "gui_ghost_probe.py"), out], env=env, capture_output=True,
                           text=True, timeout=240)
        if p.returncode != 0 or not os.path.exists(out):
            raise AssertionError(f"the probe failed ({p.returncode}):\n{p.stderr[-3000:]}")
        cls.r = json.loads(Path(out).read_text())

    def test_the_probe_ran_every_step(self):
        self.assertEqual(self.r["errors"], [])

    def test_kind_offers_ghost_on_the_desktop(self):
        d = self.r["desktop"]
        self.assertTrue(d["in_steps"], "the Kind step is skipped")
        self.assertEqual(d["rows"], 1, "Kind has one Ghost switch")
        self.assertTrue(d["on_screen"], "the Ghost switch isn't shown")
        self.assertIs(d["active"], True, "Ghost is on at first")
        self.assertIs(d["after_off"], False, "turning it off reaches the answers")
        self.assertIs(d["after_on"], True, "turning it on again reaches the answers")

    def test_the_server_card_hides_the_desktop_switch(self):
        d = self.r["desktop"]
        self.assertEqual(d["rows"], 1, "Kind has one Ghost switch")
        self.assertIs(d["server_card_hides"], True)
        self.assertIs(d["desktop_card_shows"], True)

    def test_run_offers_ghost_for_every_role(self):
        roles = self.r["server"]["roles"]
        self.assertEqual(set(roles), {r["id"] for r in server.roles()}, "every role's Run step was looked at")
        for role, got in roles.items():
            with self.subTest(role=role):
                self.assertTrue(got["in_steps"], "Run isn't one of the server's steps")
                self.assertEqual(got["step"], "services")
                self.assertEqual(got["tiles"], 1, f"Run has one {self.r['server']['title']!r} tile")
                self.assertTrue(got["on_screen"], "the Ghost tile isn't shown")
                self.assertIs(got["active"], False, "Ghost is off at first on a server")
                self.assertIs(got["plan_before"], False, "off, the plan leaves bromigos-ghost out")

    def test_the_run_tile_controls_the_package_plan(self):
        for role, got in self.r["server"]["roles"].items():
            with self.subTest(role=role):
                self.assertIs(got["answer_on"], True)
                self.assertIs(got["plan_on"], True, "on, the plan has bromigos-ghost")
                self.assertIs(got["answer_off"], False)
                self.assertIs(got["plan_off"], False, "off again, the plan leaves it out")


if __name__ == "__main__":
    unittest.main()

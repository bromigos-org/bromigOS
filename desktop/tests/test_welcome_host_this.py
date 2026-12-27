"""The welcome tour's Your lab step has a "Host this" button (bromigOS#887): someone setting up
the desktop sees it under the "Get a hosted lab" tile, and pressing it goes straight to the code for
a hosted lab, which they then approve, choose and pay for on bromigos.org.

The real tour is drawn in a headless weston of the test's own (no window on anyone's desktop),
on a throwaway home, and driven by welcome_host_this_driver.py. It runs with --render, the
tour's recorded events: nothing is linked and no password window opens.

    cd desktop && PYTHONPATH=lib python3 -m unittest -v tests/test_welcome_host_this.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
DESKTOP = os.path.dirname(HERE)
REPO = os.path.dirname(DESKTOP)
DRIVER = os.path.join(HERE, "welcome_host_this_driver.py")


class HostThis(unittest.TestCase):
    def setUp(self):
        if not shutil.which("weston"):
            self.fail("weston isn't installed: the desktop tests' CI installs it (desktop-tests.yml)")
        self.rt = tempfile.mkdtemp(prefix="bwh.", dir="/tmp")       # a socket's path must fit in 108 bytes
        os.chmod(self.rt, 0o700)
        self.work = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self.rt, ignore_errors=True)
        self.home = os.path.join(self.work, "home")
        os.makedirs(self.home)
        self.log = open(os.path.join(self.work, "weston.log"), "w")
        self.addCleanup(self.log.close)
        self.weston = subprocess.Popen(
            ["weston", "--backend=headless", "--renderer=pixman", "--shell=kiosk", "--width=1280", "--height=800",
             "--socket=wl-host", "--no-config", "--idle-time=0"],
            env={"HOME": self.home, "XDG_RUNTIME_DIR": self.rt, "PATH": "/usr/bin:/bin"},
            stdout=self.log, stderr=subprocess.STDOUT)
        self.addCleanup(self._stop)
        for _ in range(100):
            if os.path.exists(os.path.join(self.rt, "wl-host")):
                break
            time.sleep(0.1)
        else:
            self.fail("the headless weston didn't start")

    def _stop(self):
        self.weston.terminate()
        try:
            self.weston.wait(5)
        except subprocess.TimeoutExpired:
            self.weston.kill()
            self.weston.wait()

    def drive(self, picked):
        env = {"HOME": self.home, "XDG_RUNTIME_DIR": self.rt, "WAYLAND_DISPLAY": "wl-host", "GDK_BACKEND": "wayland",
               "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "GSK_RENDERER": "cairo",
               "PYTHONPATH": os.pathsep.join([os.path.join(DESKTOP, "lib"), os.path.join(REPO, "lib"),
                                              os.path.join(DESKTOP, "settings")]),
               "DBUS_SESSION_BUS_ADDRESS": "disabled:", "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=/nonexistent"}
        p = subprocess.run(["python3", DRIVER, os.path.join(self.work, "out"), picked], env=env,
                           capture_output=True, text=True, timeout=90)
        lines = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
        self.assertTrue(lines, f"the driver said nothing (exit {p.returncode}):\n{p.stdout}\n{p.stderr[-3000:]}")
        return json.loads(lines[-1])

    def test_the_lab_step_shows_host_this_and_it_goes_to_the_hosted_code(self):
        seen = self.drive("self-hosted")
        self.assertEqual(seen.get("found"), 1, seen)
        self.assertTrue(seen["mapped"], "Host this is on screen")
        self.assertTrue(seen["sensitive"])
        self.assertTrue(seen["pill"], "buttons are pills (docs/DRIFTGLASS.md)")
        self.assertTrue(seen["in_grid"])
        self.assertEqual(seen["under"], ["Get a hosted lab"], "it sits under the hosted tile")
        self.assertEqual(seen["row"], 1)
        self.assertIn("bromigos.org", seen["tooltip"])
        self.assertIn("never in this window", seen["tooltip"])
        # pressed with "Make this computer a lab" picked: the hosted lab's code, at once
        self.assertEqual(seen["picked"], "self-hosted")
        self.assertEqual(seen["before"], {"view": "pick", "intent": "self-hosted"})
        self.assertEqual(seen["after"]["view"], "link")
        self.assertEqual(seen["after"]["intent"], "hosted")
        self.assertIn("GET A HOSTED LAB", seen["after"]["labels"])
        self.assertIn("KX7-42Q", seen["after"]["labels"], "the code to approve it (the recorded one)")
        self.assertFalse(seen["after"]["host_this_left"], "the link view is the next step, not more buttons")

    def test_with_the_hosted_tile_picked_it_goes_to_the_same_code(self):
        seen = self.drive("hosted")
        self.assertEqual(seen.get("found"), 1, seen)
        self.assertEqual(seen["picked"], "hosted")
        self.assertEqual(seen["after"]["view"], "link")
        self.assertEqual(seen["after"]["intent"], "hosted")
        self.assertIn("GET A HOSTED LAB", seen["after"]["labels"])


if __name__ == "__main__":
    unittest.main()

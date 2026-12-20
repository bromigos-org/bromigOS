"""A previous installer capture must not satisfy a later request for a missing step."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

INSTALLER = Path(__file__).resolve().parent / "installer"


class InstallerRenders(unittest.TestCase):
    def test_retired_step_cannot_reuse_previous_server_capture(self):
        out = Path(self.enterContext(tempfile.TemporaryDirectory()))
        command = [INSTALLER / "render-gui.sh", out, "--probe", INSTALLER / "fixtures/probe-server.json"]
        env = dict(os.environ, XDG_CONFIG_HOME=str(out), BROMIGOS_INSTALLER_RENDER_ONLY="server-done")
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        first = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(first.returncode, 0, first.stderr)
        stale = (out / "gui-server-done.png").rename(out / "gui-server-retired.png")
        with Image.open(stale) as image:
            image.load()
            self.assertEqual(image.format, "PNG")
        original = stale.read_bytes()

        env["BROMIGOS_INSTALLER_RENDER_ONLY"] = "server-retired"
        retry = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(retry.returncode, 0, "accepted an old PNG for a missing step")
        self.assertIn("server-retired", retry.stderr)
        self.assertNotIn("rendered ", retry.stdout)
        self.assertEqual(stale.read_bytes(), original)

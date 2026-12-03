"""Doctor checks local private DNS before the user configures Ghosts."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest import mock

from bromigos_homelab import doctor, ghostsdoctor


class TailnetDoctor(unittest.TestCase):
    def test_resolving_tailnet_is_healthy_without_ghosts_config(self):
        # Use the real system resolver for localhost. Supply only the relevant status
        # fields from tailscale's ipn/ipnstate/ipnstate.go (Tailscale v1.104.4).
        command = runpy.run_path(str(Path(__file__).resolve().parents[1] / "bin/bromigos-lab"))["cmd_doctor"]
        stdout = StringIO()
        with mock.patch.object(doctor.registry, "instances", return_value=[]), \
                mock.patch.object(ghostsdoctor, "_ghosts", return_value=None), \
                mock.patch.object(ghostsdoctor, "tailnet", return_value={
                    "running": True, "magic_dns": True, "self": "localhost", "suffix": "example",
                }), redirect_stdout(stdout):
            result = command(SimpleNamespace(check="dns.tailnet", json=False, all=True))
        self.assertEqual(result, 0)
        self.assertIn("This computer's name on the lab's private network resolves: localhost", stdout.getvalue())
        self.assertIn("1 ok", stdout.getvalue())

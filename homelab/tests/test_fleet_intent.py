"""The installer selection records intent without installing a worker runtime."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bromigos_homelab import localprovision as L
from bromigos_homelab import provcatalog as PC


class FleetIntentTest(unittest.TestCase):
    def test_offline_selection_records_first_login_handoff_without_services(self) -> None:
        with tempfile.TemporaryDirectory() as directory, patch.object(PC, "SHARE", "/nonexistent"):
            PC._cache.clear()
            plan = L.build_plan(["fleet-setup"], hw={"cpu": 2, "ram_gb": 4, "disk_gb": 30})
            host = L.Host(plan, root=directory, emit=lambda _line: None)
            L.install(host, PC.by_id()["fleet-setup"])
            self.assertTrue(Path(directory, "var/lib/bromigos/fleet/setup-pending").is_file())
            self.assertEqual(plan["items"][0]["services"], [])
            self.assertFalse(plan["items"][0]["internet"])
            self.assertFalse(Path(directory, "etc/systemd/system").exists())

"""Join-time DNS checks without a live tailnet."""
import subprocess
import unittest
from unittest import mock

from bromigos_homelab import ghostsdoctor, reach


class ReachDNS(unittest.TestCase):
    def test_join_explicitly_accepts_dns(self):
        args = reach.up_args({"server": "https://net.example"}, "file:/unused")
        self.assertIn("--accept-dns=true", args)

    def test_first_boot_runs_dns_setup_only_for_the_lab_network(self):
        action = "bromigos_homelab.reach setup-dns"
        unit = reach.join_unit("https://net.example")
        self.assertIn("Environment=PYTHONPATH=/usr/lib/bromigos/lib", unit)
        self.assertIn("ExecStartPost=/usr/bin/python3 -m " + action, unit)
        self.assertNotIn(action, reach.join_unit())

    def test_failed_lookup_gets_only_a_private_domain_route(self):
        net = {"running": True, "magic_dns": True, "self": "desk.tail.example", "suffix": "tail.example",
               "interface": "tailscale0"}
        lookup = ["getent", "ahosts", "desk.tail.example."]
        # These are per-link commands from the systemd 255 resolvectl(1) manual,
        # checked against Ubuntu's 255.4-1ubuntu8.18 package on 2026-12-03.
        # The command recorder rejects unexpected invocations and validates their order.
        # https://www.freedesktop.org/software/systemd/man/latest/resolvectl.html
        commands = [
            (lookup, 2),
            (["sudo", "/usr/bin/resolvectl", "default-route", "tailscale0", "no"], 0),
            (["sudo", "/usr/bin/resolvectl", "domain", "tailscale0", "~tail.example"], 0),
            (["sudo", "/usr/bin/resolvectl", "dns", "tailscale0", "100.100.100.100"], 0),
            (lookup, 0),
        ]

        def run(argv, **kwargs):
            expected, code = commands.pop(0)
            self.assertEqual(argv, expected)
            return subprocess.CompletedProcess(argv, code)

        with mock.patch.object(ghostsdoctor, "tailnet", return_value=net), \
                mock.patch.object(reach, "_uses_resolved", return_value=True), \
                mock.patch.object(reach.shutil, "which", return_value="/usr/bin/resolvectl"), \
                mock.patch.object(reach.os.path, "exists", side_effect=lambda path: path == "/sys/class/net/tailscale0"):
            self.assertEqual(reach._setup_dns(["sudo"], run), "")
        self.assertEqual(commands, [])

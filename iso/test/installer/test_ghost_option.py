"""The installer offers Ghost and carries the selection into the package plan."""
import asyncio
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

import test_tui
from bromigos_installer import common, server
from tuidrive import settled


class GhostOption(unittest.TestCase):
    @unittest.skipUnless(test_tui.HAVE, "textual isn't installed")
    def test_desktop_switch_controls_package_selection(self):
        async def choose():
            app = test_tui.tui.Installer()
            async with app.run_test(size=(120, 42)) as pilot:
                await settled(app, pilot)
                await app.show("edition")
                await settled(app, pilot)
                self.assertEqual(len(app.query("#install-ghost")), 1, "Kind offers the Ghost switch")
                switch = app.query_one("#install-ghost")
                self.assertTrue(app.query_one("#ghost-option").display and switch.value)
                app.a.update(disk="/dev/sda", user="alex", mode="erase")
                app.a["password"] = "local test input"
                enabled = common.backend_answers(app.a, None)
                switch.focus()
                await pilot.press("space")
                await settled(app, pilot)
                self.assertFalse(switch.value)
                disabled = common.backend_answers(app.a, None)
                self.assertIs(tomllib.loads(disabled["answers_toml"])["install"]["install_ghost"], False)
                self.assertEqual(dict(common.summary(app.a, None)[0])["Coding agent"], "Ghost will be skipped")
                return enabled, disabled

        enabled, disabled = asyncio.run(choose())
        self.assert_package_plans(enabled, disabled)

    def test_desktop_package_plans_follow_ghost_choice(self):
        a = common.defaults()
        a.update(edition="desktop", disk="/dev/sda", user="alex", mode="erase")
        a["password"] = "local test input"
        enabled = common.backend_answers(a, None)
        a["install_ghost"] = False
        disabled = common.backend_answers(a, None)
        self.assert_package_plans(enabled, disabled)

    def assert_package_plans(self, enabled, disabled):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "answers.json"
            for doc, expected in ((enabled, True), (disabled, False)):
                for online in (True, False):
                    with self.subTest(enabled=expected, online=online):
                        path.write_text(json.dumps(dict(doc, online=online)))
                        subprocess.run(
                            [sys.executable, os.path.join(test_tui.LIB, "answers.py"),
                             "--answers", str(path), "--template", os.path.join(test_tui.SHARE, "archinstall.json"),
                             "--firmware", "bios", "--disk-bytes", str(40 * 1024**3), "--out", folder],
                            check=True, capture_output=True, text=True,
                        )
                        packages = json.loads((Path(folder) / "config.json").read_text())["packages"]
                        self.assertIn("bromigos", packages)
                        self.assertEqual("bromigos-ghost" in packages, expected)

    def test_desktop_metapackage_allows_ghost_to_be_skipped(self):
        pkgbuild = Path(__file__).resolve().parents[3] / "packaging/bromigos/PKGBUILD"
        deps = subprocess.check_output(
            ["bash", "-c", 'source "$1"; printf "%s\\n" "${depends[@]}"', "pkgbuild", str(pkgbuild)],
            text=True,
        )
        self.assertNotIn("bromigos-ghost", [re.split(r"[<>=]", dep, maxsplit=1)[0] for dep in deps.splitlines()])

    @unittest.skipUnless(test_tui.HAVE, "textual isn't installed")
    def test_server_run_offers_ghost_and_filters_the_gpu_switch(self):
        async def check():
            app = test_tui.tui.Installer()
            async with app.run_test(size=(120, 42)) as pilot:
                await settled(app, pilot)
                app.a.update(edition="server", disk="/dev/nvme0n1", mode="erase")
                cases = [(role["id"], "0", False) for role in server.roles()]
                cases += [("home", "1", False), ("lab", "1", True)]
                for role, nvidia, gpu_visible in cases:
                    with self.subTest(role=role, nvidia=nvidia):
                        with patch.dict(os.environ, {"BROMIGOS_INSTALLER_NVIDIA": nvidia}):
                            server.set_roles(app.a, [role])
                            await app.show("services")
                            await settled(app, pilot)
                            self.assertEqual(len(app.query("#ssvc-ghost")), 1, "Run offers the Ghost switch")
                            self.assertFalse(app.query_one("#ssvc-ghost").value)
                            self.assertEqual(bool(app.query("#ssvc-gpu")), gpu_visible)

        asyncio.run(check())

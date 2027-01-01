"""The GHOST panel (plugins/ghost.py): ghost found where `bromigos code` looks for it, its
version read from its package, a project's START starting ghost there through Start ghost's
own command, and no ghost saying how to install it."""
import importlib.machinery
import importlib.util
import json
import os
import stat
import tempfile
import unittest
from unittest import mock

import plugintest as T

import ghost as C  # noqa: E402  (plugins/ is on the path through plugintest)

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)

START_GHOST = os.path.join(ROOT, "desktop", "bin", "bromigos-ghost-start")


def ghost_start_main():
    """desktop/bin/bromigos-ghost-start's own main(): what it accepts is what the panel may send."""
    loader = importlib.machinery.SourceFileLoader("bromigos_ghost_start", START_GHOST)
    spec = importlib.util.spec_from_loader("bromigos_ghost_start", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def executable(path, body="#!/bin/sh\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


class Finding(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.harness = os.path.join(self.tmp, "harness", "bin", "ghost.mjs")
        self.env = self.enterContext(mock.patch.dict(os.environ, {"PATH": os.path.join(self.tmp, "nothing"),
                                                                 "BROMIGOS_GHOST_HARNESS": self.harness}))

    def test_none_without_ghost(self):
        self.assertIsNone(C.find_ghost())
        self.assertIsNone(C.version(None))

    def test_the_harness_and_its_version(self):
        executable(self.harness)
        with open(os.path.join(self.tmp, "harness", "package.json"), "w") as f:
            json.dump({"name": "ghost", "version": "0.1.39"}, f)
        self.assertEqual(C.find_ghost(), self.harness)
        self.assertEqual(C.version(self.harness), "0.1.39")

    def test_a_harness_that_wont_run_isnt_ghost(self):
        os.makedirs(os.path.dirname(self.harness))
        open(self.harness, "w").close()                       # no execute bit, as `ghost_bins` refuses
        self.assertIsNone(C.find_ghost())

    def test_ghost_on_path_first_and_its_link_followed(self):
        executable(self.harness)
        with open(os.path.join(self.tmp, "harness", "package.json"), "w") as f:
            json.dump({"version": "0.2.0"}, f)
        bindir = os.path.join(self.tmp, "bin")
        os.makedirs(bindir)
        os.symlink(self.harness, os.path.join(bindir, "ghost"))   # /usr/bin/ghost, as the package links it
        with mock.patch.dict(os.environ, {"PATH": bindir}):
            g = C.find_ghost()
        self.assertEqual(g, os.path.join(bindir, "ghost"))
        self.assertEqual(C.version(g), "0.2.0")

    def test_no_version_when_unreadable(self):
        executable(self.harness)
        with open(os.path.join(self.tmp, "harness", "package.json"), "w") as f:
            f.write("not json")
        self.assertIsNone(C.version(self.harness))


class Starting(unittest.TestCase):
    def setUp(self):
        self.started = []
        self.enterContext(mock.patch.object(C.subprocess, "Popen",
                                            lambda argv, **kw: self.started.append((argv, kw.get("cwd")))))

    def test_start_ghosts_own_command_takes_what_the_panel_sends(self):
        with mock.patch.object(C.shutil, "which", lambda n: "/usr/bin/" + n):
            C.start("/tmp")
            C.start(None)
        self.assertEqual([a for a, _ in self.started], [["bromigos-ghost-start", "/tmp"], ["bromigos-ghost-start"]])
        G = ghost_start_main()
        got = []
        with mock.patch.object(G, "start", lambda f: got.append(f) or 0), \
                mock.patch.object(G, "pick", lambda: "/picked"), \
                mock.patch.object(G.H, "ghost_installed", lambda: True):
            for argv, _ in self.started:
                self.assertEqual(G.main(argv[1:]), 0, argv)
        self.assertEqual(got, ["/tmp", "/picked"])

    def test_without_start_ghost_a_terminal_runs_bromigos_code_there(self):
        with mock.patch.object(C.shutil, "which", lambda n: None):
            C.start("/tmp")
        self.assertEqual(self.started, [(["bromigos", "terminal", "--keep", "--", "bromigos", "code"], "/tmp")])
        with open(os.path.join(ROOT, "bin", "bromigos-terminal")) as f:
            self.assertIn("--keep)", f.read())

    def test_without_start_ghost_other_folder_asks_for_one(self):
        asked = []
        with mock.patch.object(C.shutil, "which", lambda n: None), \
                mock.patch.object(C, "pick_folder", lambda: asked.append(1) or "/srv"):
            self.assertTrue(C.start(None))
        self.assertEqual(asked, [1])
        self.assertEqual(self.started, [(["bromigos", "terminal", "--keep", "--", "bromigos", "code"], "/srv")])

    def test_without_start_ghost_a_cancelled_pick_starts_nothing(self):
        with mock.patch.object(C.shutil, "which", lambda n: None), mock.patch.object(C, "pick_folder", lambda: None):
            self.assertFalse(C.start(None))
        self.assertEqual(self.started, [], "never home without asking")


class Panel(unittest.TestCase):
    def setUp(self):
        self.started = []
        self.enterContext(mock.patch.object(C, "start", lambda f: self.started.append(f)))
        # No background read of this computer's folders: it would outlive its test, and its
        # zoxide call would be counted among what the next test starts.
        self.enterContext(mock.patch.object(C.K, "demo", lambda: True))

    def panel(self, snap):
        p = T.make(C.GhostPanel)
        p.demo = snap
        return p

    def test_every_class_has_hints(self):
        T.every_class(self, self.panel(C.DEMO))
        T.every_class(self, self.panel({"ghost": None, "version": None, "folders": []}))

    def test_a_project_starts_ghost_there(self):
        p = self.panel(C.DEMO)
        hints = T.draw(p, 470, 280)
        self.assertTrue(any(h.startswith("ghost, the coding agent (bromigos-ghost): version 0.1.39") for h in hints), hints)
        app = C.DEMO["folders"][0]["path"]
        row = next(r for r in p.regions if r[4].startswith("Start ghost in ~/github.com/acme/app"))
        row[5]()
        other = next(r for r in p.regions if r[4].startswith("Pick or type another folder"))
        other[5]()
        self.assertEqual(self.started, [app, None])

    def test_not_installed_says_how_to_get_it(self):
        p = self.panel({"ghost": None, "version": None, "folders": []})
        hints = T.draw(p, 470, 280)
        self.assertFalse(any(h.startswith("Start ghost in") for h in hints), hints)
        btn = next(r for r in p.regions if "sudo pacman -S bromigos-ghost" in r[4] and r[5])
        ran = []
        # only the process start is stood in: the kit's own terminal() and spawn() run
        with mock.patch.object(C.K.subprocess, "Popen", lambda argv, **kw: ran.append(argv)):
            btn[5]()
        self.assertEqual(ran, [["bromigos", "terminal", "--hold", "--title", "Install ghost", "--",
                                "sudo", "pacman", "-S", "bromigos-ghost"]])
        # bin/bromigos-terminal takes it: its options, then -- and the command
        with open(os.path.join(ROOT, "bin", "bromigos-terminal")) as f:
            opts = f.read()
        for opt in ("--hold)", "--title)", "--) shift; break"):
            self.assertIn(opt, opts)

    def test_no_made_up_version(self):
        p = self.panel({"ghost": "/usr/bin/ghost", "version": None, "folders": []})
        hints = T.draw(p, 470, 280)
        self.assertTrue(any(h.startswith("ghost, the coding agent (bromigos-ghost): installed, at /usr/bin/ghost") for h in hints))
        self.assertTrue(any("No Git projects" in h for h in hints))


if __name__ == "__main__":
    unittest.main()

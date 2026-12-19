"""The lab's names (private DNS) have one repair in Settings: Doctor's Fix (settings/pages/_lab_doctor.py)
and Settings › Network's Fix (settings/pages/network.py) both call the shared handler,
bromigos_settings.names_repair.repair_names, and each click runs one privileged command: one pkexec,
so one password prompt, and the same command from both pages (#605, #694).

The context, the computer and the doctor's answers are test_settings_lab_doctor_names.py's own
stand-ins (its Ctx answers only the doctor and the repair's exact pkexec command, refuses anything
else, and runs pkexec only on an executable file, as pkexec(1) does). That file is left as it is;
this one adds the check that the two pages share the handler. Network's page needs GTK 4 and
libadwaita's Python bindings, as test_settings_network_names.py does."""
import importlib.util
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
REPO = os.path.dirname(DESKTOP)
sys.path[:0] = [os.path.join(DESKTOP, "settings"), os.path.join(DESKTOP, "lib"), os.path.join(REPO, "homelab", "lib")]

from bromigos_settings import names_repair  # noqa: E402

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # noqa: F401
    HAVE_GTK = True
except (ImportError, ValueError):
    HAVE_GTK = False


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


DOCTOR_TESTS = load("doctor_names_tests", os.path.join(HERE, "test_settings_lab_doctor_names.py"))


def pkexecs(ctx):
    return [a for a in ctx.ran if a[:1] == ["pkexec"]]


class SharedRepair(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        env = mock.patch.dict(os.environ, {"BROMIGOS_TAILSCALE": "tailscale"})
        env.start()
        self.addCleanup(env.stop)
        self.lab_bin = os.path.join(self.root, "bromigos-lab")       # bromigos-lab "installed" (never run)
        with open(self.lab_bin, "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(self.lab_bin, 0o755)
        self.pc = DOCTOR_TESTS.STAND_IN.Computer(self.root)   # resolved off, plain resolv.conf, the router answers

    def spy(self, page):
        """Wrap the page's repair_names (the real shared one keeps running) and count the calls."""
        p = mock.patch.object(page, "repair_names", wraps=names_repair.repair_names)
        s = p.start()
        self.addCleanup(p.stop)
        return s

    def doctor_fix(self):
        """Open Doctor on the broken lookup, click its one Fix and let every answer come in."""
        m = load("lab_page_doctor_shared", os.path.join(DESKTOP, "settings", "pages", "_lab_doctor.py"))
        p = mock.patch.object(m, "LAB_BIN", self.lab_bin)
        p.start()
        self.addCleanup(p.stop)
        spy = self.spy(m)
        ctx, group, rows = DOCTOR_TESTS.Ctx(self.pc, self.root), DOCTOR_TESTS.Group(), []

        def waiting(text=None):
            group.add({"title": text or "Running the checks", "buttons": [], "waiting": True})
            return group[-1]
        m.run(ctx, group, rows, waiting)
        fixes = DOCTOR_TESTS.fix_buttons(group)
        self.assertEqual(len(fixes), 1, "the broken lookup offers one Fix")
        fixes[0][1][1]()
        return m, ctx, spy, group

    def test_the_doctor_imports_the_shared_handler(self):
        m = load("lab_page_doctor_shared", os.path.join(DESKTOP, "settings", "pages", "_lab_doctor.py"))
        self.assertIs(m.repair_names, names_repair.repair_names)
        self.assertIs(m.names_fix_command, names_repair.names_fix_command)
        self.assertEqual(m.NAMES_FIX, names_repair.NAMES_FIX)

    def test_the_doctors_fix_runs_through_the_shared_handler_once(self):
        m, ctx, spy, group = self.doctor_fix()
        self.assertEqual(spy.call_count, 1, "one click, one call of the shared repair")
        self.assertEqual(spy.call_args.kwargs["lab_bin"], self.lab_bin)
        self.assertIs(spy.call_args.args[0], ctx)
        self.assertEqual(pkexecs(ctx), [names_repair.names_fix_command(self.lab_bin)],
                         "one privileged command, so one password prompt")
        self.assertEqual(ctx.ran[-1], m.DOCTOR, "the doctor runs again after the repair")
        self.assertIn("●  The lab network hands this computer its names", DOCTOR_TESTS.titles(group),
                      "the doctor runs again and shows the names lookup passing")

    def test_a_second_click_on_the_doctors_fix_while_it_runs_prompts_no_more(self):
        m = load("lab_page_doctor_shared", os.path.join(DESKTOP, "settings", "pages", "_lab_doctor.py"))
        p = mock.patch.object(m, "LAB_BIN", self.lab_bin)
        p.start()
        self.addCleanup(p.stop)
        spy = self.spy(m)
        ctx, group, rows = DOCTOR_TESTS.Ctx(self.pc, self.root, hold=True), DOCTOR_TESTS.Group(), []

        def waiting(text=None):
            group.add({"title": text or "Running the checks", "buttons": [], "waiting": True})
            return group[-1]
        m.run(ctx, group, rows, waiting)
        while ctx.pending:
            ctx.pending.pop(0)()
        click = DOCTOR_TESTS.fix_buttons(group)[0][1][1]
        click()
        click()                                     # the same button again, before the repair answers
        while ctx.pending:
            ctx.pending.pop(0)()
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(len(pkexecs(ctx)), 1, "one repair, one password prompt")

    @unittest.skipUnless(HAVE_GTK, "GTK 4 and libadwaita's Python bindings aren't installed")
    def test_network_and_doctor_run_the_same_shared_repair(self):
        _, doctor_ctx, _, _ = self.doctor_fix()     # first: Network's repair mends the stand-in computer
        net = load("network_page_shared", os.path.join(DESKTOP, "settings", "pages", "network.py"))
        self.assertIs(net.repair_names, names_repair.repair_names)
        p = mock.patch.object(net, "LAB_BIN", self.lab_bin)
        p.start()
        self.addCleanup(p.stop)
        spy = self.spy(net)
        ctx = DOCTOR_TESTS.Ctx(self.pc, self.root)
        refreshed = []
        page = types.SimpleNamespace(ctx=ctx, _names=lambda *a: refreshed.append(a))
        net.NetworkPage._names_fix(page)            # Network's Fix button
        self.assertEqual(spy.call_count, 1, "one click, one call of the shared repair")
        self.assertEqual(spy.call_args.kwargs["lab_bin"], self.lab_bin)
        net_pkexecs = pkexecs(ctx)
        self.assertEqual(len(net_pkexecs), 1, "one privileged command, so one password prompt")
        self.assertEqual(refreshed, [()], "Network looks the names up again after the repair")
        self.assertEqual(net_pkexecs, pkexecs(doctor_ctx), "both pages run the very same repair")


if __name__ == "__main__":
    unittest.main()
